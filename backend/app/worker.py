import re
import time as time_module
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import selectinload

from app.amap import AmapStaticMapClient, AmapStaticMapError, StaticMapRequest
from app.baidu import BaiduMapCaptureClient, BaiduMapCaptureError
from app.calibration import changed_pixel_ratio
from app.database import Database
from app.models import CaptureItem, CaptureTask, TaskHubSnapshot


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return cleaned or "hub"


class CaptureWorker:
    def __init__(
        self,
        *,
        database: Database,
        amap_client: AmapStaticMapClient,
        baidu_client: BaiduMapCaptureClient | None = None,
        storage_root: Path,
        timezone: str,
        max_qps: int,
        baidu_max_qps: int = 1,
        sleep: Callable[[float], None] = time_module.sleep,
        monotonic: Callable[[], float] = time_module.monotonic,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._database = database
        self._amap_client = amap_client
        self._baidu_client = baidu_client
        self._storage_root = storage_root
        self._zone = ZoneInfo(timezone)
        self._minimum_intervals = {
            "amap": 1.0 / max_qps,
            "baidu": 1.0 / baidu_max_qps,
        }
        self._sleep = sleep
        self._monotonic = monotonic
        self._last_request_at: dict[str, float] = {}
        self._clock = clock or (lambda: datetime.now(self._zone))

    def _rate_limit(self, provider: str) -> None:
        now = self._monotonic()
        last_request_at = self._last_request_at.get(provider)
        if last_request_at is not None:
            remaining = self._minimum_intervals[provider] - (now - last_request_at)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at[provider] = self._monotonic()

    def run_once(self, *, now: datetime | None = None, limit: int = 10) -> int:
        current = now or self._clock()
        database_now = current.replace(tzinfo=None)
        self._recover_stale_leases(current)
        with self._database.session_factory() as session:
            items = session.scalars(
                select(CaptureItem)
                .join(CaptureTask, CaptureItem.task_id == CaptureTask.id)
                .where(
                    CaptureTask.status.in_(("scheduled", "running")),
                    ~CaptureTask.snapshots.any(
                        TaskHubSnapshot.confirmed_at.is_(None)
                    ),
                    or_(
                        and_(
                            CaptureItem.status == "pending",
                            CaptureItem.scheduled_at <= database_now,
                        ),
                        and_(
                            CaptureItem.status == "retrying",
                            CaptureItem.next_attempt_at <= database_now,
                        ),
                    )
                )
                .order_by(CaptureItem.scheduled_at, CaptureItem.id)
                .limit(limit)
            ).all()
            item_ids = [item.id for item in items]

        processed = 0
        for item_id in item_ids:
            self._process_item(item_id, current)
            processed += 1
        return processed

    def _recover_stale_leases(self, current: datetime) -> None:
        database_now = current.replace(tzinfo=None)
        with self._database.session_factory() as session:
            stale_items = session.scalars(
                select(CaptureItem).where(
                    CaptureItem.status == "running",
                    CaptureItem.lease_until <= database_now,
                )
            ).all()
            for item in stale_items:
                scheduled_at = item.scheduled_at
                if scheduled_at.tzinfo is None:
                    scheduled_at = scheduled_at.replace(tzinfo=self._zone)
                if current > scheduled_at + timedelta(minutes=3) or item.attempt_count >= 3:
                    item.status = "missing"
                    item.next_attempt_at = None
                    item.error_summary = "Worker中断且已超过恢复条件"
                else:
                    item.status = "retrying"
                    item.next_attempt_at = database_now
                    item.error_summary = "Worker中断后自动恢复"
                item.lease_until = None
            if stale_items:
                session.commit()

    def _process_item(self, item_id: int, current: datetime) -> None:
        database_now = current.replace(tzinfo=None)
        with self._database.session_factory() as session:
            claim = session.execute(
                update(CaptureItem)
                .where(
                    CaptureItem.id == item_id,
                    CaptureItem.task.has(
                        and_(
                            CaptureTask.status.in_(("scheduled", "running")),
                            ~CaptureTask.snapshots.any(
                                TaskHubSnapshot.confirmed_at.is_(None)
                            ),
                        )
                    ),
                    or_(
                        and_(
                            CaptureItem.status == "pending",
                            CaptureItem.scheduled_at <= database_now,
                        ),
                        and_(
                            CaptureItem.status == "retrying",
                            CaptureItem.next_attempt_at <= database_now,
                        ),
                    ),
                )
                .values(
                    status="running",
                    attempt_count=CaptureItem.attempt_count + 1,
                    lease_until=database_now + timedelta(minutes=2),
                )
            )
            if claim.rowcount != 1:
                session.rollback()
                return
            session.commit()
            item = session.scalar(
                select(CaptureItem)
                .where(CaptureItem.id == item_id)
                .options(selectinload(CaptureItem.task))
            )
            if item is None:
                return
            scheduled_at = item.scheduled_at
            if scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=self._zone)
            deadline = scheduled_at + timedelta(minutes=3)
            if current > deadline:
                item.status = "missing"
                item.error_summary = "已超过计划时刻后的3分钟采集窗口"
                self._update_task_status(session, item.task, database_now)
                session.commit()
                return

            snapshot = session.scalar(
                select(TaskHubSnapshot).where(
                    TaskHubSnapshot.task_id == item.task_id,
                    TaskHubSnapshot.hub_id == item.hub_id,
                )
            )
            if snapshot is None:
                item.status = "missing"
                item.error_summary = "任务范围快照不存在"
                session.commit()
                return

            try:
                self._rate_limit(item.task.provider)
                request = StaticMapRequest(
                    center_lng=snapshot.center_lng,
                    center_lat=snapshot.center_lat,
                    zoom=snapshot.zoom,
                    width=snapshot.image_width,
                    height=snapshot.image_height,
                    traffic=True,
                    west=snapshot.west,
                    south=snapshot.south,
                    east=snapshot.east,
                    north=snapshot.north,
                )
                if item.task.provider == "baidu":
                    if self._baidu_client is None:
                        raise BaiduMapCaptureError("百度截图客户端尚未配置。")
                    image = self._baidu_client.download(request)
                else:
                    image = self._amap_client.download(request)
                captured_at = self._clock()
                filename = (
                    f"{_safe_filename(snapshot.hub_name)}_"
                    f"{scheduled_at:%Y-%m-%d_%H-%M}_实际{captured_at:%H-%M-%S}.png"
                )
                storage_root = Path("captures")
                if item.task.provider == "baidu":
                    storage_root /= "baidu"
                storage_key = (
                    storage_root
                    / f"task-{item.task_id}"
                    / _safe_filename(snapshot.hub_name)
                    / filename
                )
                output_path = self._storage_root / storage_key
                output_path.parent.mkdir(parents=True, exist_ok=True)
                temporary_path = output_path.with_suffix(".tmp")
                temporary_path.write_bytes(image.content)
                temporary_path.replace(output_path)

                validation_status = (
                    "verified" if item.task.provider == "baidu" else "review_required"
                )
                baseline_path = self._storage_root / snapshot.calibration_base_key
                if item.task.provider == "amap" and baseline_path.is_file():
                    ratio = changed_pixel_ratio(baseline_path.read_bytes(), image.content)
                    if ratio > 0.00001:
                        validation_status = "verified"

                item.status = "success"
                item.captured_at = captured_at.replace(tzinfo=None)
                item.storage_key = storage_key.as_posix()
                item.content_type = image.content_type
                item.http_status = 200
                item.provider_code = (
                    "BAIDU_JSAPI" if item.task.provider == "baidu" else "OK"
                )
                item.validation_status = validation_status
                item.file_size = len(image.content)
                item.sha256 = image.sha256
                item.error_summary = None
                item.next_attempt_at = None
                item.lease_until = None
            except (AmapStaticMapError, BaiduMapCaptureError) as exc:
                self._record_failure(item, current, deadline, str(exc))
            except OSError:
                self._record_failure(item, current, deadline, "本地存储暂时失败")

            self._update_task_status(session, item.task, database_now)
            session.commit()

    @staticmethod
    def _record_failure(
        item: CaptureItem, current: datetime, deadline: datetime, message: str
    ) -> None:
        item.error_summary = message[:500]
        item.lease_until = None
        if item.attempt_count >= 3:
            item.status = "missing"
            item.next_attempt_at = None
            return
        retry_delays = {1: 30, 2: 90}
        next_attempt = current + timedelta(seconds=retry_delays[item.attempt_count])
        if next_attempt > deadline:
            item.status = "missing"
            item.next_attempt_at = None
        else:
            item.status = "retrying"
            item.next_attempt_at = next_attempt.replace(tzinfo=None)

    @staticmethod
    def _update_task_status(session, task: CaptureTask, now: datetime) -> None:
        active = session.scalar(
            select(CaptureItem.id)
            .where(
                CaptureItem.task_id == task.id,
                CaptureItem.status.in_(["pending", "retrying", "running"]),
            )
            .limit(1)
        )
        if task.started_at is None:
            task.started_at = now
        if active is None:
            task.status = "completed"
            task.finished_at = now
        else:
            task.status = "running"

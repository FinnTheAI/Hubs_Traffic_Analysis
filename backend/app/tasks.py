from collections import Counter
from collections.abc import Generator
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.audit import record_audit
from app.database import Database
from app.models import CaptureItem, CaptureTask, Hub, TaskHubSnapshot


class TaskCreate(BaseModel):
    provider: Literal["amap", "baidu"] = "amap"
    dates: list[date] = Field(min_length=1)
    hub_ids: list[int] = Field(min_length=1)
    start_time: time = time(0, 0)
    end_time: time = time(23, 45)

    @model_validator(mode="after")
    def validate_window(self) -> "TaskCreate":
        for value in (self.start_time, self.end_time):
            if value.second or value.microsecond or value.minute % 15:
                raise ValueError("开始和结束时间必须对齐到15分钟刻度")
        if self.start_time > self.end_time:
            raise ValueError("开始时间不能晚于结束时间")
        return self


def _task_payload(task: CaptureTask) -> dict:
    return {
        "id": task.id,
        "provider": task.provider,
        "capture_date": task.capture_date.isoformat(),
        "timezone": task.timezone,
        "interval_minutes": task.interval_minutes,
        "start_time": task.start_time,
        "end_time": task.end_time,
        "status": task.status,
        "created_at": task.created_at,
        "started_at": task.started_at,
        "finished_at": task.finished_at,
        "expected_count": task.expected_count,
    }


def _snapshot_payload(snapshot: TaskHubSnapshot) -> dict:
    return {
        "hub_id": snapshot.hub_id,
        "hub_name": snapshot.hub_name,
        "area_version": snapshot.area_version,
        "west": snapshot.west,
        "south": snapshot.south,
        "east": snapshot.east,
        "north": snapshot.north,
        "center_lng": snapshot.center_lng,
        "center_lat": snapshot.center_lat,
        "zoom": snapshot.zoom,
        "actual_west": snapshot.actual_west,
        "actual_south": snapshot.actual_south,
        "actual_east": snapshot.actual_east,
        "actual_north": snapshot.actual_north,
        "aspect_ratio": snapshot.aspect_ratio,
        "image_width": snapshot.image_width,
        "image_height": snapshot.image_height,
        "confirmed_at": snapshot.confirmed_at,
    }


def _item_payload(item: CaptureItem) -> dict:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "hub_id": item.hub_id,
        "scheduled_at": item.scheduled_at,
        "captured_at": item.captured_at,
        "status": item.status,
        "attempt_count": item.attempt_count,
        "next_attempt_at": item.next_attempt_at,
        "storage_key": item.storage_key,
        "content_type": item.content_type,
        "provider_code": item.provider_code,
        "validation_status": item.validation_status,
        "file_size": item.file_size,
        "sha256": item.sha256,
        "error_summary": item.error_summary,
    }


def create_tasks_router(database: Database, timezone: str, storage_root) -> APIRouter:
    router = APIRouter(prefix="/api/tasks", tags=["tasks"])
    zone = ZoneInfo(timezone)

    def get_session() -> Generator[Session, None, None]:
        with database.session_factory() as session:
            yield session

    SessionDependency = Annotated[Session, Depends(get_session)]

    @router.post("", status_code=status.HTTP_201_CREATED)
    def create_tasks(task_input: TaskCreate, session: SessionDependency) -> list[dict]:
        capture_dates = sorted(set(task_input.dates))
        today = datetime.now(zone).date()
        if any(capture_date < today for capture_date in capture_dates):
            raise HTTPException(status_code=422, detail="不能创建过去日期的采集任务")

        hub_ids = list(dict.fromkeys(task_input.hub_ids))
        hubs = session.scalars(
            select(Hub)
            .where(Hub.id.in_(hub_ids), Hub.active.is_(True))
            .options(selectinload(Hub.area), selectinload(Hub.provider_calibrations))
        ).all()
        hubs_by_id = {hub.id: hub for hub in hubs}
        if set(hub_ids) != set(hubs_by_id):
            raise HTTPException(status_code=422, detail="包含不存在或已停用的枢纽")
        uncalibrated: list[str] = []
        for hub_id in hub_ids:
            hub = hubs_by_id[hub_id]
            area = hub.area
            ready = area is not None and area.calibration_status == "calibrated"
            if task_input.provider == "baidu" and area is not None:
                calibration = next(
                    (value for value in hub.provider_calibrations if value.provider == "baidu"),
                    None,
                )
                ready = (
                    calibration is not None
                    and calibration.status == "calibrated"
                    and calibration.area_version == area.version
                )
            if not ready:
                uncalibrated.append(hub.name)
        if uncalibrated:
            raise HTTPException(
                status_code=409,
                detail=f"以下枢纽尚未完成范围校准：{'、'.join(uncalibrated)}",
            )

        duplicate_dates = set(
            session.scalars(
                select(CaptureTask.capture_date).where(
                    CaptureTask.capture_date.in_(capture_dates),
                    CaptureTask.provider == task_input.provider,
                    CaptureTask.status.in_(
                        ("awaiting_confirmation", "scheduled", "running")
                    ),
                )
            ).all()
        )
        if duplicate_dates:
            labels = "、".join(sorted(value.isoformat() for value in duplicate_dates))
            raise HTTPException(status_code=409, detail=f"以下日期已有活动任务：{labels}")

        created_tasks: list[CaptureTask] = []
        now = datetime.now(zone)
        start_minutes = task_input.start_time.hour * 60 + task_input.start_time.minute
        end_minutes = task_input.end_time.hour * 60 + task_input.end_time.minute
        slot_count = (end_minutes - start_minutes) // 15 + 1
        for capture_date in capture_dates:
            task = CaptureTask(
                capture_date=capture_date,
                provider=task_input.provider,
                timezone=timezone,
                interval_minutes=15,
                start_time=task_input.start_time.strftime("%H:%M"),
                end_time=task_input.end_time.strftime("%H:%M"),
                status="awaiting_confirmation",
                created_at=now,
                expected_count=slot_count * len(hub_ids),
            )
            session.add(task)
            try:
                session.flush()
            except IntegrityError as exc:
                session.rollback()
                raise HTTPException(
                    status_code=409, detail=f"日期 {capture_date.isoformat()} 已有活动任务"
                ) from exc

            for hub_id in hub_ids:
                hub = hubs_by_id[hub_id]
                area = hub.area
                assert area is not None
                base_key = area.calibration_base_key or ""
                traffic_key = area.calibration_traffic_key or ""
                changed_ratio = area.changed_pixel_ratio or 0.0
                center_lng = area.center_lng
                center_lat = area.center_lat
                zoom = area.zoom
                actual_west = area.actual_west
                actual_south = area.actual_south
                actual_east = area.actual_east
                actual_north = area.actual_north
                if task_input.provider == "baidu":
                    calibration = next(
                        value
                        for value in hub.provider_calibrations
                        if value.provider == "baidu"
                    )
                    base_key = calibration.base_key or ""
                    traffic_key = calibration.traffic_key or ""
                    changed_ratio = calibration.changed_pixel_ratio or 0.0
                    center_lng = calibration.center_lng or area.center_lng
                    center_lat = calibration.center_lat or area.center_lat
                    zoom = calibration.zoom or area.zoom
                    actual_west = calibration.actual_west or area.actual_west
                    actual_south = calibration.actual_south or area.actual_south
                    actual_east = calibration.actual_east or area.actual_east
                    actual_north = calibration.actual_north or area.actual_north
                session.add(
                    TaskHubSnapshot(
                        task_id=task.id,
                        hub_id=hub.id,
                        hub_name=hub.name,
                        area_version=area.version,
                        west=area.west,
                        south=area.south,
                        east=area.east,
                        north=area.north,
                        center_lng=center_lng,
                        center_lat=center_lat,
                        zoom=zoom,
                        actual_west=actual_west,
                        actual_south=actual_south,
                        actual_east=actual_east,
                        actual_north=actual_north,
                        aspect_ratio=area.aspect_ratio,
                        image_width=area.image_width,
                        image_height=area.image_height,
                        calibration_base_key=base_key,
                        calibration_traffic_key=traffic_key,
                        calibration_changed_pixel_ratio=changed_ratio,
                        confirmed_at=None,
                    )
                )
                midnight = datetime.combine(capture_date, time.min, tzinfo=zone)
                session.add_all(
                    CaptureItem(
                        task_id=task.id,
                        hub_id=hub.id,
                        scheduled_at=midnight
                        + timedelta(minutes=start_minutes + slot * 15),
                        status="pending",
                    )
                    for slot in range(slot_count)
                )
            created_tasks.append(task)
            record_audit(
                session,
                action="task.created",
                entity_type="capture_task",
                entity_id=task.id,
                timezone=timezone,
                detail=(
                    f"date={capture_date.isoformat()}, provider={task_input.provider}, "
                    f"hubs={len(hub_ids)}"
                ),
            )
        session.commit()
        return [_task_payload(task) for task in created_tasks]

    @router.get("")
    def list_tasks(session: SessionDependency) -> list[dict]:
        tasks = session.scalars(select(CaptureTask).order_by(CaptureTask.capture_date.desc())).all()
        return [_task_payload(task) for task in tasks]

    @router.get("/{task_id}")
    def get_task(task_id: int, session: SessionDependency) -> dict:
        task = session.scalar(
            select(CaptureTask)
            .where(CaptureTask.id == task_id)
            .options(selectinload(CaptureTask.snapshots), selectinload(CaptureTask.items))
        )
        if task is None:
            raise HTTPException(status_code=404, detail="采集任务不存在")
        payload = _task_payload(task)
        payload["snapshots"] = [
            _snapshot_payload(snapshot)
            for snapshot in sorted(task.snapshots, key=lambda item: item.id)
        ]
        payload["item_counts"] = dict(Counter(item.status for item in task.items))
        return payload

    @router.post("/{task_id}/cancel")
    def cancel_task(task_id: int, session: SessionDependency) -> dict:
        task = session.get(CaptureTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="采集任务不存在")
        if task.status not in {"awaiting_confirmation", "scheduled"}:
            raise HTTPException(status_code=409, detail="只有尚未开始的任务可以取消")
        session.execute(
            update(CaptureItem)
            .where(
                CaptureItem.task_id == task_id,
                CaptureItem.status.in_(("pending", "retrying")),
            )
            .values(status="cancelled", next_attempt_at=None, lease_until=None)
        )
        task.status = "cancelled"
        task.finished_at = datetime.now(zone)
        record_audit(
            session,
            action="task.cancelled",
            entity_type="capture_task",
            entity_id=task.id,
            timezone=timezone,
        )
        session.commit()
        return _task_payload(task)

    @router.delete("/{task_id}")
    def delete_task(task_id: int, session: SessionDependency) -> dict:
        task = session.get(CaptureTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="采集任务不存在")
        if task.status != "cancelled":
            raise HTTPException(status_code=409, detail="只有已取消的任务可以删除")
        record_audit(
            session,
            action="task.deleted",
            entity_type="capture_task",
            entity_id=task.id,
            timezone=timezone,
            detail=f"date={task.capture_date.isoformat()}",
        )
        session.delete(task)
        session.commit()
        return {"deleted_task_id": task_id}

    @router.get("/{task_id}/snapshots/{hub_id}/calibration-traffic")
    def snapshot_calibration_traffic(
        task_id: int, hub_id: int, session: SessionDependency
    ) -> FileResponse:
        snapshot = session.scalar(
            select(TaskHubSnapshot).where(
                TaskHubSnapshot.task_id == task_id,
                TaskHubSnapshot.hub_id == hub_id,
            )
        )
        if snapshot is None or not snapshot.calibration_traffic_key:
            raise HTTPException(status_code=404, detail="任务范围校准图不存在")
        path = storage_root / snapshot.calibration_traffic_key
        if not path.is_file():
            raise HTTPException(status_code=404, detail="任务范围校准图文件不存在")
        return FileResponse(path, media_type="image/png")

    @router.post("/{task_id}/snapshots/{hub_id}/confirm")
    def confirm_snapshot_range(
        task_id: int, hub_id: int, session: SessionDependency
    ) -> dict:
        task = session.get(CaptureTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="采集任务不存在")
        if task.status not in {"awaiting_confirmation", "scheduled"}:
            raise HTTPException(status_code=409, detail="当前任务不能确认范围")
        snapshot = session.scalar(
            select(TaskHubSnapshot).where(
                TaskHubSnapshot.task_id == task_id,
                TaskHubSnapshot.hub_id == hub_id,
            )
        )
        if snapshot is None:
            raise HTTPException(status_code=404, detail="任务不包含该枢纽")
        confirmation = session.execute(
            update(TaskHubSnapshot)
            .where(
                TaskHubSnapshot.id == snapshot.id,
                TaskHubSnapshot.confirmed_at.is_(None),
            )
            .values(confirmed_at=datetime.now(zone))
        )
        if confirmation.rowcount == 1:
            record_audit(
                session,
                action="task.range_confirmed",
                entity_type="task_hub_snapshot",
                entity_id=snapshot.id,
                timezone=timezone,
                detail=f"task_id={task.id}, hub_id={hub_id}",
            )
        confirmed_count = session.scalar(
            select(func.count())
            .select_from(TaskHubSnapshot)
            .where(
                TaskHubSnapshot.task_id == task_id,
                TaskHubSnapshot.confirmed_at.is_not(None),
            )
        ) or 0
        expected_count = session.scalar(
            select(func.count())
            .select_from(TaskHubSnapshot)
            .where(TaskHubSnapshot.task_id == task_id)
        ) or 0
        if confirmed_count == expected_count and task.status == "awaiting_confirmation":
            task.status = "scheduled"
            record_audit(
                session,
                action="task.activated",
                entity_type="capture_task",
                entity_id=task.id,
                timezone=timezone,
                detail=f"confirmed_ranges={confirmed_count}",
            )
        session.commit()
        return {
            "task_id": task.id,
            "task_status": task.status,
            "confirmed_count": confirmed_count,
            "expected_count": expected_count,
        }

    @router.get("/{task_id}/items")
    def list_items(
        task_id: int,
        session: SessionDependency,
        status_filter: Annotated[str | None, Query(alias="status")] = None,
        limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    ) -> list[dict]:
        statement = (
            select(CaptureItem)
            .where(CaptureItem.task_id == task_id)
            .order_by(CaptureItem.scheduled_at, CaptureItem.hub_id)
            .limit(limit)
        )
        if status_filter:
            statement = statement.where(CaptureItem.status == status_filter)
        items = session.scalars(statement).all()
        return [_item_payload(item) for item in items]

    @router.get("/{task_id}/items/{item_id}/image")
    def get_item_image(task_id: int, item_id: int, session: SessionDependency) -> FileResponse:
        item = session.scalar(
            select(CaptureItem).where(
                CaptureItem.id == item_id, CaptureItem.task_id == task_id
            )
        )
        if item is None or not item.storage_key:
            raise HTTPException(status_code=404, detail="采集图片不存在")
        path = storage_root / item.storage_key
        if not path.is_file():
            raise HTTPException(status_code=404, detail="采集图片文件不存在")
        return FileResponse(path, media_type=item.content_type or "image/png")

    return router

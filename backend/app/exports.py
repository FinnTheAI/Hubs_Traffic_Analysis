import csv
import io
import json
import zipfile
from collections import Counter
from collections.abc import Generator
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.audit import record_audit
from app.database import Database
from app.models import CaptureItem, CaptureTask, ExportArtifact


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _artifact_payload(artifact: ExportArtifact) -> dict:
    payload = {
        "id": artifact.id,
        "task_id": artifact.task_id,
        "status": artifact.status,
        "file_size": artifact.file_size,
        "sha256": artifact.sha256,
        "error_summary": artifact.error_summary,
        "created_at": artifact.created_at,
        "ready_at": artifact.ready_at,
        "status_url": f"/api/exports/{artifact.id}",
        "download_url": None,
    }
    if artifact.status == "ready":
        payload["download_url"] = f"/api/exports/{artifact.id}/download"
    return payload


def _manifest_row(
    item: CaptureItem,
    hub_names: dict[int, str],
    image_sizes: dict[int, tuple[int, int]],
) -> dict:
    image_width, image_height = image_sizes.get(item.hub_id, (1024, 1024))
    return {
        "item_id": item.id,
        "task_id": item.task_id,
        "hub_id": item.hub_id,
        "hub_name": hub_names.get(item.hub_id, str(item.hub_id)),
        "scheduled_at": _iso(item.scheduled_at),
        "captured_at": _iso(item.captured_at),
        "status": item.status,
        "attempt_count": item.attempt_count,
        "validation_status": item.validation_status or "",
        "storage_key": item.storage_key or "",
        "content_type": item.content_type or "",
        "image_width": image_width if item.storage_key else "",
        "image_height": image_height if item.storage_key else "",
        "traffic": 1 if item.storage_key else "",
        "http_status": item.http_status or "",
        "provider_code": item.provider_code or "",
        "file_size": item.file_size or "",
        "sha256": item.sha256 or "",
        "error_summary": item.error_summary or "",
    }


def _csv_bytes(rows: list[dict], fieldnames: list[str]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ExportBuilder:
    def __init__(self, database: Database, storage_root: Path, timezone: str) -> None:
        self._database = database
        self._storage_root = storage_root
        self._zone = ZoneInfo(timezone)

    def build(self, artifact_id: int) -> None:
        with self._database.session_factory() as session:
            artifact = session.get(ExportArtifact, artifact_id)
            if artifact is None:
                return
            task = session.scalar(
                select(CaptureTask)
                .where(CaptureTask.id == artifact.task_id)
                .options(selectinload(CaptureTask.snapshots), selectinload(CaptureTask.items))
            )
            if task is None:
                artifact.status = "failed"
                artifact.error_summary = "采集任务不存在"
                session.commit()
                return
            try:
                self._build_archive(task, artifact)
                session.commit()
            except (OSError, zipfile.BadZipFile, ValueError) as exc:
                artifact.status = "failed"
                artifact.error_summary = str(exc)[:500]
                session.commit()

    def _build_archive(self, task: CaptureTask, artifact: ExportArtifact) -> None:
        root_name = (
            f"{task.capture_date.isoformat()}_百度_枢纽路况"
            if task.provider == "baidu"
            else f"{task.capture_date.isoformat()}_枢纽路况"
        )
        hub_names = {snapshot.hub_id: snapshot.hub_name for snapshot in task.snapshots}
        image_sizes = {
            snapshot.hub_id: (snapshot.image_width, snapshot.image_height)
            for snapshot in task.snapshots
        }
        rows = [
            _manifest_row(item, hub_names, image_sizes)
            for item in sorted(task.items, key=lambda value: (value.scheduled_at, value.hub_id))
        ]
        failures = [
            row
            for row in rows
            if row["status"] != "success" or row["validation_status"] != "verified"
        ]
        fieldnames = list(rows[0]) if rows else ["item_id"]
        task_payload = {
            "id": task.id,
            "provider": task.provider,
            "capture_date": task.capture_date.isoformat(),
            "timezone": task.timezone,
            "interval_minutes": task.interval_minutes,
            "start_time": task.start_time,
            "end_time": task.end_time,
            "status": task.status,
            "expected_count": task.expected_count,
            "created_by": "admin",
            "export_schema_version": 1,
            "item_counts": dict(Counter(item.status for item in task.items)),
            "snapshots": [
                {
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
                    "confirmed_at": _iso(snapshot.confirmed_at),
                }
                for snapshot in task.snapshots
            ],
        }

        output_dir = self._storage_root / "exports" / f"task-{task.id}"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{root_name}_导出-{artifact.id}.zip"
        temporary_path = output_dir / f".{artifact.id}.tmp"
        with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(f"{root_name}/manifest.csv", _csv_bytes(rows, fieldnames))
            archive.writestr(
                f"{root_name}/manifest.json",
                json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8"),
            )
            archive.writestr(
                f"{root_name}/failures.csv", _csv_bytes(failures, fieldnames)
            )
            archive.writestr(
                f"{root_name}/task.json",
                json.dumps(task_payload, ensure_ascii=False, indent=2).encode("utf-8"),
            )
            for item in task.items:
                if item.status != "success" or not item.storage_key:
                    continue
                source = self._storage_root / item.storage_key
                if not source.is_file():
                    continue
                hub_name = hub_names.get(item.hub_id, str(item.hub_id))
                archive.write(source, f"{root_name}/{hub_name}/{source.name}")
        temporary_path.replace(output_path)
        content = output_path.read_bytes()
        artifact.status = "ready"
        artifact.storage_key = output_path.relative_to(self._storage_root).as_posix()
        artifact.file_size = len(content)
        artifact.sha256 = sha256(content).hexdigest()
        artifact.ready_at = datetime.now(self._zone)
        artifact.error_summary = None


def create_exports_router(database: Database, storage_root: Path, timezone: str) -> APIRouter:
    router = APIRouter(tags=["exports"])
    builder = ExportBuilder(database, storage_root, timezone)
    zone = ZoneInfo(timezone)

    def get_session() -> Generator[Session, None, None]:
        with database.session_factory() as session:
            yield session

    SessionDependency = Annotated[Session, Depends(get_session)]

    @router.post("/api/tasks/{task_id}/exports", status_code=status.HTTP_202_ACCEPTED)
    def create_export(
        task_id: int,
        background_tasks: BackgroundTasks,
        session: SessionDependency,
    ) -> dict:
        task = session.get(CaptureTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="采集任务不存在")
        if task.status not in {"running", "completed"}:
            raise HTTPException(status_code=409, detail="任务开始采集后才能导出")
        artifact = ExportArtifact(
            task_id=task_id,
            status="pending",
            created_at=datetime.now(zone),
        )
        session.add(artifact)
        session.flush()
        record_audit(
            session,
            action="export.created",
            entity_type="export_artifact",
            entity_id=artifact.id,
            timezone=timezone,
            detail=f"task_id={task_id}",
        )
        session.commit()
        background_tasks.add_task(builder.build, artifact.id)
        return _artifact_payload(artifact)

    @router.get("/api/exports/{artifact_id}")
    def get_export(artifact_id: int, session: SessionDependency) -> dict:
        artifact = session.get(ExportArtifact, artifact_id)
        if artifact is None:
            raise HTTPException(status_code=404, detail="导出记录不存在")
        return _artifact_payload(artifact)

    @router.get("/api/exports/{artifact_id}/download")
    def download_export(artifact_id: int, session: SessionDependency) -> FileResponse:
        artifact = session.get(ExportArtifact, artifact_id)
        if artifact is None or artifact.status != "ready" or not artifact.storage_key:
            raise HTTPException(status_code=404, detail="导出包尚未就绪")
        path = storage_root / artifact.storage_key
        if not path.is_file():
            raise HTTPException(status_code=404, detail="导出包文件不存在")
        if path.stat().st_size != artifact.file_size or _file_sha256(path) != artifact.sha256:
            raise HTTPException(status_code=409, detail="导出包校验失败，请重新生成")
        record_audit(
            session,
            action="export.downloaded",
            entity_type="export_artifact",
            entity_id=artifact.id,
            timezone=timezone,
            detail=f"task_id={artifact.task_id}",
        )
        session.commit()
        return FileResponse(path, media_type="application/zip", filename=path.name)

    return router

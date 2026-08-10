from collections.abc import Generator
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.amap import StaticMapRequest
from app.audit import record_audit
from app.baidu import BaiduMapCaptureClient, BaiduMapCaptureError
from app.calibration import changed_pixel_ratio
from app.database import Database
from app.models import Hub, ProviderCalibration


def provider_calibration_payload(calibration: ProviderCalibration) -> dict:
    return {
        "provider": calibration.provider,
        "area_version": calibration.area_version,
        "status": calibration.status,
        "calibrated_at": calibration.calibrated_at,
        "changed_pixel_ratio": calibration.changed_pixel_ratio,
    }


def create_baidu_calibration_router(
    database: Database,
    storage_root: Path,
    baidu_client: BaiduMapCaptureClient,
    timezone: str,
) -> APIRouter:
    router = APIRouter(prefix="/api/baidu/hubs", tags=["baidu-calibration"])

    def get_session() -> Generator[Session, None, None]:
        with database.session_factory() as session:
            yield session

    SessionDependency = Annotated[Session, Depends(get_session)]

    def get_hub(hub_id: int, session: Session) -> Hub:
        hub = session.scalar(
            select(Hub)
            .where(Hub.id == hub_id)
            .options(selectinload(Hub.area), selectinload(Hub.provider_calibrations))
        )
        if hub is None:
            raise HTTPException(status_code=404, detail="枢纽不存在")
        if hub.area is None:
            raise HTTPException(status_code=409, detail="请先保存默认矩形范围")
        return hub

    def get_calibration(hub: Hub) -> ProviderCalibration | None:
        return next(
            (item for item in hub.provider_calibrations if item.provider == "baidu"), None
        )

    @router.post("/{hub_id}/calibration")
    def calibrate(hub_id: int, session: SessionDependency) -> dict:
        hub = get_hub(hub_id, session)
        area = hub.area
        assert area is not None
        request_values = {
            "center_lng": area.center_lng,
            "center_lat": area.center_lat,
            "zoom": area.zoom,
            "width": area.image_width,
            "height": area.image_height,
            "west": area.west,
            "south": area.south,
            "east": area.east,
            "north": area.north,
        }
        try:
            base = baidu_client.download(StaticMapRequest(**request_values, traffic=False))
            traffic = baidu_client.download(StaticMapRequest(**request_values, traffic=True))
        except BaiduMapCaptureError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        directory = storage_root / "calibrations" / "baidu" / f"hub-{hub.id}" / f"v{area.version}"
        directory.mkdir(parents=True, exist_ok=True)
        base_path = directory / "base.png"
        traffic_path = directory / "traffic.png"
        base_path.write_bytes(base.content)
        traffic_path.write_bytes(traffic.content)
        calibration = get_calibration(hub)
        if calibration is None:
            calibration = ProviderCalibration(provider="baidu", hub_id=hub.id)
            session.add(calibration)
        calibration.area_version = area.version
        calibration.status = "review_required"
        calibration.calibrated_at = None
        calibration.base_key = base_path.relative_to(storage_root).as_posix()
        calibration.traffic_key = traffic_path.relative_to(storage_root).as_posix()
        calibration.changed_pixel_ratio = changed_pixel_ratio(base.content, traffic.content)
        calibration.center_lng = traffic.center_lng
        calibration.center_lat = traffic.center_lat
        calibration.zoom = traffic.zoom
        calibration.actual_west = traffic.actual_west
        calibration.actual_south = traffic.actual_south
        calibration.actual_east = traffic.actual_east
        calibration.actual_north = traffic.actual_north
        session.commit()
        return provider_calibration_payload(calibration)

    @router.get("/{hub_id}/calibration/{mode}")
    def preview(hub_id: int, mode: str, session: SessionDependency) -> FileResponse:
        hub = get_hub(hub_id, session)
        calibration = get_calibration(hub)
        key = {
            "base": calibration.base_key if calibration else None,
            "traffic": calibration.traffic_key if calibration else None,
        }.get(mode)
        if not key:
            raise HTTPException(status_code=404, detail="百度校准图片尚未生成")
        path = storage_root / key
        if not path.is_file():
            raise HTTPException(status_code=404, detail="百度校准图片不存在")
        return FileResponse(path, media_type="image/png")

    @router.post("/{hub_id}/calibration/confirm")
    def confirm(hub_id: int, session: SessionDependency) -> dict:
        hub = get_hub(hub_id, session)
        area = hub.area
        calibration = get_calibration(hub)
        if (
            area is None
            or calibration is None
            or calibration.area_version != area.version
            or calibration.status != "review_required"
        ):
            raise HTTPException(status_code=409, detail="请先生成并检查百度校准对照图")
        calibration.status = "calibrated"
        calibration.calibrated_at = datetime.now(ZoneInfo(timezone))
        record_audit(
            session,
            action="area.calibrated",
            entity_type="hub",
            entity_id=hub.id,
            timezone=timezone,
            detail=f"provider=baidu, area_version={area.version}",
        )
        session.commit()
        return provider_calibration_payload(calibration)

    return router

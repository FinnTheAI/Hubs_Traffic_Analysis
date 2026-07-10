from collections.abc import Generator
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from PIL import Image, ImageChops
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.amap import AmapStaticMapClient, AmapStaticMapError, StaticMapRequest
from app.audit import record_audit
from app.database import Database
from app.geo import Bounds, map_view_for_bounds
from app.hubs import TRAFFIC_SAFE_MAX_ZOOM, area_payload
from app.models import Hub


def changed_pixel_ratio(base_content: bytes, traffic_content: bytes) -> float:
    with (
        Image.open(BytesIO(base_content)).convert("RGB") as base,
        Image.open(BytesIO(traffic_content)).convert("RGB") as traffic,
    ):
        difference = ImageChops.difference(base, traffic).convert("L")
        unchanged_pixels = difference.histogram()[0]
        return 1.0 - unchanged_pixels / (base.width * base.height)


def create_calibration_router(
    database: Database,
    storage_root: Path,
    amap_client: AmapStaticMapClient,
    timezone: str,
) -> APIRouter:
    router = APIRouter(prefix="/api/hubs", tags=["calibration"])
    storage_root.mkdir(parents=True, exist_ok=True)

    def get_session() -> Generator[Session, None, None]:
        with database.session_factory() as session:
            yield session

    SessionDependency = Annotated[Session, Depends(get_session)]

    def get_hub_with_area(hub_id: int, session: Session) -> Hub:
        hub = session.scalar(
            select(Hub).where(Hub.id == hub_id).options(selectinload(Hub.area))
        )
        if hub is None:
            raise HTTPException(status_code=404, detail="枢纽不存在")
        if hub.area is None:
            raise HTTPException(status_code=409, detail="请先保存默认矩形范围")
        return hub

    @router.post("/{hub_id}/calibration")
    def calibrate(hub_id: int, session: SessionDependency) -> dict:
        hub = get_hub_with_area(hub_id, session)
        area = hub.area
        assert area is not None
        # Recompute here as well so areas saved before the traffic-safe zoom
        # cap was introduced cannot keep producing blank zoom-17 overlays.
        view = map_view_for_bounds(
            Bounds(west=area.west, south=area.south, east=area.east, north=area.north),
            width=area.image_width,
            height=area.image_height,
            max_zoom=TRAFFIC_SAFE_MAX_ZOOM,
        )
        area.center_lng = view.center_lng
        area.center_lat = view.center_lat
        area.zoom = view.zoom
        area.actual_west = view.actual_bounds.west
        area.actual_south = view.actual_bounds.south
        area.actual_east = view.actual_bounds.east
        area.actual_north = view.actual_bounds.north
        request_values = {
            "center_lng": area.center_lng,
            "center_lat": area.center_lat,
            "zoom": area.zoom,
            "width": area.image_width,
            "height": area.image_height,
        }
        try:
            base_image = amap_client.download(StaticMapRequest(**request_values, traffic=False))
            traffic_image = amap_client.download(StaticMapRequest(**request_values, traffic=True))
        except AmapStaticMapError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        calibration_dir = storage_root / "calibrations" / f"hub-{hub.id}" / f"v{area.version}"
        calibration_dir.mkdir(parents=True, exist_ok=True)
        base_path = calibration_dir / "base.png"
        traffic_path = calibration_dir / "traffic.png"
        base_path.write_bytes(base_image.content)
        traffic_path.write_bytes(traffic_image.content)

        area.calibration_base_key = base_path.relative_to(storage_root).as_posix()
        area.calibration_traffic_key = traffic_path.relative_to(storage_root).as_posix()
        area.changed_pixel_ratio = changed_pixel_ratio(base_image.content, traffic_image.content)
        area.calibration_status = "review_required"
        area.calibrated_at = None
        session.commit()
        return area_payload(area) or {}

    @router.get("/{hub_id}/calibration/{mode}")
    def calibration_preview(hub_id: int, mode: str, session: SessionDependency) -> FileResponse:
        hub = get_hub_with_area(hub_id, session)
        area = hub.area
        assert area is not None
        storage_key = {
            "base": area.calibration_base_key,
            "traffic": area.calibration_traffic_key,
        }.get(mode)
        if not storage_key:
            raise HTTPException(status_code=404, detail="校准图片尚未生成")
        path = storage_root / storage_key
        if not path.is_file():
            raise HTTPException(status_code=404, detail="校准图片不存在")
        return FileResponse(path, media_type="image/png")

    @router.post("/{hub_id}/calibration/confirm")
    def confirm_calibration(hub_id: int, session: SessionDependency) -> dict:
        hub = get_hub_with_area(hub_id, session)
        area = hub.area
        assert area is not None
        if area.calibration_status != "review_required":
            raise HTTPException(status_code=409, detail="请先生成并检查校准对照图")
        area.calibration_status = "calibrated"
        area.calibrated_at = datetime.now(ZoneInfo(timezone))
        record_audit(
            session,
            action="area.calibrated",
            entity_type="hub",
            entity_id=hub.id,
            timezone=timezone,
            detail=f"area_version={area.version}",
        )
        session.commit()
        return area_payload(area) or {}

    return router

from collections.abc import Generator
from dataclasses import asdict, dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.audit import record_audit
from app.database import Database
from app.geo import Bounds, constrain_bounds_to_aspect, map_view_for_bounds
from app.models import AreaProfile, Hub


@dataclass(frozen=True)
class SeedHub:
    name: str
    city: str
    kind: str
    longitude: float
    latitude: float
    bounds: Bounds


# The first ten bounds are frozen from completed capture task #3 on 2026-07-11.
# Panjin Station uses a roughly 2 km square around the AMap POI coordinate
# verified on 2026-08-14. Fresh installations must still generate and confirm
# provider calibration previews with their own credentials.
SEED_HUBS = [
    SeedHub(
        "广州南站",
        "广州",
        "铁路站",
        113.2690,
        22.9880,
        Bounds(113.25984801194272, 22.979495999999976, 113.27897498805726, 22.997103999999997),
    ),
    SeedHub(
        "上海虹桥站",
        "上海",
        "铁路站",
        121.3270,
        31.2000,
        Bounds(121.31359399999997, 31.186273907103782, 121.33199100000002, 31.202011017528143),
    ),
    SeedHub(
        "南京南站",
        "南京",
        "铁路站",
        118.7969,
        31.9680,
        Bounds(118.79171600000006, 31.963257409407213, 118.80588399999999, 31.975276580242042),
    ),
    SeedHub(
        "郑州东站",
        "郑州",
        "铁路站",
        113.7720,
        34.7590,
        Bounds(113.77333179798961, 34.754583999999994, 113.78539920201041, 34.764498),
    ),
    SeedHub(
        "北京南站",
        "北京",
        "铁路站",
        116.3785,
        39.8652,
        Bounds(116.37337500000001, 39.859372646974116, 116.385853, 39.8689503383457),
    ),
    SeedHub(
        "武汉站",
        "武汉",
        "铁路站",
        114.4244,
        30.6062,
        Bounds(114.41894923215762, 30.601928, 114.43106176784238, 30.612352999999995),
    ),
    SeedHub(
        "北京首都T3航站楼",
        "北京",
        "机场航站楼",
        116.6159,
        40.0520,
        Bounds(116.60413060611154, 40.042990990991, 116.62766939388854, 40.06100900900903),
    ),
    SeedHub(
        "武汉天河T3航站楼",
        "武汉",
        "机场航站楼",
        114.2170,
        30.7760,
        Bounds(114.199635, 30.756120581066575, 114.22605299999998, 30.778820259727393),
    ),
    SeedHub(
        "北京西站",
        "北京",
        "铁路站",
        116.3212,
        39.8948,
        Bounds(116.31517998486453, 39.88926199999998, 116.32705901513549, 39.898376),
    ),
    SeedHub(
        "广州东站",
        "广州",
        "铁路站",
        113.3240,
        23.1500,
        Bounds(113.32077439827293, 23.147103999999995, 113.3307356017271, 23.156262999999978),
    ),
    SeedHub(
        "盘锦站",
        "盘锦",
        "铁路站",
        122.063029,
        41.197737,
        Bounds(122.05109031810555, 41.1887538471588, 122.07496768189445, 41.20672015284119),
    ),
]

IMAGE_SIZES = {
    "1:1": (1024, 1024),
    "4:3": (1024, 768),
    "16:9": (1024, 576),
}

# AMap's static-map traffic overlay can return a valid image without drawing
# traffic lines at zoom 17. Zoom 16 is the highest level verified to render the
# overlay consistently around every configured transport hub.
TRAFFIC_SAFE_MAX_ZOOM = 16


class AreaInput(BaseModel):
    west: float
    south: float
    east: float
    north: float
    aspect_ratio: Literal["1:1", "4:3", "16:9"] = "1:1"


def seed_hubs(database: Database) -> None:
    with database.session_factory() as session:
        seed_names = [seed.name for seed in SEED_HUBS]
        existing_hubs = {
            hub.name: hub
            for hub in session.scalars(select(Hub).where(Hub.name.in_(seed_names))).all()
        }
        added_hubs: list[Hub] = []
        for index, seed in enumerate(SEED_HUBS, 1):
            hub = existing_hubs.get(seed.name)
            if hub is None:
                hub = Hub(
                    name=seed.name,
                    city=seed.city,
                    kind=seed.kind,
                    center_lng=seed.longitude,
                    center_lat=seed.latitude,
                    sort_order=index,
                )
                added_hubs.append(hub)
            if hub.area is not None:
                continue
            view = map_view_for_bounds(
                seed.bounds,
                width=IMAGE_SIZES["1:1"][0],
                height=IMAGE_SIZES["1:1"][1],
                max_zoom=TRAFFIC_SAFE_MAX_ZOOM,
            )
            hub.area = AreaProfile(
                **asdict(seed.bounds),
                center_lng=view.center_lng,
                center_lat=view.center_lat,
                zoom=view.zoom,
                actual_west=view.actual_bounds.west,
                actual_south=view.actual_bounds.south,
                actual_east=view.actual_bounds.east,
                actual_north=view.actual_bounds.north,
                aspect_ratio="1:1",
                image_width=1024,
                image_height=1024,
                calibration_status="pending",
                version=1,
            )
        session.add_all(added_hubs)
        try:
            session.commit()
        except IntegrityError:
            # API and Worker start together and may both notice a newly added
            # seed. Treat the competing insert as success only when the other
            # process completed every required hub and default area.
            session.rollback()
            reconciled_hubs = session.scalars(
                select(Hub)
                .where(Hub.name.in_(seed_names))
                .options(selectinload(Hub.area))
            ).all()
            if len(reconciled_hubs) != len(SEED_HUBS) or any(
                hub.area is None for hub in reconciled_hubs
            ):
                raise


def area_payload(area: AreaProfile | None) -> dict | None:
    if area is None:
        return None
    return {
        "id": area.id,
        "west": area.west,
        "south": area.south,
        "east": area.east,
        "north": area.north,
        "center_lng": area.center_lng,
        "center_lat": area.center_lat,
        "zoom": area.zoom,
        "actual_west": area.actual_west,
        "actual_south": area.actual_south,
        "actual_east": area.actual_east,
        "actual_north": area.actual_north,
        "aspect_ratio": area.aspect_ratio,
        "image_width": area.image_width,
        "image_height": area.image_height,
        "calibration_status": area.calibration_status,
        "calibrated_at": area.calibrated_at,
        "changed_pixel_ratio": area.changed_pixel_ratio,
        "version": area.version,
    }


def hub_payload(hub: Hub) -> dict:
    return {
        "id": hub.id,
        "name": hub.name,
        "city": hub.city,
        "kind": hub.kind,
        "center_lng": hub.center_lng,
        "center_lat": hub.center_lat,
        "active": hub.active,
        "area": area_payload(hub.area),
        "provider_calibrations": {
            calibration.provider: {
                "provider": calibration.provider,
                "area_version": calibration.area_version,
                "status": calibration.status,
                "calibrated_at": calibration.calibrated_at,
                "changed_pixel_ratio": calibration.changed_pixel_ratio,
            }
            for calibration in hub.provider_calibrations
        },
    }


def create_hubs_router(database: Database, timezone: str) -> APIRouter:
    router = APIRouter(prefix="/api/hubs", tags=["hubs"])

    def get_session() -> Generator[Session, None, None]:
        with database.session_factory() as session:
            yield session

    SessionDependency = Annotated[Session, Depends(get_session)]

    @router.get("")
    def list_hubs(session: SessionDependency) -> list[dict]:
        hubs = session.scalars(
            select(Hub)
            .options(selectinload(Hub.area), selectinload(Hub.provider_calibrations))
            .order_by(Hub.sort_order)
        ).all()
        return [hub_payload(hub) for hub in hubs]

    @router.get("/{hub_id}")
    def get_hub(hub_id: int, session: SessionDependency) -> dict:
        hub = session.scalar(
            select(Hub)
            .where(Hub.id == hub_id)
            .options(selectinload(Hub.area), selectinload(Hub.provider_calibrations))
        )
        if hub is None:
            raise HTTPException(status_code=404, detail="枢纽不存在")
        return hub_payload(hub)

    @router.put("/{hub_id}/area")
    def save_area(hub_id: int, area_input: AreaInput, session: SessionDependency) -> dict:
        hub = session.scalar(
            select(Hub)
            .where(Hub.id == hub_id)
            .options(selectinload(Hub.area), selectinload(Hub.provider_calibrations))
        )
        if hub is None:
            raise HTTPException(status_code=404, detail="枢纽不存在")
        try:
            image_width, image_height = IMAGE_SIZES[area_input.aspect_ratio]
            selected_bounds = Bounds(
                west=area_input.west,
                south=area_input.south,
                east=area_input.east,
                north=area_input.north,
            )
            selected_bounds = constrain_bounds_to_aspect(
                selected_bounds, width=image_width, height=image_height
            )
            view = map_view_for_bounds(
                selected_bounds,
                width=image_width,
                height=image_height,
                max_zoom=TRAFFIC_SAFE_MAX_ZOOM,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        values = {
            **asdict(selected_bounds),
            "center_lng": view.center_lng,
            "center_lat": view.center_lat,
            "zoom": view.zoom,
            "actual_west": view.actual_bounds.west,
            "actual_south": view.actual_bounds.south,
            "actual_east": view.actual_bounds.east,
            "actual_north": view.actual_bounds.north,
            "aspect_ratio": area_input.aspect_ratio,
            "image_width": image_width,
            "image_height": image_height,
            "calibration_status": "pending",
            "calibrated_at": None,
            "calibration_base_key": None,
            "calibration_traffic_key": None,
            "changed_pixel_ratio": None,
        }
        if hub.area is None:
            hub.area = AreaProfile(**values, version=1)
        else:
            for key, value in values.items():
                setattr(hub.area, key, value)
            hub.area.version += 1
        hub.provider_calibrations.clear()
        record_audit(
            session,
            action="area.saved",
            entity_type="hub",
            entity_id=hub.id,
            timezone=timezone,
            detail=f"area_version={hub.area.version}",
        )
        session.commit()
        return area_payload(hub.area) or {}

    return router

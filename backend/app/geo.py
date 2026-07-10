import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Bounds:
    west: float
    south: float
    east: float
    north: float


@dataclass(frozen=True)
class MapView:
    center_lng: float
    center_lat: float
    zoom: int
    actual_bounds: Bounds


def constrain_bounds_to_aspect(
    bounds: Bounds, *, width: int, height: int
) -> Bounds:
    if width <= 0 or height <= 0:
        raise ValueError("图片尺寸必须为正数")
    if not (-180 <= bounds.west < bounds.east <= 180):
        raise ValueError("经度范围无效")
    if not (-85.05112878 <= bounds.south < bounds.north <= 85.05112878):
        raise ValueError("纬度范围无效")
    west_x = _mercator_x(bounds.west)
    east_x = _mercator_x(bounds.east)
    north_y = _mercator_y(bounds.north)
    south_y = _mercator_y(bounds.south)
    center_x = (west_x + east_x) / 2
    center_y = (north_y + south_y) / 2
    span_x = east_x - west_x
    span_y = south_y - north_y
    target_ratio = width / height
    if span_x / span_y < target_ratio:
        span_x = span_y * target_ratio
    else:
        span_y = span_x / target_ratio
    return Bounds(
        west=_longitude(center_x - span_x / 2),
        south=_latitude(center_y + span_y / 2),
        east=_longitude(center_x + span_x / 2),
        north=_latitude(center_y - span_y / 2),
    )


def _mercator_x(longitude: float) -> float:
    return (longitude + 180.0) / 360.0


def _mercator_y(latitude: float) -> float:
    latitude = max(-85.05112878, min(85.05112878, latitude))
    radians = math.radians(latitude)
    return (1.0 - math.asinh(math.tan(radians)) / math.pi) / 2.0


def _longitude(x: float) -> float:
    return x * 360.0 - 180.0


def _latitude(y: float) -> float:
    return math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y))))


def map_view_for_bounds(
    bounds: Bounds,
    *,
    width: int = 1024,
    height: int = 1024,
    tile_size: int = 256,
    min_zoom: int = 1,
    max_zoom: int = 17,
) -> MapView:
    if not (-180 <= bounds.west < bounds.east <= 180):
        raise ValueError("经度范围无效")
    if not (-85.05112878 <= bounds.south < bounds.north <= 85.05112878):
        raise ValueError("纬度范围无效")

    west_x = _mercator_x(bounds.west)
    east_x = _mercator_x(bounds.east)
    north_y = _mercator_y(bounds.north)
    south_y = _mercator_y(bounds.south)
    span_x = east_x - west_x
    span_y = south_y - north_y
    zoom_x = math.log2(width / (tile_size * span_x))
    zoom_y = math.log2(height / (tile_size * span_y))
    zoom = max(min_zoom, min(max_zoom, math.floor(min(zoom_x, zoom_y))))

    center_x = (west_x + east_x) / 2.0
    center_y = (north_y + south_y) / 2.0
    world_pixels = tile_size * (2**zoom)
    half_width = width / (2.0 * world_pixels)
    half_height = height / (2.0 * world_pixels)

    return MapView(
        center_lng=_longitude(center_x),
        center_lat=_latitude(center_y),
        zoom=zoom,
        actual_bounds=Bounds(
            west=_longitude(center_x - half_width),
            south=_latitude(center_y + half_height),
            east=_longitude(center_x + half_width),
            north=_latitude(center_y - half_height),
        ),
    )

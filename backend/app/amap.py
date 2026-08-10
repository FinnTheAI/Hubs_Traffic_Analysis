from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO

import httpx
from PIL import Image, UnidentifiedImageError


class AmapStaticMapError(RuntimeError):
    """A safe-to-display error raised for an invalid AMap response."""


@dataclass(frozen=True)
class StaticMapRequest:
    center_lng: float
    center_lat: float
    zoom: int
    traffic: bool = True
    width: int = 1024
    height: int = 1024
    west: float | None = None
    south: float | None = None
    east: float | None = None
    north: float | None = None


@dataclass(frozen=True)
class StaticMapImage:
    content: bytes
    content_type: str
    width: int
    height: int
    sha256: str
    center_lng: float | None = None
    center_lat: float | None = None
    zoom: int | None = None
    actual_west: float | None = None
    actual_south: float | None = None
    actual_east: float | None = None
    actual_north: float | None = None


class AmapStaticMapClient:
    endpoint = "https://restapi.amap.com/v3/staticmap"

    def __init__(
        self,
        *,
        key: str,
        transport: httpx.BaseTransport | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._key = key
        self._client = httpx.Client(transport=transport, timeout=timeout_seconds)

    def download(self, request: StaticMapRequest) -> StaticMapImage:
        try:
            response = self._client.get(
                self.endpoint,
                params={
                    "key": self._key,
                    "location": f"{request.center_lng:.6f},{request.center_lat:.6f}",
                    "zoom": str(request.zoom),
                    "size": f"{request.width}*{request.height}",
                    "scale": "1",
                    "traffic": "1" if request.traffic else "0",
                },
            )
        except httpx.RequestError as exc:
            raise AmapStaticMapError("高德静态地图网络请求失败，将在采集窗口内重试。") from exc
        content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
        if response.status_code != 200 or not content_type.startswith("image/"):
            provider_detail = ""
            try:
                payload = response.json()
                info = str(payload.get("info", "UNKNOWN_ERROR"))[:80]
                infocode = str(payload.get("infocode", ""))[:20]
                provider_detail = f"（{info}/{infocode}）"
            except (ValueError, AttributeError):
                pass
            raise AmapStaticMapError(
                f"高德静态地图请求失败{provider_detail}，请检查Key类型、额度和网络。"
            )

        try:
            with Image.open(BytesIO(response.content)) as image:
                width, height = image.size
                image.verify()
        except (UnidentifiedImageError, OSError) as exc:
            raise AmapStaticMapError("高德返回的内容不是有效图片。") from exc

        if (width, height) != (request.width, request.height):
            raise AmapStaticMapError(
                f"静态地图尺寸异常：期望{request.width}×{request.height}，"
                f"实际{width}×{height}。"
            )

        return StaticMapImage(
            content=response.content,
            content_type=content_type,
            width=width,
            height=height,
            sha256=sha256(response.content).hexdigest(),
        )

    def close(self) -> None:
        self._client.close()

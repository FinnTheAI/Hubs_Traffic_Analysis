from io import BytesIO

import httpx
import pytest
from PIL import Image

from app.amap import AmapStaticMapClient, AmapStaticMapError, StaticMapRequest


def make_png(width: int = 1024, height: int = 1024) -> bytes:
    output = BytesIO()
    Image.new("RGB", (width, height), color=(240, 240, 240)).save(output, format="PNG")
    return output.getvalue()


def test_static_map_download_returns_verified_traffic_image():
    observed_request: httpx.Request | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal observed_request
        observed_request = request
        return httpx.Response(
            200,
            content=make_png(),
            headers={"content-type": "image/png"},
        )

    client = AmapStaticMapClient(
        key="web-secret-key",
        transport=httpx.MockTransport(handler),
    )

    image = client.download(
        StaticMapRequest(
            center_lng=114.4244,
            center_lat=30.6062,
            zoom=15,
            traffic=True,
        )
    )

    assert image.width == 1024
    assert image.height == 1024
    assert image.content_type == "image/png"
    assert len(image.sha256) == 64
    assert observed_request is not None
    assert observed_request.url.params["traffic"] == "1"
    assert observed_request.url.params["size"] == "1024*1024"
    assert observed_request.url.params["scale"] == "1"
    assert observed_request.url.params["key"] == "web-secret-key"


def test_static_map_error_is_readable_and_does_not_expose_key():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "0", "info": "USERKEY_PLAT_NOMATCH", "infocode": "10009"},
        )

    client = AmapStaticMapClient(
        key="web-secret-key",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(AmapStaticMapError) as error:
        client.download(StaticMapRequest(center_lng=114.4244, center_lat=30.6062, zoom=15))

    assert "USERKEY_PLAT_NOMATCH" in str(error.value)
    assert "web-secret-key" not in str(error.value)


def test_network_timeout_becomes_retryable_safe_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("request with key=web-secret-key timed out", request=request)

    client = AmapStaticMapClient(
        key="web-secret-key",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(AmapStaticMapError) as error:
        client.download(StaticMapRequest(center_lng=114.4244, center_lat=30.6062, zoom=15))

    assert "网络" in str(error.value)
    assert "web-secret-key" not in str(error.value)

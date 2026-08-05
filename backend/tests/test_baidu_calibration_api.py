from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.amap import StaticMapImage, StaticMapRequest
from app.main import create_app
from app.settings import Settings


def map_png(with_traffic: bool, width: int, height: int) -> bytes:
    image = Image.new("RGB", (width, height), color=(245, 245, 245))
    if with_traffic:
        ImageDraw.Draw(image).line(
            (40, height // 2, width - 40, height // 2), fill=(20, 180, 80), width=8
        )
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class FakeBaiduCaptureClient:
    def __init__(self) -> None:
        self.requests: list[StaticMapRequest] = []

    def download(self, request: StaticMapRequest) -> StaticMapImage:
        self.requests.append(request)
        content = map_png(request.traffic, request.width, request.height)
        return StaticMapImage(
            content=content,
            content_type="image/png",
            width=request.width,
            height=request.height,
            sha256="a" * 64,
        )


def test_baidu_calibration_is_independent_from_amap(tmp_path):
    settings = Settings(
        auth_required=False,
        baidu_browser_ak="baidu-browser-secret",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    baidu_client = FakeBaiduCaptureClient()

    with TestClient(
        create_app(settings, baidu_capture_client=baidu_client)
    ) as client:
        hub = client.get("/api/hubs").json()[0]
        assert hub["area"]["calibration_status"] == "pending"

        calibration = client.post(f"/api/baidu/hubs/{hub['id']}/calibration")
        traffic_preview = client.get(
            f"/api/baidu/hubs/{hub['id']}/calibration/traffic"
        )
        confirmation = client.post(
            f"/api/baidu/hubs/{hub['id']}/calibration/confirm"
        )
        refreshed = client.get(f"/api/hubs/{hub['id']}").json()

    assert calibration.status_code == 200
    assert calibration.json()["status"] == "review_required"
    assert calibration.json()["changed_pixel_ratio"] > 0
    assert traffic_preview.status_code == 200
    assert confirmation.json()["status"] == "calibrated"
    assert refreshed["area"]["calibration_status"] == "pending"
    assert refreshed["provider_calibrations"]["baidu"]["status"] == "calibrated"
    assert [request.traffic for request in baidu_client.requests] == [False, True]
    assert all((request.width, request.height) == (1024, 1024) for request in baidu_client.requests)

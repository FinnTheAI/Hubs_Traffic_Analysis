from io import BytesIO

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import text

from app.amap import AmapStaticMapClient
from app.main import create_app
from app.settings import Settings


def map_png(with_traffic: bool, width: int, height: int) -> bytes:
    image = Image.new("RGB", (width, height), color=(245, 245, 245))
    if with_traffic:
        draw = ImageDraw.Draw(image)
        draw.line((40, height // 2, width - 40, height // 2), fill=(20, 180, 80), width=8)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_area_must_be_compared_and_confirmed_before_it_is_calibrated(tmp_path):
    observed_sizes: list[str] = []
    observed_zooms: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        size = request.url.params["size"]
        observed_sizes.append(size)
        observed_zooms.append(request.url.params["zoom"])
        width, height = (int(value) for value in size.split("*"))
        return httpx.Response(
            200,
            content=map_png(request.url.params["traffic"] == "1", width, height),
            headers={"content-type": "image/png"},
        )

    settings = Settings(
        auth_required=False,
        amap_web_service_key="web-secret-key",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    amap_client = AmapStaticMapClient(
        key=settings.amap_web_service_key,
        transport=httpx.MockTransport(handler),
    )

    with TestClient(create_app(settings, static_map_client=amap_client)) as client:
        hub_id = client.get("/api/hubs").json()[0]["id"]
        client.put(
            f"/api/hubs/{hub_id}/area",
            json={
                "west": 113.257,
                "south": 22.979,
                "east": 113.281,
                "north": 22.997,
                "aspect_ratio": "4:3",
            },
        )
        # Simulate an area saved by a version that allowed zoom 17.
        with client.app.state.database.session_factory() as session:
            session.execute(text("UPDATE area_profiles SET zoom = 17"))
            session.commit()
        calibration = client.post(f"/api/hubs/{hub_id}/calibration")
        traffic_preview = client.get(f"/api/hubs/{hub_id}/calibration/traffic")
        confirmation = client.post(f"/api/hubs/{hub_id}/calibration/confirm")

    assert calibration.status_code == 200
    assert calibration.json()["calibration_status"] == "review_required"
    assert calibration.json()["changed_pixel_ratio"] > 0
    assert traffic_preview.status_code == 200
    assert traffic_preview.headers["content-type"] == "image/png"
    assert confirmation.json()["calibration_status"] == "calibrated"
    assert confirmation.json()["calibrated_at"] is not None
    assert observed_sizes == ["1024*768", "1024*768"]
    assert observed_zooms == ["15", "15"]

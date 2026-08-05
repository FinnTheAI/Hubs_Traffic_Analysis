from datetime import datetime, time
from io import BytesIO
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.amap import StaticMapImage, StaticMapRequest
from app.main import create_app
from app.models import AreaProfile
from app.settings import Settings
from app.worker import CaptureWorker


class FakeBaiduClient:
    def __init__(self) -> None:
        self.requests: list[StaticMapRequest] = []

    def download(self, request: StaticMapRequest) -> StaticMapImage:
        self.requests.append(request)
        image = Image.new("RGB", (request.width, request.height), (245, 245, 245))
        if request.traffic:
            ImageDraw.Draw(image).line((20, 500, 1000, 500), fill=(20, 180, 80), width=8)
        output = BytesIO()
        image.save(output, "PNG")
        content = output.getvalue()
        return StaticMapImage(
            content,
            "image/png",
            request.width,
            request.height,
            "b" * 64,
            center_lng=request.center_lng + 0.001,
            center_lat=request.center_lat + 0.001,
            zoom=15,
            actual_west=(request.west or 0) - 0.001,
            actual_south=(request.south or 0) - 0.001,
            actual_east=(request.east or 0) + 0.001,
            actual_north=(request.north or 0) + 0.001,
        )


def test_baidu_task_uses_independent_calibration_and_capture_pipeline(tmp_path):
    zone = ZoneInfo("Asia/Hong_Kong")
    capture_date = datetime.now(zone).date()
    settings = Settings(
        auth_required=False,
        amap_web_service_key="amap-secret",
        baidu_browser_ak="baidu-secret",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    baidu = FakeBaiduClient()
    app = create_app(settings, baidu_capture_client=baidu)

    with TestClient(app) as client:
        hub = client.get("/api/hubs").json()[0]
        client.post(f"/api/baidu/hubs/{hub['id']}/calibration")
        client.post(f"/api/baidu/hubs/{hub['id']}/calibration/confirm")
        response = client.post(
            "/api/tasks",
            json={
                "provider": "baidu",
                "dates": [capture_date.isoformat()],
                "hub_ids": [hub["id"]],
                "start_time": "00:00",
                "end_time": "00:00",
            },
        )
        task = response.json()[0]
        task_detail = client.get(f"/api/tasks/{task['id']}").json()
        with app.state.database.session_factory() as session:
            area = session.query(AreaProfile).filter_by(hub_id=hub["id"]).one()
            area.calibration_status = "calibrated"
            area.calibration_base_key = "amap/base.png"
            area.calibration_traffic_key = "amap/traffic.png"
            session.commit()
        amap_same_day = client.post(
            "/api/tasks",
            json={
                "provider": "amap",
                "dates": [capture_date.isoformat()],
                "hub_ids": [hub["id"]],
                "start_time": "00:00",
                "end_time": "00:00",
            },
        )
        client.post(f"/api/tasks/{task['id']}/snapshots/{hub['id']}/confirm")
        worker = CaptureWorker(
            database=app.state.database,
            amap_client=app.state.static_map_client,
            baidu_client=baidu,
            storage_root=settings.storage_root,
            timezone=settings.timezone,
            max_qps=1,
            sleep=lambda _: None,
        )
        worker.run_once(
            now=datetime.combine(capture_date, time(0, 0, 20), tzinfo=zone), limit=1
        )
        items = client.get(f"/api/tasks/{task['id']}/items").json()

    assert response.status_code == 201
    assert amap_same_day.status_code == 201
    assert task["provider"] == "baidu"
    assert task_detail["snapshots"][0]["zoom"] == 15
    assert task_detail["snapshots"][0]["actual_west"] < task_detail["snapshots"][0]["west"]
    assert items[0]["status"] == "success"
    assert items[0]["provider_code"] == "BAIDU_JSAPI"
    assert items[0]["storage_key"].startswith("captures/baidu/")
    assert baidu.requests[-1].traffic is True
    assert baidu.requests[-1].west is not None

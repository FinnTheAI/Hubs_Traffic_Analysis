from datetime import datetime, time
from io import BytesIO
from zoneinfo import ZoneInfo

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.amap import AmapStaticMapClient
from app.main import create_app
from app.settings import Settings
from app.worker import CaptureWorker


def map_png(with_traffic: bool) -> bytes:
    image = Image.new("RGB", (1024, 1024), color=(245, 245, 245))
    if with_traffic:
        ImageDraw.Draw(image).line((40, 512, 984, 512), fill=(15, 170, 70), width=10)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_worker_waits_until_user_confirms_every_task_range(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=map_png(request.url.params["traffic"] == "1"),
            headers={"content-type": "image/png"},
        )

    zone = ZoneInfo("Asia/Hong_Kong")
    capture_date = datetime.now(zone).date()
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
    app = create_app(settings, static_map_client=amap_client)

    with TestClient(app) as client:
        hubs = client.get("/api/hubs").json()[:2]
        for index, hub in enumerate(hubs):
            west = 113.25 + index
            client.put(
                f"/api/hubs/{hub['id']}/area",
                json={
                    "west": west,
                    "south": 22.98,
                    "east": west + 0.02,
                    "north": 23.0,
                },
            )
            client.post(f"/api/hubs/{hub['id']}/calibration")
            client.post(f"/api/hubs/{hub['id']}/calibration/confirm")

        task = client.post(
            "/api/tasks",
            json={
                "dates": [capture_date.isoformat()],
                "hub_ids": [hub["id"] for hub in hubs],
                "start_time": "10:30",
                "end_time": "10:30",
            },
        ).json()[0]
        worker = CaptureWorker(
            database=app.state.database,
            amap_client=amap_client,
            storage_root=settings.storage_root,
            timezone=settings.timezone,
            max_qps=3,
            sleep=lambda _: None,
        )
        now = datetime.combine(capture_date, time(10, 30), tzinfo=zone)

        processed_before_confirmation = worker.run_once(now=now, limit=10)
        first_confirmation = client.post(
            f"/api/tasks/{task['id']}/snapshots/{hubs[0]['id']}/confirm"
        ).json()
        second_confirmation = client.post(
            f"/api/tasks/{task['id']}/snapshots/{hubs[1]['id']}/confirm"
        ).json()
        processed_after_confirmation = worker.run_once(now=now, limit=10)
        detail = client.get(f"/api/tasks/{task['id']}").json()

    assert task["status"] == "awaiting_confirmation"
    assert processed_before_confirmation == 0
    assert first_confirmation["task_status"] == "awaiting_confirmation"
    assert first_confirmation["confirmed_count"] == 1
    assert second_confirmation["task_status"] == "scheduled"
    assert second_confirmation["confirmed_count"] == 2
    assert processed_after_confirmation == 2
    assert detail["status"] == "completed"
    assert all(snapshot["confirmed_at"] for snapshot in detail["snapshots"])

from datetime import datetime, time
from io import BytesIO
from zoneinfo import ZoneInfo

import httpx
import pytest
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


def test_worker_captures_due_item_and_exposes_it_through_task_api(tmp_path):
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
        hub = client.get("/api/hubs").json()[0]
        client.put(
            f"/api/hubs/{hub['id']}/area",
            json={"west": 113.257, "south": 22.979, "east": 113.281, "north": 22.997},
        )
        client.post(f"/api/hubs/{hub['id']}/calibration")
        client.post(f"/api/hubs/{hub['id']}/calibration/confirm")
        task = client.post(
            "/api/tasks",
            json={"dates": [capture_date.isoformat()], "hub_ids": [hub["id"]]},
        ).json()[0]
        client.post(f"/api/tasks/{task['id']}/snapshots/{hub['id']}/confirm")

        worker = CaptureWorker(
            database=app.state.database,
            amap_client=amap_client,
            storage_root=settings.storage_root,
            timezone=settings.timezone,
            max_qps=3,
            sleep=lambda _: None,
        )
        processed = worker.run_once(
            now=datetime.combine(capture_date, time(0, 0, 30), tzinfo=zone),
            limit=10,
        )
        successful_items = client.get(
            f"/api/tasks/{task['id']}/items", params={"status": "success"}
        ).json()
        image_response = client.get(
            f"/api/tasks/{task['id']}/items/{successful_items[0]['id']}/image"
        )

    assert processed == 1
    assert len(successful_items) == 1
    assert successful_items[0]["attempt_count"] == 1
    assert successful_items[0]["validation_status"] == "verified"
    assert len(successful_items[0]["sha256"]) == 64
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/png"


def test_worker_retries_three_times_within_window_then_marks_item_missing(tmp_path):
    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        if request_count <= 2:
            return httpx.Response(
                200,
                content=map_png(request.url.params["traffic"] == "1"),
                headers={"content-type": "image/png"},
            )
        return httpx.Response(
            200,
            json={"status": "0", "info": "DAILY_QUERY_OVER_LIMIT", "infocode": "10044"},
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
        hub = client.get("/api/hubs").json()[0]
        client.put(
            f"/api/hubs/{hub['id']}/area",
            json={"west": 113.257, "south": 22.979, "east": 113.281, "north": 22.997},
        )
        client.post(f"/api/hubs/{hub['id']}/calibration")
        client.post(f"/api/hubs/{hub['id']}/calibration/confirm")
        task = client.post(
            "/api/tasks",
            json={"dates": [capture_date.isoformat()], "hub_ids": [hub["id"]]},
        ).json()[0]
        client.post(f"/api/tasks/{task['id']}/snapshots/{hub['id']}/confirm")
        worker = CaptureWorker(
            database=app.state.database,
            amap_client=amap_client,
            storage_root=settings.storage_root,
            timezone=settings.timezone,
            max_qps=3,
            sleep=lambda _: None,
        )
        midnight = datetime.combine(capture_date, time.min, tzinfo=zone)

        assert worker.run_once(now=midnight, limit=1) == 1
        assert worker.run_once(now=midnight.replace(second=30), limit=1) == 1
        assert worker.run_once(now=midnight.replace(minute=2), limit=1) == 1
        assert worker.run_once(now=midnight.replace(minute=2, second=30), limit=1) == 0
        missing_items = client.get(
            f"/api/tasks/{task['id']}/items", params={"status": "missing"}
        ).json()

    assert len(missing_items) == 1
    assert missing_items[0]["attempt_count"] == 3
    assert "DAILY_QUERY_OVER_LIMIT" in missing_items[0]["error_summary"]


def test_new_worker_recovers_an_expired_lease_after_process_crash(tmp_path):
    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        if request_count == 3:
            raise RuntimeError("simulated worker crash")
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
        hub = client.get("/api/hubs").json()[0]
        client.put(
            f"/api/hubs/{hub['id']}/area",
            json={"west": 113.257, "south": 22.979, "east": 113.281, "north": 22.997},
        )
        client.post(f"/api/hubs/{hub['id']}/calibration")
        client.post(f"/api/hubs/{hub['id']}/calibration/confirm")
        task = client.post(
            "/api/tasks",
            json={"dates": [capture_date.isoformat()], "hub_ids": [hub["id"]]},
        ).json()[0]
        client.post(f"/api/tasks/{task['id']}/snapshots/{hub['id']}/confirm")
        midnight = datetime.combine(capture_date, time.min, tzinfo=zone)
        crashed_worker = CaptureWorker(
            database=app.state.database,
            amap_client=amap_client,
            storage_root=settings.storage_root,
            timezone=settings.timezone,
            max_qps=3,
            sleep=lambda _: None,
        )
        with pytest.raises(RuntimeError, match="simulated worker crash"):
            crashed_worker.run_once(now=midnight, limit=1)

        recovered_worker = CaptureWorker(
            database=app.state.database,
            amap_client=amap_client,
            storage_root=settings.storage_root,
            timezone=settings.timezone,
            max_qps=3,
            sleep=lambda _: None,
        )
        processed = recovered_worker.run_once(
            now=midnight.replace(minute=2, second=1), limit=1
        )
        items = client.get(
            f"/api/tasks/{task['id']}/items", params={"status": "success"}
        ).json()

    assert processed == 1
    assert len(items) == 1
    assert items[0]["attempt_count"] == 2

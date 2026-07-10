import csv
import io
import json
import zipfile
from datetime import datetime, time
from hashlib import sha256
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


def test_running_daily_task_exports_current_images_and_full_manifest(tmp_path):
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
        worker.run_once(
            now=datetime.combine(capture_date, time(0, 0), tzinfo=zone),
            limit=1000,
        )

        export_response = client.post(f"/api/tasks/{task['id']}/exports")
        artifact = client.get(export_response.json()["status_url"]).json()
        archive_response = client.get(artifact["download_url"])
        second_export = client.post(f"/api/tasks/{task['id']}/exports").json()
        second_artifact = client.get(second_export["status_url"]).json()
        first_archive_again = client.get(artifact["download_url"])

    assert export_response.status_code == 202
    assert artifact["status"] == "ready"
    assert len(artifact["sha256"]) == 64
    assert second_artifact["download_url"] != artifact["download_url"]
    assert sha256(first_archive_again.content).hexdigest() == artifact["sha256"]
    with zipfile.ZipFile(io.BytesIO(archive_response.content)) as archive:
        names = archive.namelist()
        root = f"{capture_date.isoformat()}_枢纽路况"
        manifest_rows = list(
            csv.DictReader(
                io.TextIOWrapper(
                    archive.open(f"{root}/manifest.csv"), encoding="utf-8-sig"
                )
            )
        )
        task_payload = json.load(archive.open(f"{root}/task.json"))

    assert len(manifest_rows) == 96
    assert task_payload["expected_count"] == 96
    assert task_payload["status"] == "running"
    assert task_payload["item_counts"] == {"success": 1, "pending": 95}
    assert any(name.endswith(".png") for name in names)
    assert all("web-secret-key" not in name for name in names)

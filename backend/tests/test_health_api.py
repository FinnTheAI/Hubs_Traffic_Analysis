import json
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_health_reports_recent_worker_heartbeat_without_authentication(tmp_path):
    storage = tmp_path / "storage"
    storage.mkdir()
    (storage / "worker-heartbeat.json").write_text(
        json.dumps(
            {
                "updated_at": datetime.now(ZoneInfo("Asia/Hong_Kong")).isoformat(),
                "processed_in_last_cycle": 2,
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        auth_required=True,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=storage,
    )

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["worker"]["status"] == "online"
    assert response.json()["worker"]["processed_in_last_cycle"] == 2
    assert response.json()["disk_free_bytes"] > 0


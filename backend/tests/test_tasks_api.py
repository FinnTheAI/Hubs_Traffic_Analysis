from io import BytesIO

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.amap import AmapStaticMapClient
from app.main import create_app
from app.models import AreaProfile
from app.settings import Settings


def map_png(with_traffic: bool) -> bytes:
    image = Image.new("RGB", (1024, 1024), color=(245, 245, 245))
    if with_traffic:
        ImageDraw.Draw(image).line((50, 512, 974, 512), fill=(15, 170, 70), width=10)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_multiple_dates_create_independent_daily_tasks_with_frozen_areas(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=map_png(request.url.params["traffic"] == "1"),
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
        hubs = client.get("/api/hubs").json()[:2]
        for index, hub in enumerate(hubs):
            west = 113.257 + index
            client.put(
                f"/api/hubs/{hub['id']}/area",
                json={
                    "west": west,
                    "south": 22.979,
                    "east": west + 0.024,
                    "north": 22.997,
                },
            )
            client.post(f"/api/hubs/{hub['id']}/calibration")
            client.post(f"/api/hubs/{hub['id']}/calibration/confirm")

        task_response = client.post(
            "/api/tasks",
            json={
                "dates": ["2099-01-02", "2099-01-04"],
                "hub_ids": [hub["id"] for hub in hubs],
            },
        )
        tasks = task_response.json()
        first_task_before_edit = client.get(f"/api/tasks/{tasks[0]['id']}").json()
        client.put(
            f"/api/hubs/{hubs[0]['id']}/area",
            json={"west": 120.0, "south": 30.0, "east": 120.02, "north": 30.02},
        )
        first_task_after_edit = client.get(f"/api/tasks/{tasks[0]['id']}").json()

    assert task_response.status_code == 201
    assert [task["capture_date"] for task in tasks] == ["2099-01-02", "2099-01-04"]
    assert [task["expected_count"] for task in tasks] == [192, 192]
    assert first_task_before_edit["snapshots"][0]["west"] == 113.257
    assert first_task_after_edit["snapshots"][0]["west"] == 113.257
    assert first_task_after_edit["item_counts"] == {"pending": 192}


def test_scheduled_task_can_be_cancelled(tmp_path):
    settings = Settings(
        auth_required=False,
        amap_web_service_key="web-secret-key",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    with TestClient(create_app(settings)) as client:
        hub = client.get("/api/hubs").json()[0]
        client.put(
            f"/api/hubs/{hub['id']}/area",
            json={"west": 113.25, "south": 22.98, "east": 113.27, "north": 23.0},
        )
        # Calibration confirmation is the public prerequisite for scheduling.
        with client.app.state.database.session_factory() as session:
            area = session.query(AreaProfile).filter_by(hub_id=hub["id"]).one()
            area.calibration_status = "calibrated"
            session.commit()
        task = client.post(
            "/api/tasks", json={"dates": ["2099-02-01"], "hub_ids": [hub["id"]]}
        ).json()[0]

        response = client.post(f"/api/tasks/{task['id']}/cancel")
        detail = client.get(f"/api/tasks/{task['id']}").json()
        audit_actions = [entry["action"] for entry in client.get("/api/audit").json()]

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert detail["item_counts"] == {"cancelled": 96}
    assert "task.created" in audit_actions
    assert "task.cancelled" in audit_actions


def test_only_cancelled_task_can_be_deleted(tmp_path):
    settings = Settings(
        auth_required=False,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    with TestClient(create_app(settings)) as client:
        hub = client.get("/api/hubs").json()[0]
        client.put(
            f"/api/hubs/{hub['id']}/area",
            json={"west": 113.25, "south": 22.98, "east": 113.27, "north": 23.0},
        )
        with client.app.state.database.session_factory() as session:
            session.query(AreaProfile).filter_by(hub_id=hub["id"]).one().calibration_status = (
                "calibrated"
            )
            session.commit()
        task = client.post(
            "/api/tasks", json={"dates": ["2099-02-01"], "hub_ids": [hub["id"]]}
        ).json()[0]

        active_delete = client.delete(f"/api/tasks/{task['id']}")
        client.post(f"/api/tasks/{task['id']}/cancel")
        cancelled_delete = client.delete(f"/api/tasks/{task['id']}")
        missing_detail = client.get(f"/api/tasks/{task['id']}")
        audit_actions = [entry["action"] for entry in client.get("/api/audit").json()]

    assert active_delete.status_code == 409
    assert cancelled_delete.status_code == 200
    assert cancelled_delete.json() == {"deleted_task_id": task["id"]}
    assert missing_detail.status_code == 404
    assert "task.deleted" in audit_actions


def test_duplicate_active_task_for_same_date_is_rejected(tmp_path):
    settings = Settings(
        auth_required=False,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    with TestClient(create_app(settings)) as client:
        hub = client.get("/api/hubs").json()[0]
        client.put(
            f"/api/hubs/{hub['id']}/area",
            json={"west": 113.25, "south": 22.98, "east": 113.27, "north": 23.0},
        )
        with client.app.state.database.session_factory() as session:
            session.query(AreaProfile).filter_by(hub_id=hub["id"]).one().calibration_status = (
                "calibrated"
            )
            session.commit()
        payload = {
            "dates": ["2099-02-02"],
            "hub_ids": [hub["id"]],
            "start_time": "10:30",
            "end_time": "22:30",
        }
        first = client.post("/api/tasks", json=payload)
        duplicate = client.post("/api/tasks", json=payload)
        task = first.json()[0]
        items = client.get(f"/api/tasks/{task['id']}/items?limit=100").json()

    assert first.status_code == 201
    assert task["start_time"] == "10:30"
    assert task["end_time"] == "22:30"
    assert task["expected_count"] == 49
    assert len(items) == 49
    assert items[0]["scheduled_at"].endswith("10:30:00")
    assert items[-1]["scheduled_at"].endswith("22:30:00")
    assert duplicate.status_code == 409

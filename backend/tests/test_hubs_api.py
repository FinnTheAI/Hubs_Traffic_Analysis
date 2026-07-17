from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_admin_can_list_seeded_hubs_and_save_a_default_rectangle(tmp_path):
    settings = Settings(
        auth_required=False,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )

    with TestClient(create_app(settings)) as client:
        hubs_response = client.get("/api/hubs")
        first_hub_id = hubs_response.json()[0]["id"]
        area_response = client.put(
            f"/api/hubs/{first_hub_id}/area",
            json={
                "west": 113.257,
                "south": 22.979,
                "east": 113.281,
                "north": 22.997,
                "aspect_ratio": "16:9",
            },
        )
        refreshed_hub = client.get(f"/api/hubs/{first_hub_id}")

    assert hubs_response.status_code == 200
    assert [hub["name"] for hub in hubs_response.json()] == [
        "广州南站",
        "上海虹桥站",
        "南京南站",
        "郑州东站",
        "北京南站",
        "武汉站",
        "北京首都T3航站楼",
        "武汉天河T3航站楼",
        "北京西站",
        "广州东站",
    ]
    assert all(hub["area"] is not None for hub in hubs_response.json())
    assert hubs_response.json()[-1]["area"]["west"] == 113.32077439827293
    assert hubs_response.json()[-1]["area"]["calibration_status"] == "pending"
    assert area_response.status_code == 200
    saved_area = area_response.json()
    assert saved_area["calibration_status"] == "pending"
    assert saved_area["aspect_ratio"] == "16:9"
    assert saved_area["image_width"] == 1024
    assert saved_area["image_height"] == 576
    assert saved_area["zoom"] == 15
    assert saved_area["actual_west"] <= 113.257
    assert saved_area["actual_south"] <= 22.979
    assert saved_area["actual_east"] >= 113.281
    assert saved_area["actual_north"] >= 22.997
    assert refreshed_hub.json()["area"]["version"] == 2


def test_small_area_is_capped_at_traffic_safe_zoom(tmp_path):
    settings = Settings(
        auth_required=False,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )

    with TestClient(create_app(settings)) as client:
        hub_id = client.get("/api/hubs").json()[-1]["id"]
        response = client.put(
            f"/api/hubs/{hub_id}/area",
            json={
                "west": 113.3208157564,
                "south": 23.147104,
                "east": 113.32924124356,
                "north": 23.154851,
                "aspect_ratio": "1:1",
            },
        )

    assert response.status_code == 200
    assert response.json()["zoom"] == 16

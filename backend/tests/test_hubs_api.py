from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import Database
from app.hubs import seed_hubs
from app.main import create_app
from app.models import Hub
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
        "盘锦站",
    ]
    assert all(hub["area"] is not None for hub in hubs_response.json())
    assert hubs_response.json()[-1]["area"]["west"] == 122.05109031810555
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


def test_seed_hubs_adds_a_missing_new_hub_without_overwriting_existing_areas(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'legacy.db'}"
    database = Database(database_url)
    database.create_schema()
    seed_hubs(database)

    with database.session_factory() as session:
        guangzhou_south = session.scalar(
            select(Hub).where(Hub.name == "广州南站")
        )
        assert guangzhou_south is not None
        assert guangzhou_south.area is not None
        guangzhou_south.area.west = 113.25
        guangzhou_south.area.version = 7

        panjin = session.scalar(select(Hub).where(Hub.name == "盘锦站"))
        if panjin is not None:
            session.delete(panjin)
        session.commit()

    seed_hubs(database)

    with database.session_factory() as session:
        hubs = session.scalars(select(Hub).order_by(Hub.sort_order)).all()
        guangzhou_south = next(hub for hub in hubs if hub.name == "广州南站")
        panjin = next(hub for hub in hubs if hub.name == "盘锦站")

        assert len(hubs) == 11
        assert guangzhou_south.area is not None
        assert guangzhou_south.area.west == 113.25
        assert guangzhou_south.area.version == 7
        assert panjin.center_lng == 122.063029
        assert panjin.center_lat == 41.197737
        assert panjin.area is not None
        assert panjin.area.calibration_status == "pending"
        assert panjin.area.west == 122.05109031810555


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
                "west": 122.0588,
                "south": 41.1942,
                "east": 122.0672,
                "north": 41.2012,
                "aspect_ratio": "1:1",
            },
        )

    assert response.status_code == 200
    assert response.json()["zoom"] == 16

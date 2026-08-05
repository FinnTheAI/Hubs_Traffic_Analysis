import sqlite3

from fastapi.testclient import TestClient

from app.database import Database
from app.main import create_app
from app.settings import Settings


def test_startup_upgrades_legacy_area_table_without_losing_saved_range(tmp_path):
    database_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE hubs (
          id INTEGER PRIMARY KEY,
          name VARCHAR(80) NOT NULL UNIQUE,
          city VARCHAR(40) NOT NULL,
          kind VARCHAR(20) NOT NULL,
          center_lng FLOAT NOT NULL,
          center_lat FLOAT NOT NULL,
          sort_order INTEGER NOT NULL,
          active BOOLEAN NOT NULL
        );
        CREATE TABLE area_profiles (
          id INTEGER PRIMARY KEY,
          hub_id INTEGER NOT NULL UNIQUE,
          west FLOAT NOT NULL,
          south FLOAT NOT NULL,
          east FLOAT NOT NULL,
          north FLOAT NOT NULL,
          center_lng FLOAT NOT NULL,
          center_lat FLOAT NOT NULL,
          zoom INTEGER NOT NULL,
          actual_west FLOAT NOT NULL,
          actual_south FLOAT NOT NULL,
          actual_east FLOAT NOT NULL,
          actual_north FLOAT NOT NULL,
          calibration_status VARCHAR(20) NOT NULL,
          calibrated_at DATETIME,
          version INTEGER NOT NULL
        );
        INSERT INTO hubs VALUES (1, '武汉站', '武汉', '铁路站', 114.4244, 30.6062, 1, 1);
        INSERT INTO area_profiles VALUES (
          1, 1, 114.413, 30.597, 114.436, 30.615,
          114.4245, 30.606, 15, 114.40, 30.58, 114.45, 30.63,
          'pending', NULL, 1
        );
        """
    )
    connection.commit()
    connection.close()
    settings = Settings(
        auth_required=False,
        database_url=f"sqlite:///{database_path}",
        storage_root=tmp_path / "storage",
    )

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/hubs/1")

    assert response.status_code == 200
    assert response.json()["area"]["west"] == 114.413
    assert response.json()["area"]["changed_pixel_ratio"] is None


def test_startup_adds_provider_and_rebuilds_active_task_index(tmp_path):
    database_path = tmp_path / "legacy-tasks.db"
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE capture_tasks (
          id INTEGER PRIMARY KEY,
          capture_date DATE NOT NULL,
          timezone VARCHAR(60) NOT NULL,
          interval_minutes INTEGER NOT NULL,
          start_time VARCHAR(5) NOT NULL,
          end_time VARCHAR(5) NOT NULL,
          status VARCHAR(30) NOT NULL,
          created_at DATETIME NOT NULL,
          started_at DATETIME,
          finished_at DATETIME,
          expected_count INTEGER NOT NULL
        );
        CREATE UNIQUE INDEX uq_capture_tasks_active_date ON capture_tasks(capture_date)
          WHERE status IN ('awaiting_confirmation', 'scheduled', 'running');
        INSERT INTO capture_tasks VALUES (
          1, '2099-01-01', 'Asia/Hong_Kong', 15, '00:00', '23:45',
          'cancelled', CURRENT_TIMESTAMP, NULL, NULL, 960
        );
        """
    )
    connection.commit()
    connection.close()

    Database(f"sqlite:///{database_path}").create_schema()

    connection = sqlite3.connect(database_path)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(capture_tasks)")}
    provider = connection.execute(
        "SELECT provider FROM capture_tasks WHERE id = 1"
    ).fetchone()[0]
    index_sql = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'index' "
        "AND name = 'uq_capture_tasks_active_date'"
    ).fetchone()[0]
    connection.close()

    assert "provider" in columns
    assert provider == "amap"
    assert "capture_date, provider" in index_sql

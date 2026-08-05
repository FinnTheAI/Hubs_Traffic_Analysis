import sqlite3
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


class Database:
    def __init__(self, url: str) -> None:
        self.sqlite_path: Path | None = None
        if url.startswith("sqlite:///"):
            database_path = Path(url.removeprefix("sqlite:///"))
            database_path.parent.mkdir(parents=True, exist_ok=True)
            self.sqlite_path = database_path
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=connect_args)
        if url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def configure_sqlite(connection, _record) -> None:
                cursor = connection.cursor()
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=5000")
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
        self.session_factory = sessionmaker(self.engine, expire_on_commit=False)

    def create_schema(self) -> None:
        Base.metadata.create_all(self.engine)
        if self.sqlite_path is not None:
            self._migrate_sqlite()

    def _backup_sqlite(self, version: int) -> None:
        if self.sqlite_path is None or not self.sqlite_path.is_file():
            return
        backup_path = self.sqlite_path.with_suffix(f"{self.sqlite_path.suffix}.bak-v{version}")
        if backup_path.exists():
            return
        with (
            sqlite3.connect(self.sqlite_path) as source,
            sqlite3.connect(backup_path) as destination,
        ):
            source.backup(destination)

    def _migrate_sqlite(self) -> None:
        required_columns = {
            "calibration_base_key": "VARCHAR(300)",
            "calibration_traffic_key": "VARCHAR(300)",
            "changed_pixel_ratio": "FLOAT",
        }
        with self.engine.connect() as connection:
            existing_columns = {
                column["name"] for column in inspect(connection).get_columns("area_profiles")
            }
        missing_columns = {
            name: sql_type
            for name, sql_type in required_columns.items()
            if name not in existing_columns
        }
        if missing_columns:
            self._backup_sqlite(1)

        if missing_columns:
            with self.engine.begin() as connection:
                for name, sql_type in missing_columns.items():
                    connection.execute(
                        text(f"ALTER TABLE area_profiles ADD COLUMN {name} {sql_type}")
                    )
        self._record_schema_version(1)
        self._migrate_capture_task_window()

    def _migrate_capture_task_window(self) -> None:
        with self.engine.connect() as connection:
            inspector = inspect(connection)
            if "capture_tasks" not in inspector.get_table_names():
                self._record_schema_version(2)
                return
            existing = {column["name"] for column in inspector.get_columns("capture_tasks")}
        required = {
            "start_time": "VARCHAR(5) NOT NULL DEFAULT '00:00'",
            "end_time": "VARCHAR(5) NOT NULL DEFAULT '23:45'",
        }
        missing = {name: kind for name, kind in required.items() if name not in existing}
        if missing:
            self._backup_sqlite(2)
        if missing:
            with self.engine.begin() as connection:
                for name, sql_type in missing.items():
                    connection.execute(
                        text(f"ALTER TABLE capture_tasks ADD COLUMN {name} {sql_type}")
                    )
        self._record_schema_version(2)
        self._migrate_aspect_ratio_and_confirmation()

    def _migrate_aspect_ratio_and_confirmation(self) -> None:
        required_by_table = {
            "area_profiles": {
                "aspect_ratio": "VARCHAR(5) NOT NULL DEFAULT '1:1'",
                "image_width": "INTEGER NOT NULL DEFAULT 1024",
                "image_height": "INTEGER NOT NULL DEFAULT 1024",
            },
            "task_hub_snapshots": {
                "aspect_ratio": "VARCHAR(5) NOT NULL DEFAULT '1:1'",
                "image_width": "INTEGER NOT NULL DEFAULT 1024",
                "image_height": "INTEGER NOT NULL DEFAULT 1024",
                "confirmed_at": "DATETIME",
            },
        }
        missing_by_table: dict[str, dict[str, str]] = {}
        with self.engine.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            for table, required in required_by_table.items():
                if table not in tables:
                    continue
                existing = {column["name"] for column in inspector.get_columns(table)}
                missing_by_table[table] = {
                    name: sql_type
                    for name, sql_type in required.items()
                    if name not in existing
                }
        if any(missing_by_table.values()):
            self._backup_sqlite(3)
        with self.engine.begin() as connection:
            for table, missing in missing_by_table.items():
                for name, sql_type in missing.items():
                    connection.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
                    )
        self._record_schema_version(3)
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE capture_tasks SET status = 'awaiting_confirmation' "
                    "WHERE status IN ('scheduled', 'running') AND EXISTS ("
                    "SELECT 1 FROM task_hub_snapshots "
                    "WHERE task_hub_snapshots.task_id = capture_tasks.id "
                    "AND task_hub_snapshots.confirmed_at IS NULL)"
                )
            )
            connection.execute(text("DROP INDEX IF EXISTS uq_capture_tasks_active_date"))
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_capture_tasks_active_date "
                    "ON capture_tasks(capture_date) "
                    "WHERE status IN "
                    "('awaiting_confirmation', 'scheduled', 'running')"
                )
            )
        self._record_schema_version(4)
        self._migrate_capture_provider()

    def _migrate_capture_provider(self) -> None:
        with self.engine.connect() as connection:
            inspector = inspect(connection)
            if "capture_tasks" not in inspector.get_table_names():
                self._record_schema_version(5)
                return
            existing = {column["name"] for column in inspector.get_columns("capture_tasks")}
        if "provider" not in existing:
            self._backup_sqlite(5)
            with self.engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE capture_tasks ADD COLUMN provider "
                        "VARCHAR(20) NOT NULL DEFAULT 'amap'"
                    )
                )
        with self.engine.begin() as connection:
            connection.execute(text("DROP INDEX IF EXISTS uq_capture_tasks_active_date"))
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_capture_tasks_active_date "
                    "ON capture_tasks(capture_date, provider) WHERE status IN "
                    "('awaiting_confirmation', 'scheduled', 'running')"
                )
            )
        self._record_schema_version(5)
        self._migrate_provider_calibration_view()

    def _migrate_provider_calibration_view(self) -> None:
        required = {
            "center_lng": "FLOAT",
            "center_lat": "FLOAT",
            "zoom": "INTEGER",
            "actual_west": "FLOAT",
            "actual_south": "FLOAT",
            "actual_east": "FLOAT",
            "actual_north": "FLOAT",
        }
        with self.engine.connect() as connection:
            inspector = inspect(connection)
            if "provider_calibrations" not in inspector.get_table_names():
                self._record_schema_version(6)
                return
            existing = {
                column["name"]
                for column in inspector.get_columns("provider_calibrations")
            }
        missing = {name: sql_type for name, sql_type in required.items() if name not in existing}
        if missing:
            self._backup_sqlite(6)
            with self.engine.begin() as connection:
                for name, sql_type in missing.items():
                    connection.execute(
                        text(
                            f"ALTER TABLE provider_calibrations "
                            f"ADD COLUMN {name} {sql_type}"
                        )
                    )
        self._record_schema_version(6)

    def _record_schema_version(self, version: int) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS schema_migrations "
                    "(version INTEGER PRIMARY KEY, applied_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
                )
            )
            connection.execute(
                text("INSERT OR IGNORE INTO schema_migrations(version) VALUES (:version)"),
                {"version": version},
            )

    def session(self) -> Iterator[Session]:
        with self.session_factory() as session:
            yield session

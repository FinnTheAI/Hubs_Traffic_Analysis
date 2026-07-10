from collections.abc import Iterator
from pathlib import Path
from shutil import copy2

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
        if not missing_columns:
            self._record_schema_version(1)
            return

        if self.sqlite_path and self.sqlite_path.is_file():
            backup_path = self.sqlite_path.with_suffix(f"{self.sqlite_path.suffix}.bak-v1")
            if not backup_path.exists():
                copy2(self.sqlite_path, backup_path)

        with self.engine.begin() as connection:
            for name, sql_type in missing_columns.items():
                connection.execute(
                    text(f"ALTER TABLE area_profiles ADD COLUMN {name} {sql_type}")
                )
        self._record_schema_version(1)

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

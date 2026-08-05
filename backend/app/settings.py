from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    amap_web_service_key: str = Field(default="", validation_alias="AMAP_WEB_SERVICE_KEY")
    amap_js_key: str = Field(default="", validation_alias="AMAP_JS_KEY")
    amap_js_security_code: str = Field(default="", validation_alias="AMAP_JS_SECURITY_CODE")
    amap_js_service_host: str = Field(default="", validation_alias="AMAP_JS_SERVICE_HOST")

    baidu_browser_ak: str = Field(default="", validation_alias="BAIDU_BROWSER_AK")
    baidu_capture_origin: str = Field(
        default="http://127.0.0.1:8010", validation_alias="BAIDU_CAPTURE_ORIGIN"
    )
    baidu_browser_channel: str = Field(
        default="msedge", validation_alias="BAIDU_BROWSER_CHANNEL"
    )
    baidu_capture_timeout_seconds: int = Field(
        default=30, ge=10, le=120, validation_alias="BAIDU_CAPTURE_TIMEOUT_SECONDS"
    )

    admin_username: str = Field(default="admin", validation_alias="APP_ADMIN_USERNAME")
    admin_password: str = Field(
        default="change-this-before-production", validation_alias="APP_ADMIN_PASSWORD"
    )
    session_secret: str = Field(
        default="change-this-to-a-long-random-value", validation_alias="APP_SESSION_SECRET"
    )
    auth_required: bool = Field(default=True, validation_alias="APP_AUTH_REQUIRED")
    session_https_only: bool = Field(default=False, validation_alias="APP_SESSION_HTTPS_ONLY")
    database_url: str = Field(
        default="sqlite:///./data/traffic.db", validation_alias="APP_DATABASE_URL"
    )
    storage_root: Path = Field(default=Path("./storage"), validation_alias="APP_STORAGE_ROOT")
    timezone: str = Field(default="Asia/Hong_Kong", validation_alias="APP_TIMEZONE")
    amap_max_qps: int = Field(default=3, ge=1, le=3, validation_alias="APP_AMAP_MAX_QPS")
    baidu_max_qps: int = Field(default=1, ge=1, le=3, validation_alias="APP_BAIDU_MAX_QPS")

    @staticmethod
    def configured(value: str) -> bool:
        return bool(value.strip())

    @model_validator(mode="after")
    def resolve_project_paths(self) -> "Settings":
        project_root = Path(__file__).resolve().parents[2]
        if not self.storage_root.is_absolute():
            self.storage_root = (project_root / self.storage_root).resolve()
        sqlite_prefix = "sqlite:///"
        if self.database_url.startswith(sqlite_prefix):
            raw_path = self.database_url.removeprefix(sqlite_prefix)
            database_path = Path(raw_path)
            if not database_path.is_absolute():
                database_path = (project_root / database_path).resolve()
                self.database_url = f"{sqlite_prefix}{database_path.as_posix()}"
        return self

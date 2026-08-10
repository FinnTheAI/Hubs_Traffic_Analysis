import json
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

# Import models before creating the schema so SQLAlchemy registers all tables.
from app import models  # noqa: F401
from app.amap import AmapStaticMapClient
from app.audit import create_audit_router
from app.auth import create_auth_dependency, create_auth_router
from app.baidu import BaiduMapCaptureClient
from app.baidu_calibration import create_baidu_calibration_router
from app.calibration import create_calibration_router
from app.database import Database
from app.exports import create_exports_router
from app.hubs import create_hubs_router, seed_hubs
from app.settings import Settings
from app.tasks import create_tasks_router


def create_app(
    settings: Settings | None = None,
    *,
    static_map_client: AmapStaticMapClient | None = None,
    baidu_capture_client: BaiduMapCaptureClient | None = None,
    amap_proxy_client: httpx.Client | None = None,
) -> FastAPI:
    app_settings = settings or Settings()
    app = FastAPI(title="枢纽区实时路况图片采集系统", version="0.1.0")
    app.add_middleware(
        SessionMiddleware,
        secret_key=app_settings.session_secret,
        session_cookie="hub_traffic_session",
        same_site="lax",
        https_only=app_settings.session_https_only,
    )
    app.state.settings = app_settings
    require_admin = create_auth_dependency(app_settings)
    protected = [Depends(require_admin)]
    database = Database(app_settings.database_url)
    database.create_schema()
    seed_hubs(database)
    app.state.database = database
    app.include_router(create_auth_router(app_settings))
    app.include_router(create_audit_router(database), dependencies=protected)
    app.include_router(
        create_hubs_router(database, app_settings.timezone), dependencies=protected
    )
    amap_client = static_map_client or AmapStaticMapClient(
        key=app_settings.amap_web_service_key
    )
    app.state.static_map_client = amap_client
    baidu_client = baidu_capture_client or BaiduMapCaptureClient(
        browser_ak=app_settings.baidu_browser_ak,
        capture_origin=app_settings.baidu_capture_origin,
        browser_channel=app_settings.baidu_browser_channel,
        timeout_seconds=app_settings.baidu_capture_timeout_seconds,
    )
    app.state.baidu_capture_client = baidu_client
    proxy_client = amap_proxy_client or httpx.Client(timeout=20.0)
    app.state.amap_proxy_client = proxy_client
    app.include_router(
        create_calibration_router(
            database,
            app_settings.storage_root,
            amap_client,
            app_settings.timezone,
        ),
        dependencies=protected,
    )
    app.include_router(
        create_baidu_calibration_router(
            database,
            app_settings.storage_root,
            baidu_client,
            app_settings.timezone,
        ),
        dependencies=protected,
    )
    app.include_router(
        create_tasks_router(database, app_settings.timezone, app_settings.storage_root),
        dependencies=protected,
    )
    app.include_router(
        create_exports_router(database, app_settings.storage_root, app_settings.timezone),
        dependencies=protected,
    )

    @app.get("/api/health")
    def health() -> dict:
        database_ok = True
        try:
            with database.session_factory() as session:
                session.execute(text("SELECT 1"))
        except Exception:
            database_ok = False
        app_settings.storage_root.mkdir(parents=True, exist_ok=True)
        worker_status = {"status": "offline", "updated_at": None, "processed_in_last_cycle": 0}
        heartbeat_path = app_settings.storage_root / "worker-heartbeat.json"
        if heartbeat_path.is_file():
            try:
                heartbeat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
                updated_at = datetime.fromisoformat(heartbeat["updated_at"])
                if updated_at.tzinfo is None:
                    updated_at = updated_at.replace(tzinfo=ZoneInfo(app_settings.timezone))
                age_seconds = (
                    datetime.now(ZoneInfo(app_settings.timezone)) - updated_at
                ).total_seconds()
                worker_status = {
                    "status": (
                        "error"
                        if heartbeat.get("last_cycle_error_type")
                        else "online" if age_seconds <= 15 else "stale"
                    ),
                    "updated_at": updated_at.isoformat(),
                    "processed_in_last_cycle": int(
                        heartbeat.get("processed_in_last_cycle", 0)
                    ),
                    "last_cycle_error_type": heartbeat.get("last_cycle_error_type"),
                }
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                worker_status["status"] = "invalid"
        disk_free_bytes = shutil.disk_usage(app_settings.storage_root).free
        return {
            "status": (
                "ok"
                if database_ok and worker_status["status"] in {"online", "offline"}
                else "degraded"
            ),
            "database": database_ok,
            "storage": app_settings.storage_root.is_dir(),
            "disk_free_bytes": disk_free_bytes,
            "worker": worker_status,
            "static_maps_configured": Settings.configured(
                app_settings.amap_web_service_key
            ),
            "live_map_configured": Settings.configured(app_settings.amap_js_key)
            and Settings.configured(app_settings.amap_js_security_code),
            "baidu_map_configured": Settings.configured(app_settings.baidu_browser_ak),
        }

    @app.get("/api/config/status", dependencies=protected)
    def config_status() -> dict[str, bool]:
        web_service_ready = Settings.configured(app_settings.amap_web_service_key)
        js_key_ready = Settings.configured(app_settings.amap_js_key)
        js_code_ready = Settings.configured(app_settings.amap_js_security_code)
        return {
            "web_service_key_configured": web_service_ready,
            "js_key_configured": js_key_ready,
            "js_security_code_configured": js_code_ready,
            "js_service_host_configured": Settings.configured(
                app_settings.amap_js_service_host
            ),
            "ready_for_static_maps": web_service_ready,
            "ready_for_live_map": js_key_ready and js_code_ready,
            "baidu_browser_ak_configured": Settings.configured(
                app_settings.baidu_browser_ak
            ),
            "ready_for_baidu_live_map": Settings.configured(
                app_settings.baidu_browser_ak
            ),
            "ready_for_baidu_capture": Settings.configured(
                app_settings.baidu_browser_ak
            ),
        }

    @app.get("/api/config/baidu-map", dependencies=protected)
    def baidu_map_config() -> dict[str, str]:
        if not Settings.configured(app_settings.baidu_browser_ak):
            raise HTTPException(status_code=409, detail="百度浏览器端AK尚未配置")
        return {"key": app_settings.baidu_browser_ak, "version": "4.0"}

    @app.get("/api/config/map", dependencies=protected)
    def map_config() -> dict[str, str]:
        if not (
            Settings.configured(app_settings.amap_js_key)
            and Settings.configured(app_settings.amap_js_security_code)
        ):
            raise HTTPException(status_code=409, detail="Web端JS API Key或安全密钥尚未配置")
        return {
            "key": app_settings.amap_js_key,
            "version": "2.0",
            "service_host": app_settings.amap_js_service_host or "/_AMapService",
        }

    @app.get("/_AMapService/{path:path}", dependencies=protected)
    def amap_service_proxy(path: str, request: Request) -> Response:
        if not Settings.configured(app_settings.amap_js_security_code):
            raise HTTPException(status_code=503, detail="JS API安全密钥尚未配置")
        base_url = (
            "https://webapi.amap.com/"
            if path.startswith("v4/map/styles")
            else "https://restapi.amap.com/"
        )
        parameters = [
            (key, value)
            for key, value in request.query_params.multi_items()
            if key.lower() != "jscode"
        ]
        parameters.append(("jscode", app_settings.amap_js_security_code))
        try:
            upstream = proxy_client.get(f"{base_url}{path}", params=parameters)
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="高德安全代理请求失败") from exc
        headers = {}
        for header in ("content-type", "cache-control", "etag", "last-modified"):
            if value := upstream.headers.get(header):
                headers[header] = value
        return Response(content=upstream.content, status_code=upstream.status_code, headers=headers)

    frontend_dist = app_settings.storage_root.parent.parent / "frontend" / "dist"
    if frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

    return app


app = create_app()

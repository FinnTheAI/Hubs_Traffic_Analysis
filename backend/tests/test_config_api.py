from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_config_status_reports_readiness_without_exposing_secrets(tmp_path):
    settings = Settings(
        auth_required=False,
        amap_web_service_key="web-secret-key",
        amap_js_key="js-secret-key",
        amap_js_security_code="js-secret-code",
        baidu_browser_ak="baidu-browser-secret",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/config/status")

    assert response.status_code == 200
    assert response.json() == {
        "web_service_key_configured": True,
        "js_key_configured": True,
        "js_security_code_configured": True,
        "js_service_host_configured": False,
        "ready_for_static_maps": True,
        "ready_for_live_map": True,
        "baidu_browser_ak_configured": True,
        "ready_for_baidu_live_map": True,
        "ready_for_baidu_capture": True,
    }
    serialized = response.text
    assert "web-secret-key" not in serialized
    assert "js-secret-key" not in serialized
    assert "js-secret-code" not in serialized
    assert "baidu-browser-secret" not in serialized

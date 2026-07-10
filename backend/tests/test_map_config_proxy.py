import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_map_config_exposes_js_key_but_keeps_security_code_behind_proxy(tmp_path):
    observed_request: httpx.Request | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal observed_request
        observed_request = request
        return httpx.Response(200, json={"status": "1", "info": "OK"})

    settings = Settings(
        auth_required=False,
        amap_js_key="js-public-key",
        amap_js_security_code="js-secret-code",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )
    proxy_client = httpx.Client(transport=httpx.MockTransport(handler))

    with TestClient(create_app(settings, amap_proxy_client=proxy_client)) as client:
        config_response = client.get("/api/config/map")
        proxy_response = client.get("/_AMapService/v3/config/district", params={"keywords": "中国"})

    assert config_response.json() == {
        "key": "js-public-key",
        "version": "2.0",
        "service_host": "/_AMapService",
    }
    assert "js-secret-code" not in config_response.text
    assert proxy_response.status_code == 200
    assert observed_request is not None
    assert observed_request.url.params["jscode"] == "js-secret-code"
    assert observed_request.url.params["keywords"] == "中国"

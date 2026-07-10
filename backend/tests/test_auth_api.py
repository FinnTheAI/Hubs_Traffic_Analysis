from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_admin_session_protects_internal_api(tmp_path):
    settings = Settings(
        admin_username="researcher",
        admin_password="a-strong-local-password",
        session_secret="a-long-random-session-secret-for-tests",
        auth_required=True,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
    )

    with TestClient(create_app(settings)) as client:
        unauthenticated = client.get("/api/hubs")
        wrong_password = client.post(
            "/api/auth/login",
            json={"username": "researcher", "password": "wrong"},
        )
        login = client.post(
            "/api/auth/login",
            json={"username": "researcher", "password": "a-strong-local-password"},
        )
        authenticated = client.get("/api/hubs")
        logout = client.post("/api/auth/logout")
        after_logout = client.get("/api/hubs")

    assert unauthenticated.status_code == 401
    assert wrong_password.status_code == 401
    assert login.status_code == 204
    assert authenticated.status_code == 200
    assert logout.status_code == 204
    assert after_logout.status_code == 401


import hashlib
import hmac

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.settings import Settings


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=500)


def _password_digest(password: str, secret: str) -> bytes:
    salt = hashlib.sha256(secret.encode("utf-8")).digest()[:16]
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)


def create_auth_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/auth", tags=["authentication"])
    expected_digest = _password_digest(settings.admin_password, settings.session_secret)

    @router.get("/status")
    def auth_status(request: Request) -> dict:
        authenticated = not settings.auth_required or bool(request.session.get("admin"))
        return {
            "authenticated": authenticated,
            "username": request.session.get("admin") if authenticated else None,
            "auth_required": settings.auth_required,
        }

    @router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
    def login(login_input: LoginInput, request: Request) -> Response:
        supplied_digest = _password_digest(login_input.password, settings.session_secret)
        valid = hmac.compare_digest(supplied_digest, expected_digest) and hmac.compare_digest(
            login_input.username, settings.admin_username
        )
        if not valid:
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        request.session.clear()
        request.session["admin"] = settings.admin_username
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
    def logout(request: Request) -> Response:
        request.session.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router


def create_auth_dependency(settings: Settings):
    def require_admin(request: Request) -> None:
        if settings.auth_required and not request.session.get("admin"):
            raise HTTPException(status_code=401, detail="请先登录")

    return require_admin

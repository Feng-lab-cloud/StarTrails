"""本机所有者的浏览器会话。"""
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, SecretStr

from ..services.auth import SESSION_SECONDS

router = APIRouter(prefix="/api/auth", tags=["auth"])
COOKIE = "startrail_session"


class Credentials(BaseModel):
    username: str
    password: SecretStr


def session_token(request: Request) -> str:
    return request.cookies.get(COOKIE, "")


@router.get("/status")
def status(request: Request):
    return request.app.state.auth.status(session_token(request))


@router.post("/register")
def register(body: Credentials, request: Request):
    return request.app.state.auth.register(body.username, body.password.get_secret_value())


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    token, result = request.app.state.auth.login(
        body.username, body.password.get_secret_value(), session_token(request)
    )
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, path="/api", httponly=True,
                        samesite="strict", secure=request.url.scheme == "https")
    return result


@router.post("/logout")
def logout(request: Request, response: Response):
    result = request.app.state.auth.logout(session_token(request))
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict",
                           secure=request.url.scheme == "https")
    return result

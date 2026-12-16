from __future__ import annotations

import hmac
from fastapi import HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings

COOKIE_NAME = "mesinvideo_session"
MAX_AGE_SECONDS = 60 * 60 * 24 * 14  # 14 days


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt="mesinvideo-auth")


def verify_password(password: str) -> bool:
    return hmac.compare_digest(password.encode("utf-8"), settings.app_password.encode("utf-8"))


def create_session_token() -> str:
    return _serializer().dumps({"user": "owner"})


def is_authenticated(request: Request) -> bool:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return False
    try:
        data = _serializer().loads(token, max_age=MAX_AGE_SECONDS)
        return data.get("user") == "owner"
    except (BadSignature, SignatureExpired):
        return False


def require_auth(request: Request) -> None:
    if not is_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Silakan login terlebih dahulu.",
        )

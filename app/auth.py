from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

import bcrypt
from fastapi import Response

from .config import (
    SESSION_COOKIE_NAME,
    SESSION_COOKIE_SECURE,
    SESSION_MAX_AGE_SECONDS,
    SESSION_SECRET,
)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_session_value(user_id: int) -> str:
    issued_at = str(int(time.time()))
    payload = f"{user_id}:{issued_at}"
    signature = hmac.new(
        SESSION_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}:{signature}"


def resolve_user_id(session_value: Optional[str]) -> Optional[int]:
    if not session_value:
        return None

    try:
        raw_user_id, raw_issued_at, provided_signature = session_value.split(":", 2)
        payload = f"{raw_user_id}:{raw_issued_at}"
        expected_signature = hmac.new(
            SESSION_SECRET.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
    except ValueError:
        return None

    if not hmac.compare_digest(expected_signature, provided_signature):
        return None

    try:
        issued_at = int(raw_issued_at)
    except ValueError:
        return None

    if time.time() - issued_at > SESSION_MAX_AGE_SECONDS:
        return None

    try:
        return int(raw_user_id)
    except ValueError:
        return None


def set_session_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_value(user_id),
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=SESSION_COOKIE_SECURE,
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE_NAME)

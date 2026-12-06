import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import get_settings

log = logging.getLogger(__name__)

ALGORITHM = "HS256"
_hasher = PasswordHash.recommended()
_fallback_secret = secrets.token_urlsafe(32)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password, password_hash)
    except UnknownHashError:
        return False


def temporary_password() -> str:
    return secrets.token_urlsafe(9)


_warned = False


def _secret() -> str:
    global _warned
    secret = get_settings().jwt_secret
    if secret:
        return secret
    if not _warned:
        log.warning("JWT_SECRET이 없어 임시 키를 씁니다(서버를 다시 켜면 다시 로그인).")
        _warned = True
    return _fallback_secret


def purpose_key(purpose: str) -> str:
    return hmac.new(_secret().encode(), purpose.encode(), hashlib.sha256).hexdigest()


def create_access_token(user_id: int, role: str, now: datetime | None = None) -> tuple[str, int]:
    expires = get_settings().jwt_expires_s
    now = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=expires),
    }
    return jwt.encode(claims, _secret(), algorithm=ALGORITHM), expires


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, _secret(), algorithms=[ALGORITHM])

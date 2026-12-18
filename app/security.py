from __future__ import annotations

import base64
import hashlib
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from passlib.context import CryptContext

from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _fernet() -> Fernet:
    # Derive a stable 32-byte key from the app secret.
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return pwd_context.verify(password, password_hash)
    except Exception:
        return False


def encrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def password_session_marker(password_hash: str) -> str:
    """Fingerprint used in session tokens so password changes invalidate sessions."""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def session_token_matches_password(data: dict[str, Any], password_hash: str) -> bool:
    return data.get("pm") == password_session_marker(password_hash)


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="hlra-session")


def create_session_token(data: dict[str, Any]) -> str:
    return _serializer().dumps(data)


def read_session_token(token: str, max_age: int | None = None) -> dict[str, Any] | None:
    try:
        data = _serializer().loads(token, max_age=max_age or settings.session_max_age)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict):
        return None
    return data

import hashlib
import hmac
import os
import time
from typing import Optional

import jwt

from .config import (
    JWT_SECRET,
    JWT_ALGORITHM,
    JWT_EXPIRATION_SECONDS,
    JWT_REFRESH_EXPIRATION_SECONDS,
)


def hash_password(password: str) -> str:
    salt = os.urandom(32)
    key = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, 200_000
    )
    return salt.hex() + ":" + key.hex()


def verify_password(password: str, stored: str) -> bool:
    salt_hex, key_hex = stored.split(":", 1)
    salt = bytes.fromhex(salt_hex)
    key = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, 200_000
    )
    return hmac.compare_digest(key.hex(), key_hex)


def create_access_token(
    user_id: str,
    session_id: str,
    token_version: int,
    extra_claims: Optional[dict] = None,
) -> str:
    now = int(time.time())
    payload = {
        "sub": user_id,
        "sid": session_id,
        "ver": token_version,
        "iat": now,
        "exp": now + JWT_EXPIRATION_SECONDS,
        "type": "access",
        "jti": os.urandom(16).hex(),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_refresh_token(
    user_id: str, session_id: str, token_version: int
) -> str:
    now = int(time.time())
    payload = {
        "sub": user_id,
        "sid": session_id,
        "ver": token_version,
        "iat": now,
        "exp": now + JWT_REFRESH_EXPIRATION_SECONDS,
        "type": "refresh",
        "jti": os.urandom(16).hex(),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def extract_token_from_header(auth_header: str) -> Optional[str]:
    if not auth_header:
        return None
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]
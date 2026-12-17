from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_session
from .models import User
from .settings import TOKEN_SECRET

bearer = HTTPBearer(auto_error=False)
PBKDF2_ROUNDS = 310_000
TOKEN_TTL_SECONDS = 8 * 60 * 60


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        name, rounds, salt, digest = encoded.split("$")
        if name != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def issue_token(user: User) -> str:
    if len(TOKEN_SECRET.encode()) < 32:
        raise RuntimeError("PINTIG_TOKEN_SECRET must be at least 32 characters.")
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = _b64(json.dumps({"sub": user.id, "role": user.role, "exp": int(time.time()) + TOKEN_TTL_SECONDS}, separators=(",", ":")).encode())
    signing = f"{header}.{payload}".encode()
    signature = _b64(hmac.new(TOKEN_SECRET.encode(), signing, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def _decode(token: str) -> dict:
    try:
        header, payload, signature = token.split(".")
        signing = f"{header}.{payload}".encode()
        expected = _b64(hmac.new(TOKEN_SECRET.encode(), signing, hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if not isinstance(claims.get("sub"), int) or claims.get("exp", 0) <= time.time():
            raise ValueError
        return claims
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token.") from exc


def current_user(
    credential: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_session),
) -> User:
    if not credential or not TOKEN_SECRET:
        raise HTTPException(status_code=401, detail="Sign in with an active PINTIG account.")
    claims = _decode(credential.credentials)
    user = db.get(User, claims["sub"])
    if not user or not user.active or user.role != claims.get("role"):
        raise HTTPException(status_code=401, detail="Account is inactive or access was revoked.")
    return user


def require_staff(user: User = Depends(current_user)) -> User:
    if user.role not in {"admin", "worker"}:
        raise HTTPException(status_code=403, detail="Healthcare-worker authorization required.")
    return user

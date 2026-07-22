"""Auth: argon2 jelszó-hash + JWT access token.

Két belépési mód:
  - email + jelszó (admin/HR/könyvelő)  → POST /v1/auth/login (form-data)
  - telefonszám + SMS OTP (dolgozó)     → POST /v1/auth/sms-otp/request → POST /v1/auth/sms-otp/verify

A JWT payload minimum: sub (user_id), tid (tenant_id), exp.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from jose import JWTError, jwt
from pydantic import BaseModel

from payroll_api.config import get_settings


_ph = PasswordHasher()
_settings = get_settings()


def hash_password(plain: str) -> str:
    return _ph.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        _ph.verify(hashed, plain)
        return True
    except VerifyMismatchError:
        return False


class TokenPayload(BaseModel):
    sub: UUID                    # user_id
    tid: UUID                    # tenant_id
    exp: datetime
    roles: list[str] = []


def create_access_token(user_id: UUID, tenant_id: UUID, roles: list[str]) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=_settings.jwt_access_token_minutes)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "exp": expire,
        "roles": roles,
    }
    return jwt.encode(payload, _settings.jwt_secret, algorithm=_settings.jwt_algorithm)


def decode_token(token: str) -> Optional[TokenPayload]:
    try:
        raw = jwt.decode(token, _settings.jwt_secret, algorithms=[_settings.jwt_algorithm])
        return TokenPayload(
            sub=UUID(raw["sub"]),
            tid=UUID(raw["tid"]),
            exp=datetime.fromtimestamp(raw["exp"], tz=timezone.utc),
            roles=raw.get("roles", []),
        )
    except (JWTError, KeyError, ValueError):
        return None

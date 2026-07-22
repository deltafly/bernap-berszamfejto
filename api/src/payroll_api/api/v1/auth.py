"""Auth endpoint-ok: bejelentkezés (email + jelszó)."""
from typing import Annotated
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_no_rls
from payroll_api.config import get_settings
from payroll_api.core.auth import create_access_token, verify_password
from payroll_api.core.rate_limit import limiter
from payroll_api.db.models import AppUser, UserRole
from payroll_api.schemas import TokenResponse


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db_no_rls)],
) -> TokenResponse:
    """Email + jelszó bejelentkezés. Az `username` mezőbe email kerül."""
    settings = get_settings()

    # User keresése (a tenant-aware lookup nem RLS-szel megy itt, mert a
    # session még nem ismeri a tenant-ot)
    stmt = select(AppUser).where(AppUser.email == form.username, AppUser.deleted_at.is_(None))
    user = (await db.execute(stmt)).scalar_one_or_none()

    if not user or not user.password_hash or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Hibás email vagy jelszó",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inaktív felhasználó",
        )

    # Szerepek lekérése
    role_stmt = select(UserRole.role).where(UserRole.user_id == user.id)
    roles = [r for (r,) in (await db.execute(role_stmt)).all()]

    user.last_login_at = datetime.now(timezone.utc)
    user.failed_login_count = 0

    token = create_access_token(user_id=user.id, tenant_id=user.tenant_id, roles=roles)
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_access_token_minutes * 60,
    )

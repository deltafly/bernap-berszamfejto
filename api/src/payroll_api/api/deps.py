"""FastAPI dependencies: bejelentkezett user + RLS-kontextusos DB session."""
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.core.auth import TokenPayload, decode_token
from payroll_api.db.session import SessionLocal, set_rls_context


_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/v1/auth/login")


async def get_current_user(token: Annotated[str, Depends(_oauth2_scheme)]) -> TokenPayload:
    payload = decode_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Érvénytelen vagy lejárt token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


async def get_db_with_rls(
    request: Request,
    user: Annotated[TokenPayload, Depends(get_current_user)],
) -> AsyncIterator[AsyncSession]:
    """Védett endpoint-ok session-je: RLS-kontextus a tenant + user alapján."""
    async with SessionLocal() as session:
        client_ip = request.client.host if request.client else None
        await set_rls_context(
            session,
            tenant_id=user.tid,
            user_id=user.sub,
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent"),
        )
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_db_no_rls() -> AsyncIterator[AsyncSession]:
    """Auth előtti session — pl. login endpoint-hoz."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def require_role(*allowed: str):
    """Dekorátor-szerű dependency: csak ha az user szerepe benne van a listában."""

    async def _checker(user: Annotated[TokenPayload, Depends(get_current_user)]) -> TokenPayload:
        if not set(user.roles) & set(allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Hiányzó jogosultság: {', '.join(allowed)}",
            )
        return user

    return _checker

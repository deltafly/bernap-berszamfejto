"""Adatbázis-kapcsolat: async engine, session-factory, RLS-aware session.

A multi-tenant izoláció a PostgreSQL Row-Level Security-jén keresztül történik.
Minden API request elején a `set_rls_context` függvény beállítja a session-be
az `app.current_tenant_id` és `app.current_user_id` változókat, amiket a DB
policy-k olvasnak.
"""
import os
from collections.abc import AsyncIterator
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from payroll_api.config import get_settings


_settings = get_settings()

# Teszt/CI módban (SQL_DISABLE_POOL=1) NullPool: minden session friss kapcsolatot
# nyit a JELENLEGI event-loopon. Enélkül a pytest-asyncio per-teszt loopjai egy
# korábbi loophoz kötött pooled asyncpg-kapcsolatot örökölnének → RuntimeError.
# Production-ben (alapért.) marad a pooling.
if os.getenv("SQL_DISABLE_POOL", "").lower() in ("1", "true", "yes"):
    engine = create_async_engine(
        _settings.database_url,
        echo=_settings.debug,
        poolclass=NullPool,
    )
else:
    engine = create_async_engine(
        _settings.database_url,
        echo=_settings.debug,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )

SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def set_rls_context(
    session: AsyncSession,
    tenant_id: UUID,
    user_id: Optional[UUID] = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Beállítja a PostgreSQL session-változókat, amiket a RLS-policy-k és az
    audit-trigger használ. `set_config(key, value, true)` a SET LOCAL ekvivalense,
    de paraméter binding-gel működik (ellentétben a SET LOCAL-lal).
    """
    await session.execute(
        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
        {"tid": str(tenant_id)},
    )
    if user_id:
        await session.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
    if ip_address:
        await session.execute(
            text("SELECT set_config('app.current_ip', :ip, true)"),
            {"ip": ip_address},
        )
    if user_agent:
        await session.execute(
            text("SELECT set_config('app.current_user_agent', :ua, true)"),
            {"ua": user_agent[:500]},
        )


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: friss session per request, autocommit a végén."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise

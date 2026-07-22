"""Pytest fixture-ök: test DB, FastAPI client, auth-token gen."""
import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import text

# Test DB-t használjuk — env-ből vagy default-tal
TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres@localhost:5432/payroll_test",
)
os.environ["DATABASE_URL"] = TEST_DB_URL
# NullPool a teszt-engine-hez (lásd db/session.py): a pytest-asyncio per-teszt
# event-loopjai így nem ütköznek egy korábbi loophoz kötött pooled kapcsolattal.
os.environ.setdefault("SQL_DISABLE_POOL", "1")

from payroll_api.main import app  # noqa: E402 — env beállítása után
from payroll_api.core.auth import create_access_token  # noqa: E402


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_DB_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def demo_tenant_id() -> UUID:
    return UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture
def demo_token(demo_tenant_id: UUID) -> str:
    """Sample JWT egy 'tenant_admin' szerepkörrel — csak teszthez."""
    return create_access_token(
        user_id=uuid4(),
        tenant_id=demo_tenant_id,
        roles=["tenant_admin", "hr_manager"],
    )


@pytest_asyncio.fixture
async def authed_client(demo_token: str) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Authorization": f"Bearer {demo_token}"},
    ) as c:
        yield c

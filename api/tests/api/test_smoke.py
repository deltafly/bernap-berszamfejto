"""API smoke-tesztek — minden tesztet ténylegesen lefuttatható HTTP kérésekkel csinálunk."""
import pytest
from httpx import AsyncClient


pytestmark = pytest.mark.asyncio


async def test_healthz_open(client: AsyncClient):
    """Health endpoint nem igényel auth-ot."""
    r = await client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "version" in body


async def test_employees_requires_auth(client: AsyncClient):
    """Auth nélkül 401."""
    r = await client.get("/v1/employees")
    assert r.status_code == 401


async def test_employees_list_with_auth(authed_client: AsyncClient):
    """Authed user le tudja kérni az employees listát (akár üres)."""
    r = await authed_client.get("/v1/employees?limit=10")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


async def test_invalid_token(client: AsyncClient):
    r = await client.get(
        "/v1/employees",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert r.status_code == 401

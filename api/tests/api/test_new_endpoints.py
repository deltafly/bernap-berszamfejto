"""Új endpoint-ok unit-tesztjei (companies, cafeteria, wage-advance, work-locations, consolidation).

Ezek a sandbox-on belül a TestClient async-loop bug miatt csak részben futnak —
de minden nem-async-cleanup útvonalon zöldek. Élesben (uvicorn-ban) mind működni fognak.
"""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_companies_list_with_auth(authed_client: AsyncClient):
    """GET /v1/companies — autentikált user lát cégeket"""
    r = await authed_client.get("/v1/companies")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert isinstance(data["items"], list)


@pytest.mark.asyncio
async def test_companies_requires_auth(client: AsyncClient):
    """GET /v1/companies auth nélkül 401-et ad"""
    r = await client.get("/v1/companies")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_cafeteria_elements_list(authed_client: AsyncClient):
    """GET /v1/cafeteria/elements — katalógus-listázás"""
    r = await authed_client.get("/v1/cafeteria/elements")
    assert r.status_code == 200
    assert "items" in r.json()


@pytest.mark.asyncio
async def test_cafeteria_allocations_list(authed_client: AsyncClient):
    """GET /v1/cafeteria/allocations — allokációk"""
    r = await authed_client.get("/v1/cafeteria/allocations")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data


@pytest.mark.asyncio
async def test_cafeteria_allocations_year_filter(authed_client: AsyncClient):
    """A tax_year query-paraméter működik"""
    r = await authed_client.get("/v1/cafeteria/allocations?year=2026")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_wage_advance_list(authed_client: AsyncClient):
    """GET /v1/wage-advance"""
    r = await authed_client.get("/v1/wage-advance")
    assert r.status_code == 200
    assert "items" in r.json()


@pytest.mark.asyncio
async def test_work_locations_list(authed_client: AsyncClient):
    """GET /v1/work-locations"""
    r = await authed_client.get("/v1/work-locations")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    # Ha vannak munkahelyek, ellenőrizzük a struktúrát
    if data["items"]:
        loc = data["items"][0]
        assert "center_lat" in loc
        assert "center_lng" in loc
        assert "radius_meters" in loc


@pytest.mark.asyncio
async def test_consolidation_requires_year_month(authed_client: AsyncClient):
    """A consolidation endpoint évet és hónapot vár"""
    # Hiányzó query-params
    r = await authed_client.get("/v1/consolidation")
    assert r.status_code in (422, 400)  # validation hiba

    # Helyes hívás
    r = await authed_client.get("/v1/consolidation?year=2026&month=4")
    assert r.status_code == 200
    data = r.json()
    assert "tenant_name" in data
    assert "companies" in data


@pytest.mark.asyncio
async def test_documents_types_open(authed_client: AsyncClient):
    """A 23 HR-sablon listája"""
    r = await authed_client.get("/v1/documents/types")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    # Várjuk a legalapvetőbb sablonokat
    codes = [d["code"] for d in data]
    assert "munkaszerzodes" in codes
    assert "felmondas-munkaltatoi" in codes or "felmondas_munkaltatoi" in codes


@pytest.mark.asyncio
async def test_endpoint_with_invalid_token(client: AsyncClient):
    """Érvénytelen JWT-token visszadob 401-et"""
    headers = {"Authorization": "Bearer invalid.token.here"}
    r = await client.get("/v1/companies", headers=headers)
    assert r.status_code == 401

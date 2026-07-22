"""Havi cockpit API teszt.

Teszteli a /v1/cockpit/{year}/{month} endpoint-ot a sandbox demó-adatokon.
"""
import os
from datetime import date

import pytest
from httpx import AsyncClient

from payroll_api.api.v1.cockpit import _count_workdays


# ─── Munkanapok számítása ────────────────────────────────

class TestWorkdaysCount:
    def test_january_2026(self):
        """2026.01: 31 nap, ebből hétvégék + 01.01 (Újév)
        31 - 8 (szombat-vasárnap) - 1 (Újév) = 22 munkanap"""
        result = _count_workdays(2026, 1)
        # 2026.01.01 csütörtök (Újév), tehát 1 ünnepnap a héten
        assert 21 <= result <= 22, f"Várt 21-22 munkanap, kapott {result}"

    def test_april_2026_easter(self):
        """2026.04: 30 nap, ebből hétvégék + 04.03 (Nagypéntek) + 04.06 (Húsvét hétfő)
        30 - 8 - 2 = 20 munkanap"""
        result = _count_workdays(2026, 4)
        assert 19 <= result <= 21, f"Várt 19-21 munkanap, kapott {result}"

    def test_august_2026_state_holiday(self):
        """2026.08: 31 nap, ebből hétvégék + 08.20 (Államalapítás)
        31 - 10 (szombat-vasárnap) - 1 = 20 munkanap"""
        result = _count_workdays(2026, 8)
        assert 19 <= result <= 21


# ─── API endpoint smoke tesztek ──────────────────────────

@pytest.mark.asyncio
async def test_cockpit_requires_auth(client: AsyncClient):
    """Cockpit endpoint authentikációt vár"""
    r = await client.get("/v1/cockpit/2026/4")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_cockpit_returns_correct_structure(authed_client: AsyncClient):
    """Helyes válasz-struktúra"""
    r = await authed_client.get("/v1/cockpit/2026/4")
    assert r.status_code == 200
    data = r.json()

    # Top-level mezők
    assert "tenant_id" in data
    assert "tenant_name" in data
    assert "year" in data
    assert "month" in data
    assert "label_hu" in data
    assert "workdays_in_month" in data
    assert "companies" in data

    # 2026.04 magyar címke
    assert data["label_hu"] == "2026. április"

    # Számoló mezők
    assert "total_companies" in data
    assert "companies_closed" in data
    assert "companies_in_progress" in data
    assert "companies_incomplete" in data

    # Listák
    assert isinstance(data["companies"], list)


@pytest.mark.asyncio
async def test_cockpit_company_has_required_fields(authed_client: AsyncClient):
    """Minden cégnek meg kell adni a státusz-mezőket"""
    r = await authed_client.get("/v1/cockpit/2026/4")
    assert r.status_code == 200
    data = r.json()

    if data["companies"]:
        c = data["companies"][0]
        # Kötelező mezők
        for field in [
            "company_id", "company_name", "company_tax_number",
            "employee_count", "employees_with_bank", "employees_without_bank",
            "workdays_in_month", "time_entries_present", "time_entries_missing_days",
            "cafeteria_allocations_count",
            "pay_run_state", "pay_runs_total", "pay_runs_calculated", "pay_runs_finalized",
            "has_payslips", "has_bank_transfer", "has_nav_export",
            "overall_status",
        ]:
            assert field in c, f"Hiányzó mező: {field}"


@pytest.mark.asyncio
async def test_cockpit_aggregates_match_companies(authed_client: AsyncClient):
    """A top-level számok megegyeznek a cégenkénti státuszokkal"""
    r = await authed_client.get("/v1/cockpit/2026/4")
    data = r.json()

    if data["total_companies"] > 0:
        # Részösszegek összege == teljes szám
        sum_statuses = (data["companies_closed"] +
                       data["companies_in_progress"] +
                       data["companies_incomplete"])
        assert sum_statuses == data["total_companies"]


@pytest.mark.asyncio
async def test_cockpit_overall_status_values(authed_client: AsyncClient):
    """Az overall_status csak megengedett értékek lehetnek"""
    r = await authed_client.get("/v1/cockpit/2026/4")
    data = r.json()

    valid_statuses = {"closed", "in_progress", "incomplete"}
    for c in data["companies"]:
        assert c["overall_status"] in valid_statuses, \
            f"Érvénytelen overall_status: {c['overall_status']}"


@pytest.mark.asyncio
async def test_cockpit_invalid_month(authed_client: AsyncClient):
    """Érvénytelen hónap (>12 vagy <1)"""
    # 13. hónap nincs
    r = await authed_client.get("/v1/cockpit/2026/13")
    # Bár a path-paraméter int-ként validál, az endpoint maga is
    # üres listát fog visszaadni (nincs ilyen hónap). Vagy explicit hibát dob.
    # Tesztelhetjük hogy nem crashel:
    assert r.status_code in (200, 422, 400)

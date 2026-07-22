"""End-to-end teszt az adóelőleg-nyilatkozat endpointokra valós PostgreSQL ellen.

Bizonyítja a TELJES wiring-et: a könyvelő által a form-endpointokon át rögzített
családi + személyi kedvezmény nyilatkozatot UGYANAZ a `derive_employee_credits`
olvassa vissza, amit a cégszintű batch-számfejtés (`/pay-runs/run`) használ.
PostgreSQL nélküli lightweight sandboxban automatikusan skip-el.
"""
from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from payroll_api.core.auth import create_access_token
from payroll_api.main import app
from payroll_api.services.pay_run_service import derive_employee_credits
from tests.conftest import TEST_DB_URL

pytestmark = pytest.mark.asyncio


async def _session_or_skip():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    session = Session()
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - csak DB nélküli sandboxban fut ide
        await session.close()
        await engine.dispose()
        pytest.skip(f"PostgreSQL tesztadatbázis nem elérhető: {exc}")
    return engine, session


async def test_tax_declarations_endpoints_feed_payroll_credits():
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    user_id = uuid4()

    token = create_access_token(
        user_id=user_id,
        tenant_id=tenant_id,
        roles=["tenant_admin", "hr_manager", "accountant"],
    )

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Nyilatkozat E2E Iroda', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (
              id, tenant_id, name, tax_number, company_registry_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              bank_account, email, is_active
            ) VALUES (
              :cid, :tid, 'Nyilatkozat Kft.', '98765434-2-10', '10-09-987654',
              '3300', 'Eger', 'Dobó utca', '1',
              '11773016-11111111-00000000', 'decl@example.hu', true
            )
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, personnel_number,
              last_name, first_name, mother_name, birth_place, birth_date, gender,
              tax_id, social_security_id, permanent_postal_code, permanent_city,
              permanent_street_name, permanent_house_number,
              bank_account, email, payslip_email_enabled, is_active
            ) VALUES (
              :eid, :tid, :cid, 'DECL-001',
              'Dobó', 'István', 'Sárközy Anna', 'Ruszka', '1990-05-10', 'female',
              '8372123454', '123-456-788', '3300', 'Eger',
              'Vár utca', '7', '11773016-22222222-00000000',
              'istvan.dobo@example.hu', true, true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            # 1. Családi kedvezmény: 2 kedvezményezett eltartott, márciustól év végéig
            fa = await client.put(f"/v1/employees/{employee_id}/family-allowance", json={
                "tax_year": 2026,
                "from_month": 3,
                "to_month": 12,
                "eligible_count": 2,
                "non_eligible_count": 1,
                "decline_contribution_credit": False,
            })
            assert fa.status_code == 200, fa.text
            assert fa.json()["updated_months"] == list(range(3, 13))

            # 2. Személyi kedvezmény: kétgyermekes anya, az év elejétől
            pc = await client.put(f"/v1/employees/{employee_id}/personal-credits", json={
                "kinds": ["mother_of_two"],
                "valid_from": "2026-01-01",
            })
            assert pc.status_code == 200, pc.text

            # 3. Visszaolvasás a form előkitöltő GET-jén (május → benne a tartományban)
            got = await client.get(
                f"/v1/employees/{employee_id}/tax-declarations?year=2026&month=5"
            )
            assert got.status_code == 200, got.text
            body = got.json()
            assert body["family_allowance"] is not None
            assert body["family_allowance"]["eligible_count"] == 2
            assert body["family_allowance"]["non_eligible_count"] == 1
            assert "mother_of_two" in body["personal_credit_kinds"]

            # Január NINCS a családi tartományban (március-tól) → üres
            got_jan = await client.get(
                f"/v1/employees/{employee_id}/tax-declarations?year=2026&month=1"
            )
            assert got_jan.json()["family_allowance"] is None
            # de a személyi kedvezmény januártól érvényes
            assert "mother_of_two" in got_jan.json()["personal_credit_kinds"]

        # 4. A LÉNYEG: ugyanaz a consumer (amit a batch pay-run hív) látja a nyilatkozatot
        await session.commit()  # friss snapshot az API commitjai után
        family, personal = await derive_employee_credits(session, employee_id, 2026, 5)
        assert family is not None
        assert family.eligible_count == 2
        assert family.non_eligible_count == 1
        assert personal.mother_of_two is True
        assert personal.young_under_25 is False

        # Március előtt (február) nincs családi nyilatkozat → None
        family_feb, _ = await derive_employee_credits(session, employee_id, 2026, 2)
        assert family_feb is None
    finally:
        await session.close()
        await engine.dispose()


async def test_employee_update_extended_fields():
    """A bővített EmployeeUpdate (születési dátum, nem, adóazonosító, TAJ, törzsszám)
    a PATCH-en keresztül tényleg a modellre íródik — a szerkesztő-form wiringe."""
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    user_id = uuid4()
    token = create_access_token(
        user_id=user_id, tenant_id=tenant_id,
        roles=["tenant_admin", "hr_manager"],
    )

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Edit E2E Iroda', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (
              id, tenant_id, name, tax_number, company_registry_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              bank_account, email, is_active
            ) VALUES (
              :cid, :tid, 'Edit Kft.', '98765434-2-10', '10-09-987654',
              '3300', 'Eger', 'Dobó utca', '1',
              '11773016-11111111-00000000', 'edit@example.hu', true
            )
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, personnel_number,
              last_name, first_name, is_active
            ) VALUES (
              :eid, :tid, :cid, 'EDIT-001', 'Régi', 'Név', true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport, base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            patched = await client.patch(f"/v1/employees/{employee_id}", json={
                "last_name": "Új",
                "first_name": "Dolgozó",
                "personnel_number": "EDIT-042",
                "birth_date": "1991-07-03",
                "gender": "female",
                "tax_id": "8372123454",
                "social_security_id": "123-456-789",
            })
            assert patched.status_code == 200, patched.text
            body = patched.json()
            assert body["last_name"] == "Új"
            assert body["birth_date"] == "1991-07-03"
            assert body["gender"] == "female"
            assert body["tax_id"] == "8372123454"
            assert body["social_security_id"] == "123-456-789"
            assert body["personnel_number"] == "EDIT-042"
    finally:
        await session.close()
        await engine.dispose()


async def test_severance_efo_flat_tax_endpoints():
    """A végkielégítés (dolgozó-adatból) + EFO + átalányadó kalkulátorok
    end-to-end: a route-ok a pure motorokat hívják és értelmes számot adnak."""
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    user_id = uuid4()
    token = create_access_token(
        user_id=user_id, tenant_id=tenant_id,
        roles=["tenant_admin", "hr_manager", "accountant"],
    )

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Calc E2E Iroda', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (
              id, tenant_id, name, tax_number, company_registry_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              bank_account, email, is_active
            ) VALUES (
              :cid, :tid, 'Calc Kft.', '98765434-2-10', '10-09-987654',
              '3300', 'Eger', 'Dobó utca', '1',
              '11773016-11111111-00000000', 'calc@example.hu', true
            )
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        # 12 éve dolgozó, 65 alatti → Mt.77.§(3): 3 havi alap, bónusz nélkül
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, personnel_number,
              last_name, first_name, birth_date, is_active
            ) VALUES (
              :eid, :tid, :cid, 'CALC-001', 'Hosszú', 'Szolgálat', '1980-03-01', true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.execute(text("""
            INSERT INTO employment (
              id, tenant_id, employee_id, kind, start_date, income_type,
              agreed_wage, weekly_hours, pay_via_transfer, apply_minimum_wage
            ) VALUES (
              :emid, :tid, :eid, 'foglalkozas_fo', '2014-01-01', 'monthly_salary',
              500000, 40, true, true
            )
        """), {"emid": str(uuid4()), "tid": str(tenant_id), "eid": str(employee_id)})
        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport, base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            # Végkielégítés: 12 év (2014→2026), 500k bér → 3 havi = 1 500 000
            sev = await client.get(
                f"/v1/employees/{employee_id}/severance?termination_date=2026-06-30"
            )
            assert sev.status_code == 200, sev.text
            sb = sev.json()
            assert sb["years_of_service"] == 12
            assert sb["base_months"] == 3
            assert sb["bonus_months"] == 0
            assert sb["total_amount"] == 1500000.0

            # Kizáró ok → 0
            sev0 = await client.get(
                f"/v1/employees/{employee_id}/severance"
                "?termination_date=2026-06-30&excluded_by_77_5=true"
            )
            assert sev0.json()["total_amount"] == 0.0

            # EFO: 10 nap, napi 12 000 Ft, mezőgazdasági idénymunka, szakképzetlen
            efo = await client.post("/v1/calc/efo", json={
                "period_year": 2026, "period_month": 6,
                "efo_kind": "mezogazd_idenymunka_1_120",
                "skill_level": "unskilled",
                "days_worked": 10, "daily_gross_wage": "12000",
            })
            assert efo.status_code == 200, efo.text
            eb = efo.json()
            assert eb["total_gross_wage"] == 120000.0
            assert eb["total_kozteher"] > 0
            assert eb["total_exempt_cap"] > 0

            # Átalányadó: 5M bevétel, 40% költséghányad
            flat = await client.post("/v1/calc/flat-tax", json={
                "period_year": 2026,
                "annual_gross_revenue": "5000000",
                "cost_share_percent": 40,
            })
            assert flat.status_code == 200, flat.text
            fb = flat.json()
            # adóalap = 5M × 60% = 3M; cap = 322800×12/2 = 1 936 800; szja = 15%×(3M-cap)
            assert fb["annual_tax_base"] == 3000000.0
            assert fb["annual_tax_exempt_cap"] == 1936800.0
            assert fb["annual_szja"] == 159480.0
    finally:
        await session.close()
        await engine.dispose()

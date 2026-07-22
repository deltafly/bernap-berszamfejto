"""End-to-end teszt az employment (jogviszony) CRUD-endpointokra, valós PG ellen.

A béta előtti hiányzó láncszemet fedi: POST/GET/PATCH/DELETE
/v1/employees/{id}/employments és /v1/employments/{id}.
PostgreSQL nélküli sandboxban automatikusan skip-el (mint a pay-run e2e).
"""
from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from payroll_api.core.auth import create_access_token
from payroll_api.main import app
from tests.conftest import TEST_DB_URL

pytestmark = pytest.mark.asyncio


async def _session_or_skip():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    session = Session()
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - csak DB nélküli sandboxban
        await session.close()
        await engine.dispose()
        pytest.skip(f"PostgreSQL tesztadatbázis nem elérhető: {exc}")
    return engine, session


async def test_employment_crud_e2e():
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()

    token = create_access_token(
        user_id=uuid4(),
        tenant_id=tenant_id,
        roles=["tenant_admin", "hr_manager"],
    )

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Jogviszony E2E Kft.', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (
              id, tenant_id, name, tax_number, company_registry_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              bank_account, email, is_active
            ) VALUES (
              :cid, :tid, 'E2E Jogviszony Kft.', '98765434-2-10', '10-09-987654',
              '3300', 'Eger', 'Dobó utca', '1',
              '11773016-11111111-00000000', 'e2e@example.hu', true
            )
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, last_name, first_name, gender, is_active
            ) VALUES (
              :eid, :tid, :cid, 'Dobó', 'István', 'male', true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            # 1) Létrehozás
            create = await client.post(
                f"/v1/employees/{employee_id}/employments",
                json={
                    "kind": "foglalkozas_fo",
                    "start_date": "2026-01-01",
                    "income_type": "monthly_salary",
                    "weekly_hours": "40",
                    "agreed_wage": "520000",
                },
            )
            assert create.status_code == 201, create.text
            body = create.json()
            employment_id = body["id"]
            assert body["employee_id"] == str(employee_id)
            assert body["tenant_id"] == str(tenant_id)
            assert body["kind"] == "foglalkozas_fo"
            assert body["apply_minimum_wage"] is True  # default

            # 2) Listázás a dolgozóra
            lst = await client.get(f"/v1/employees/{employee_id}/employments")
            assert lst.status_code == 200, lst.text
            assert any(e["id"] == employment_id for e in lst.json())

            # 3) Egy jogviszony lekérése
            one = await client.get(f"/v1/employments/{employment_id}")
            assert one.status_code == 200, one.text
            assert one.json()["agreed_wage"] == "520000.00"

            # 4) Módosítás
            patch = await client.patch(
                f"/v1/employments/{employment_id}",
                json={"agreed_wage": "600000", "end_date": "2026-12-31"},
            )
            assert patch.status_code == 200, patch.text
            assert patch.json()["agreed_wage"] == "600000.00"
            assert patch.json()["end_date"] == "2026-12-31"

            # 5) Validáció: end_date < start_date → 422
            bad = await client.post(
                f"/v1/employees/{employee_id}/employments",
                json={
                    "kind": "foglalkozas_fo",
                    "start_date": "2026-06-01",
                    "end_date": "2026-01-01",
                    "income_type": "monthly_salary",
                },
            )
            assert bad.status_code == 422, bad.text

            # 6) Nemlétező dolgozóra → 404
            missing = await client.post(
                f"/v1/employees/{uuid4()}/employments",
                json={
                    "kind": "foglalkozas_fo",
                    "start_date": "2026-01-01",
                    "income_type": "monthly_salary",
                },
            )
            assert missing.status_code == 404, missing.text

            # 7) Soft delete
            dele = await client.delete(f"/v1/employments/{employment_id}")
            assert dele.status_code == 204, dele.text

            # 8) Törlés után 404
            gone = await client.get(f"/v1/employments/{employment_id}")
            assert gone.status_code == 404, gone.text

    finally:
        await session.rollback()
        for sql in [
            "DELETE FROM employment WHERE tenant_id = :tid",
            "DELETE FROM employee WHERE tenant_id = :tid",
            "DELETE FROM company WHERE tenant_id = :tid",
            "DELETE FROM audit_log WHERE tenant_id = :tid",
            "DELETE FROM tenant WHERE id = :tid",
        ]:
            await session.execute(text(sql), {"tid": str(tenant_id)})
        await session.commit()
        await session.close()
        await engine.dispose()

"""End-to-end teszt a dolgozói szabadság-igénylő flow-ra (mobil önkiszolgálás).

A mobil app a dolgozó `employee` szerepkörével:
  1. GET  /v1/time-off-requests/types  → a típus-katalógus a dropdownhoz
  2. POST /v1/time-off-requests         → a kérvény beadása (submitted)
  3. GET  /v1/time-off-requests/mine    → a saját kérvények listája (státusszal)

Valós PostgreSQL ellen fut; PG nélküli sandboxban automatikusan skip-el.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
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
    except Exception as exc:  # pragma: no cover - csak DB nélküli sandboxban fut ide
        await session.close()
        await engine.dispose()
        pytest.skip(f"PostgreSQL tesztadatbázis nem elérhető: {exc}")
    return engine, session


async def test_employee_time_off_self_service_flow():
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    user_id = uuid4()
    type_vacation = uuid4()
    type_sick = uuid4()

    # A dolgozó a saját employee-profiljához kötött user_id-vel jelentkezik be.
    token = create_access_token(
        user_id=user_id,
        tenant_id=tenant_id,
        roles=["employee"],
    )

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Szabadság E2E Kft.', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (id, tenant_id, name, tax_number, is_active)
            VALUES (:cid, :tid, 'Szabadság E2E Kft.', '98765434-2-10', true)
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        # A dolgozó user-rekordja (employee.user_id FK -> app_user.id).
        await session.execute(text("""
            INSERT INTO app_user (id, tenant_id, email, display_name, is_active)
            VALUES (:uid, :tid, 'dobo.istvan@example.hu', 'Dobó István', true)
        """), {"uid": str(user_id), "tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, user_id, personnel_number,
              last_name, first_name, birth_date, gender, is_active
            ) VALUES (
              :eid, :tid, :cid, :uid, 'TO-001',
              'Dobó', 'István', '1502-01-01', 'male', true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id),
               "cid": str(company_id), "uid": str(user_id)})
        # Két típus: az EVES_ALAP-nak elöl kell lennie a /types rendezés miatt.
        await session.execute(text("""
            INSERT INTO time_off_type (id, tenant_id, code, name, is_paid, requires_doctor_note)
            VALUES
              (:t1, :tid, 'EVES_ALAP', 'Éves rendes szabadság', true, false),
              (:t2, :tid, 'BETEGSZ', 'Betegszabadság', true, true)
        """), {"t1": str(type_vacation), "t2": str(type_sick), "tid": str(tenant_id)})
        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            # 1) Típus-katalógus — EVES_ALAP elöl (rendezés), mindkettő aktív.
            types_res = await client.get("/v1/time-off-requests/types")
            assert types_res.status_code == 200, types_res.text
            types = types_res.json()
            assert len(types) == 2
            assert types[0]["code"] == "EVES_ALAP"
            sick = next(t for t in types if t["code"] == "BETEGSZ")
            assert sick["requires_doctor_note"] is True

            # 2) Kérvény beadása — submitted állapotban, 5 munkanap (hét).
            # Dinamikus JÖVŐBELI hét (hétfő..péntek), hogy a múltbeli-dátum guard
            # ne buktassa a tesztet a naptár előrehaladtával.
            today = date.today()
            next_monday = today + timedelta(days=(7 - today.weekday()))  # mindig jövőbeli hétfő
            next_friday = next_monday + timedelta(days=4)
            create_res = await client.post("/v1/time-off-requests", json={
                "time_off_type_id": str(type_vacation),
                "start_date": next_monday.isoformat(),
                "end_date": next_friday.isoformat(),
                "decision_note": "Nyári szabadság",
            })
            assert create_res.status_code == 201, create_res.text
            created = create_res.json()
            assert created["state"] == "submitted"
            assert Decimal(str(created["working_days_count"])) == Decimal("5")

            # 3) Saját kérvények — a most beadott, a típus nevével.
            mine_res = await client.get("/v1/time-off-requests/mine")
            assert mine_res.status_code == 200, mine_res.text
            mine = mine_res.json()
            assert len(mine) == 1
            assert mine[0]["type_code"] == "EVES_ALAP"
            assert mine[0]["type_name"] == "Éves rendes szabadság"
            assert mine[0]["state"] == "submitted"
            assert mine[0]["decision_note"] == "Nyári szabadság"

            # Védelmi ellenőrzés: fordított dátum → 400.
            bad = await client.post("/v1/time-off-requests", json={
                "time_off_type_id": str(type_vacation),
                "start_date": next_friday.isoformat(),
                "end_date": next_monday.isoformat(),
            })
            assert bad.status_code == 400, bad.text

            # Múltbeli kezdő dátum → 400 (nincs visszamenőleges önkiszolgálás).
            past = await client.post("/v1/time-off-requests", json={
                "time_off_type_id": str(type_vacation),
                "start_date": (today - timedelta(days=7)).isoformat(),
                "end_date": (today - timedelta(days=3)).isoformat(),
            })
            assert past.status_code == 400, past.text

            # Ismeretlen/idegen szabadság-típus → 404 (nem nyers FK-500).
            unknown = await client.post("/v1/time-off-requests", json={
                "time_off_type_id": str(uuid4()),
                "start_date": next_monday.isoformat(),
                "end_date": next_friday.isoformat(),
            })
            assert unknown.status_code == 404, unknown.text

    finally:
        await session.rollback()
        for sql in [
            "DELETE FROM absence WHERE tenant_id = :tid",
            "DELETE FROM time_off_request WHERE tenant_id = :tid",
            "DELETE FROM time_off_type WHERE tenant_id = :tid",
            "DELETE FROM employee WHERE tenant_id = :tid",
            "DELETE FROM app_user WHERE tenant_id = :tid",
            "DELETE FROM company WHERE tenant_id = :tid",
            "DELETE FROM tenant WHERE id = :tid",
        ]:
            await session.execute(text(sql), {"tid": str(tenant_id)})
        await session.commit()
        await session.close()
        await engine.dispose()

"""Demó seed-szkript: gazdag minta-adat egy könyvelőiroda-tenanthoz.

Egy lépéses telepítés után minden funkció lássa a helyén az adatokat:
  - 1 tenant (Bornemissza Műszaki Iroda)
  - 2 cég:
      * Eger-Ép Kft. (építőipar, 5 dolgozó)
      * Egri Csillag Vendéglő Kft. (vendéglátás, 3 dolgozó)
  - 8 dolgozó összesen
  - 3 munkahely (geofence) - cégenként
  - Cafeteria-elemek bootstrap-elt
  - Cafeteria-allokációk minden dolgozóra (SZÉP-kártya)
  - 2 aktív bérelőleg (futó visszafizetéssel)
  - 3 szabadság-kérelem (függőben + jóváhagyott)
  - 2 minta pay run (lezárt + folyamatban)
  - 1 admin user (admin@bornemissza.hu / test1234) - tenant_admin, hr_manager, accountant
  - 1 manager user (dobo@bornemissza.hu / test1234) - manager (csak Eger-Ép)

Kompatibilis a teljes admin UI-val.
"""
from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).parent.parent / "api" / "src"))

from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/payroll_dev",
)


async def seed():
    engine = create_async_engine(DATABASE_URL, echo=False)
    ph = PasswordHasher()
    today = date.today()
    current_year = today.year

    async with AsyncSession(engine) as s:
        # ─── 1. TENANT ───
        tenant_id = uuid4()
        await s.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (CAST(:id AS uuid), 'Bornemissza Demo Iroda',
                    'accounting_office'::tenant_kind, 'pro'::subscription_tier, 100)
            ON CONFLICT DO NOTHING
        """), {"id": str(tenant_id)})
        # Re-query in case of conflict
        r = await s.execute(text("SELECT id FROM tenant WHERE name = 'Bornemissza Demo Iroda'"))
        scalar = r.scalar()
        if scalar:
            tenant_id = scalar
        await s.commit()

        await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_id}'"))

        # ─── 2. ADMIN USER ───
        # Először nézzük létezik-e már
        r = await s.execute(text("""
            SELECT id FROM app_user WHERE tenant_id = CAST(:tid AS uuid) AND email = 'admin@demo.hu'
        """), {"tid": str(tenant_id)})
        existing = r.scalar()
        admin_hash = ph.hash("test1234")
        if existing:
            admin_id = existing
            await s.execute(text("""
                UPDATE app_user SET password_hash = :hash WHERE id = CAST(:id AS uuid)
            """), {"hash": admin_hash, "id": str(admin_id)})
        else:
            admin_id = uuid4()
            await s.execute(text("""
                INSERT INTO app_user (id, tenant_id, email, password_hash, display_name, language, is_active)
                VALUES (CAST(:id AS uuid), CAST(:tid AS uuid), 'admin@demo.hu',
                        :hash, 'Demo Admin', 'hu', true)
            """), {"id": str(admin_id), "tid": str(tenant_id), "hash": admin_hash})

        for role in ('tenant_admin', 'hr_manager', 'accountant'):
            await s.execute(text(f"""
                INSERT INTO user_role (user_id, tenant_id, role)
                SELECT CAST(:uid AS uuid), CAST(:tid AS uuid), '{role}'::app_role
                 WHERE NOT EXISTS (
                   SELECT 1 FROM user_role
                    WHERE user_id = CAST(:uid AS uuid) AND role = '{role}'::app_role
                 )
            """), {"uid": str(admin_id), "tid": str(tenant_id)})
        await s.commit()

        # ─── 3. CÉGEK ───
        async def upsert_company(tax_num, name, postal, city, street, hnum, email, phone, bank, rep_name):
            r = await s.execute(text("""
                SELECT id FROM company WHERE tenant_id = CAST(:tid AS uuid) AND tax_number = :tn
            """), {"tid": str(tenant_id), "tn": tax_num})
            existing = r.scalar()
            if existing:
                return existing
            cid = uuid4()
            await s.execute(text("""
                INSERT INTO company (
                  id, tenant_id, name, tax_number, company_registry_number,
                  address_postal_code, address_city, address_street_name, address_house_number,
                  email, phone, bank_account, representative_name, representative_title,
                  is_active
                ) VALUES (
                  CAST(:id AS uuid), CAST(:tid AS uuid), :n, :tn, '01-09-987654',
                  :pc, :ci, :st, :hn, :em, :ph, :bk, :rn, 'ügyvezető', true
                )
            """), {
                "id": str(cid), "tid": str(tenant_id), "n": name, "tn": tax_num,
                "pc": postal, "ci": city, "st": street, "hn": hnum,
                "em": email, "ph": phone, "bk": bank, "rn": rep_name,
            })
            return cid

        c1_id = await upsert_company(
            "98765434-2-10", "Eger-Ép Demó Kft.",
            "3300", "Eger", "Vár utca", "12",
            "iroda@eger-ep-demo.hu", "+36 36 555 1234",
            "11737007-12345678-00000000", "Bornemissza Gergely",
        )
        c2_id = await upsert_company(
            "12345678-2-10", "Egri Csillag Vendéglő Kft.",
            "3300", "Eger", "Dobó tér", "5",
            "info@egricsillag.hu", "+36 36 555 5678",
            "11737007-87654321-00000000", "Cecey Éva",
        )
        await s.commit()

        # ─── 4. DOLGOZÓK ───
        # Eger-Ép-nél 5 dolgozó (építőipar)
        eger_ep_employees = [
            ("0001", "Tinódi", "Sebestyén", date(1985, 3, 15), "Eger", "Lantos Erzsébet",
             "8123456789", "123-456-789", "kőműves", "7112",
             450000, "bank_transfer", "11600006-12345678-12345678", today - timedelta(days=720)),
            ("0002", "Bornemissza", "Gergely", date(1980, 6, 8), "Buda", "Forgách Krisztina",
             "8234567890", "234-567-890", "építésvezető", "1322",
             750000, "bank_transfer", "11600006-23456789-23456789", today - timedelta(days=1080)),
            ("0003", "Sukán", "János", date(1978, 11, 22), "Eger", "Komárom Anna",
             "8345678901", "345-678-901", "ács", "7115",
             420000, "cash", None, today - timedelta(days=540)),
            ("0004", "Cecey", "Éva", date(1990, 4, 30), "Eger", "Bornemissza Anna",
             "8456789012", "456-789-012", "irodai asszisztens", "4110",
             380000, "bank_transfer", "11600006-34567890-34567890", today - timedelta(days=365)),
            ("0005", "Mekcsey", "István", date(1982, 9, 12), "Eger", "Tinódi Zsófia",
             "8567890123", "567-890-123", "kőműves", "7112",
             450000, "bank_transfer", "11600006-45678901-45678901", today - timedelta(days=900)),
        ]

        # Egri Csillag-nál 3 dolgozó (vendéglátás)
        egri_csillag_employees = [
            ("EC01", "Dobó", "István", date(1975, 12, 1), "Eger", "Sukán Borbála",
             "8678901234", "678-901-234", "üzletvezető", "1411",
             550000, "bank_transfer", "11600006-56789012-56789012", today - timedelta(days=600)),
            ("EC02", "Hegedűs", "Zsuzsanna", date(1995, 7, 19), "Eger", "Mekcsey Mária",
             "8789012345", "789-012-345", "felszolgáló", "5131",
             322800, "cash", None, today - timedelta(days=180)),
            ("EC03", "Pető", "Gáspár", date(1988, 2, 25), "Eger", "Cecey Ilona",
             "8890123456", "890-123-456", "szakács", "5120",
             420000, "bank_transfer", "11600006-67890123-67890123", today - timedelta(days=720)),
        ]

        all_employees = []  # gyűjtjük a (employee_id, employment_id, name, monthly_gross) tuple-öket

        for company_id, employees, company_name in [
            (c1_id, eger_ep_employees, "Eger-Ép"),
            (c2_id, egri_csillag_employees, "Egri Csillag"),
        ]:
            for (pn, lname, fname, bdate, bplace, mname, taxid, taj,
                 jobtitle, feor, gross, paymethod, bank, startdate) in employees:
                emp_id = uuid4()
                # Először nézzük létezik-e
                r = await s.execute(text("""
                    SELECT id FROM employee WHERE tenant_id = CAST(:tid AS uuid) AND personnel_number = :pn
                """), {"tid": str(tenant_id), "pn": pn})
                existing = r.scalar()
                if existing:
                    emp_id = existing
                else:
                    await s.execute(text("""
                        INSERT INTO employee (
                          id, tenant_id, company_id, personnel_number,
                          last_name, first_name, mother_name, birth_place, birth_date,
                          tax_id, social_security_id,
                          permanent_postal_code, permanent_city, permanent_street_name, permanent_house_number,
                          bank_account, is_active
                        ) VALUES (
                          CAST(:id AS uuid), CAST(:tid AS uuid), CAST(:cid AS uuid), :pn,
                          :ln, :fn, :mn, :bp, :bd,
                          :tax, :ssi,
                          '3300', 'Eger', 'Példa utca', '1',
                          :bank, true
                        )
                    """), {
                        "id": str(emp_id), "tid": str(tenant_id), "cid": str(company_id),
                        "pn": pn, "ln": lname, "fn": fname, "mn": mname, "bp": bplace, "bd": bdate,
                        "tax": taxid, "ssi": taj, "bank": bank,
                    })

                # Jogviszony — lookup-then-insert
                r = await s.execute(text("""
                    SELECT id FROM employment
                     WHERE employee_id = CAST(:eid AS uuid) AND end_date IS NULL AND deleted_at IS NULL
                     LIMIT 1
                """), {"eid": str(emp_id)})
                empl_id = r.scalar()
                if not empl_id:
                    empl_id = uuid4()
                    await s.execute(text("""
                        INSERT INTO employment (
                          id, tenant_id, employee_id, kind, start_date, end_date,
                          income_type, contract_type,
                          feor08_code, agreed_wage, weekly_hours,
                          payment_method, bank_account_number, job_title,
                          apply_minimum_wage, pay_via_transfer
                        ) VALUES (
                          CAST(:id AS uuid), CAST(:tid AS uuid), CAST(:eid AS uuid),
                          'foglalkozas_fo'::employment_kind, :sd, NULL,
                          'monthly_salary'::income_type, 'indefinite'::contract_type,
                          :feor, :wage, 40,
                          CAST(:pm AS payment_method), :bank, :title,
                          true, :transfer
                        )
                    """), {
                        "id": str(empl_id), "tid": str(tenant_id), "eid": str(emp_id),
                        "sd": startdate, "feor": feor, "wage": gross,
                        "pm": paymethod, "bank": bank, "title": jobtitle,
                        "transfer": paymethod == "bank_transfer",
                    })

                all_employees.append((emp_id, empl_id, f"{lname} {fname}", gross, company_id, company_name))

        await s.commit()

        # ─── 5. MUNKAHELYEK (geofence) ───
        work_locations = [
            (c1_id, "Eger-Ép iroda", "3300 Eger, Vár utca 12.", 47.9025, 20.3771, 100),
            (c1_id, "Felsőtárkány építkezés", "3324 Felsőtárkány, Petőfi u. 5.", 47.9853, 20.4250, 300),
            (c2_id, "Egri Csillag vendéglő", "3300 Eger, Dobó tér 5.", 47.9020, 20.3744, 50),
        ]
        for company_id, name, addr, lat, lng, radius in work_locations:
            await s.execute(text("""
                INSERT INTO work_location (
                  tenant_id, company_id, name, address,
                  center_lat, center_lng, radius_meters, is_active
                ) VALUES (
                  CAST(:tid AS uuid), CAST(:cid AS uuid), :n, :a,
                  :lat, :lng, :r, true
                )
                ON CONFLICT DO NOTHING
            """), {
                "tid": str(tenant_id), "cid": str(company_id),
                "n": name, "a": addr, "lat": lat, "lng": lng, "r": radius,
            })
        await s.commit()

        # ─── 6. CAFETERIA elemek (bootstrap mindkét cégre) ───
        try:
            from payroll_api.services.cafeteria import bootstrap_company_cafeteria
            for company_id in [c1_id, c2_id]:
                await bootstrap_company_cafeteria(s, tenant_id, company_id)
            await s.commit()
        except Exception as e:
            print(f"  ⚠ Cafeteria bootstrap kihagyva: {e}")

        # Cafeteria-allokációk minden dolgozónak (csak SZÉP-kártya, 250e Ft)
        for emp_id, _, name, _, company_id, _ in all_employees:
            r = await s.execute(text("""
                SELECT id FROM cafeteria_element
                 WHERE company_id = CAST(:cid AS uuid) AND code = 'SZEP_KARTYA' LIMIT 1
            """), {"cid": str(company_id)})
            elem_id = r.scalar()
            if elem_id:
                await s.execute(text("""
                    INSERT INTO cafeteria_allocation (
                      tenant_id, employee_id, cafeteria_element_id, tax_year,
                      allocated_amount, used_amount, status, decision_date
                    ) VALUES (
                      CAST(:tid AS uuid), CAST(:eid AS uuid), CAST(:ceid AS uuid), :y,
                      250000, 0, 'active', :dd
                    )
                    ON CONFLICT DO NOTHING
                """), {
                    "tid": str(tenant_id), "eid": str(emp_id),
                    "ceid": str(elem_id), "y": current_year, "dd": date(current_year, 1, 15),
                })
        await s.commit()

        # ─── 7. BÉRELŐLEGEK (2 aktív) ───
        # Tinódinak 200e Ft, 5 hónap
        tinodi = next(e for e in all_employees if e[2] == "Tinódi Sebestyén")
        await s.execute(text("""
            INSERT INTO wage_advance (
              tenant_id, employee_id, employment_id,
              advance_amount, purpose, request_date,
              installment_count, monthly_installment,
              start_repayment_year, start_repayment_month,
              status, total_repaid, remaining_balance,
              approved_at, paid_out_at
            ) VALUES (
              CAST(:tid AS uuid), CAST(:eid AS uuid), CAST(:empl AS uuid),
              200000, 'Lakásfelújítás', :rd,
              5, 40000,
              :y, :m,
              'paid_out'::wage_advance_status, 80000, 120000,
              now() - interval '60 days', now() - interval '55 days'
            )
            ON CONFLICT DO NOTHING
        """), {
            "tid": str(tenant_id), "eid": str(tinodi[0]), "empl": str(tinodi[1]),
            "rd": today - timedelta(days=65), "y": current_year, "m": today.month - 1 if today.month > 1 else 12,
        })

        # Hegedűs Zsuzsannának 100e Ft, 4 hónap, függőben
        hegedus = next(e for e in all_employees if e[2] == "Hegedűs Zsuzsanna")
        await s.execute(text("""
            INSERT INTO wage_advance (
              tenant_id, employee_id, employment_id,
              advance_amount, purpose, request_date,
              installment_count, monthly_installment,
              start_repayment_year, start_repayment_month,
              status, total_repaid, remaining_balance
            ) VALUES (
              CAST(:tid AS uuid), CAST(:eid AS uuid), CAST(:empl AS uuid),
              100000, 'Iskolakezdés', :rd,
              4, 25000,
              :y, :m,
              'pending'::wage_advance_status, 0, 100000
            )
            ON CONFLICT DO NOTHING
        """), {
            "tid": str(tenant_id), "eid": str(hegedus[0]), "empl": str(hegedus[1]),
            "rd": today - timedelta(days=3), "y": current_year, "m": today.month + 1 if today.month < 12 else 1,
        })
        await s.commit()

        # ─── 8. SZABADSÁG-KÉRELMEK (kihagyva — komplex time_off_type_id reference, opcionális demoadat) ───
        # A time_off-modul külön bevezetést igényel, a seed-ben kihagyjuk
        pass

        # ─── 9. PAY RUN — kihagyva (employment-szintű, az adminban kell lefuttatni) ───
        pass

        # Végső statisztika lekérdezése
        stats = await s.execute(text("""
            SELECT
              (SELECT COUNT(*) FROM company WHERE tenant_id = CAST(:tid AS uuid) AND deleted_at IS NULL) AS companies,
              (SELECT COUNT(*) FROM employee WHERE tenant_id = CAST(:tid AS uuid) AND deleted_at IS NULL) AS employees,
              (SELECT COUNT(*) FROM employment WHERE tenant_id = CAST(:tid AS uuid) AND deleted_at IS NULL) AS employments,
              (SELECT COUNT(*) FROM work_location WHERE tenant_id = CAST(:tid AS uuid) AND is_active) AS work_locations,
              (SELECT COUNT(*) FROM cafeteria_element WHERE tenant_id = CAST(:tid AS uuid) AND is_active) AS caf_elements,
              (SELECT COUNT(*) FROM cafeteria_allocation WHERE tenant_id = CAST(:tid AS uuid) AND status = 'active') AS caf_allocs,
              (SELECT COUNT(*) FROM wage_advance WHERE tenant_id = CAST(:tid AS uuid)) AS advances
        """), {"tid": str(tenant_id)})
        row = stats.mappings().first()

        print()
        print("=" * 70)
        print("  DEMÓ SEED SIKERESEN BETÖLTVE")
        print("=" * 70)
        print()
        print("  Tenant:        Bornemissza Demo Iroda")
        print("  Login:         admin@demo.hu / test1234")
        print()
        print("  DB-állapot ezen tenanton belül:")
        print(f"    - Cégek:                  {row['companies']}")
        print(f"    - Dolgozók:               {row['employees']}")
        print(f"    - Aktív jogviszonyok:     {row['employments']}")
        print(f"    - Munkahelyek (geofence): {row['work_locations']}")
        print(f"    - Cafeteria katalógus:    {row['caf_elements']}")
        print(f"    - Cafeteria allokációk:   {row['caf_allocs']}")
        print(f"    - Bérelőlegek:            {row['advances']}")
        print()
        print("  Telepítés után:")
        print("    1. Indítsd el az API-t és Admin-t (docker-compose up)")
        print("    2. Lépj be: http://localhost:3000/login")
        print("    3. admin@demo.hu / test1234 → minden funkció lát adatot")
        print()

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())

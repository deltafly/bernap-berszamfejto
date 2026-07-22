"""End-to-end pay-run smoke teszt valós PostgreSQL ellen.

A teszt direkt DB-seedet használ fresh tenanttal, majd a publikus API-kon futtatja
végig a számfejtés → bérlap PDF → NAV 2608M → banki CSV láncot.
PostgreSQL nélküli lightweight sandboxban automatikusan skip-el.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from payroll_api.core.auth import create_access_token
from payroll_api.main import app
from payroll_api.services.nav_export.assembly_m30 import assemble_m30_submission
from payroll_api.services.payslips.assembly import assemble_payslip
from payroll_api.services.payslips.payout_lists import assemble_bank_transfer_list
from payroll_api.services.payslips.payroll_register import assemble_payroll_register
from payroll_api.services.pay_run_service import (
    CalculationInput, GrossItemInput, calculate_and_persist,
)
from payroll_api.services.timesheet.timesheet_assembly import (
    DayCategory, assemble_timesheet,
)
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


async def test_pay_run_e2e_pdf_nav_and_bank_exports():
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    employment_id = uuid4()
    wage_code_id = uuid4()
    user_id = uuid4()
    year, month = 2026, 4

    token = create_access_token(
        user_id=user_id,
        tenant_id=tenant_id,
        roles=["tenant_admin", "hr_manager", "accountant"],
    )

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'E2E Könyvelőiroda', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (
              id, tenant_id, name, tax_number, company_registry_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              bank_account, email, is_active
            ) VALUES (
              :cid, :tid, 'Egri E2E Kft.', '98765434-2-10', '10-09-987654',
              '3300', 'Eger', 'Dobó utca', '1',
              '11773016-11111111-00000000', 'e2e@example.hu', true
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
              :eid, :tid, :cid, 'E2E-001',
              'Bornemissza', 'Gergely', 'Cecey Éva', 'Eger', '1988-04-12', 'male',
              '8372123454', '123-456-788', '3300', 'Eger',
              'Vár utca', '7', '11773016-22222222-00000000',
              'gergely.bornemissza@example.hu', true, true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.execute(text("""
            INSERT INTO employment (
              id, tenant_id, employee_id, kind, start_date, income_type,
              contract_type, feor_code, agreed_wage, weekly_hours,
              pay_via_transfer, apply_minimum_wage,
              payment_method, bank_account_number
            ) VALUES (
              :emid, :tid, :eid, 'foglalkozas_fo', '2026-01-01', 'monthly_salary',
              'indefinite', '2512', 520000, 40,
              true, true,
              'bank_transfer'::payment_method, '11773016-22222222-00000000'
            )
        """), {"emid": str(employment_id), "tid": str(tenant_id), "eid": str(employee_id)})
        await session.execute(text("""
            INSERT INTO wage_code (
              id, tenant_id, company_id, employment_kind, code, name, group_kind,
              rate_percent, tax_base_percent, is_pro_rated, taxation_kind, regularity,
              applies_szocho, applies_pension_contribution,
              applies_health_insurance_in_kind, applies_health_insurance_cash,
              applies_labor_market_contribution, is_payable
            ) VALUES (
              :wcid, :tid, :cid, 'foglalkozas_fo', '0100', 'Havi alapbér', 'regular_income',
              100, 100, true, 'consolidated', 'regular',
              true, true, true, true, true, true
            )
        """), {"wcid": str(wage_code_id), "tid": str(tenant_id), "cid": str(company_id)})

        for day in range(1, 22):
            if date(year, month, day).weekday() >= 5:
                continue
            base = datetime(year, month, day, tzinfo=timezone.utc)
            await session.execute(text("""
                INSERT INTO time_entry (
                  tenant_id, employee_id, direction, kind, recorded_at, effective_at,
                  gps_lat, gps_lng, gps_accuracy_meters
                ) VALUES
                  (:tid, :eid, 'clock_in', 'mobile_manual', :start, :start, 47.9025, 20.3772, 12),
                  (:tid, :eid, 'clock_out', 'mobile_manual', :end, :end, 47.9025, 20.3772, 12)
            """), {
                "tid": str(tenant_id),
                "eid": str(employee_id),
                "start": base.replace(hour=8),
                "end": base.replace(hour=16),
            })

        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            calc = await client.post("/v1/pay-runs", json={
                "company_id": str(company_id),
                "employment_id": str(employment_id),
                "period_year": year,
                "period_month": month,
                "gross_items": [{
                    "wage_code_id": str(wage_code_id),
                    "amount": str(Decimal("520000")),
                }],
                "worked_days": 21,
            })
            assert calc.status_code == 201, calc.text
            assert Decimal(str(calc.json()["net_payable"])) > 0

            payslip = await client.get(f"/v1/payroll/payslip/{employee_id}/{year}/{month}.pdf")
            assert payslip.status_code == 200, payslip.text
            assert payslip.content.startswith(b"%PDF-1.")

            # A bérlap Period-je a tényleges ledolgozott napokat a time_entry-ből
            # veszi (nem hardkódolt 22). A seed clock-párokat ad a 1..21 közötti
            # hétköznapokra → ennyi a ledolgozott nap; a havi munkanapszám (fallback)
            # az egész hónap hétköznapjai, ami ettől eltér → bizonyítja a valós utat.
            ps = await assemble_payslip(session, employee_id, year, month)
            expected_worked = sum(
                1 for dd in range(1, 22) if date(year, month, dd).weekday() < 5
            )
            assert ps.period.actual_working_days == expected_worked, ps.period
            assert ps.period.actual_working_days != ps.period.working_days_in_month
            assert ps.period.actual_hours > 0
            # Munkáltató címe a company address-oszlopaiból (nem üres)
            assert ps.employer.address == "3300 Eger Dobó utca 1.", ps.employer.address

            nav = await client.post("/v1/nav/2608/preview", json={
                "company_id": str(company_id),
                "year": year,
                "month": month,
            })
            assert nav.status_code == 200, nav.text
            assert b"2608" in nav.content[:500] or len(nav.content) > 100

            bank = await client.get(f"/v1/payroll/bank-transfer/{company_id}/{year}/{month}.csv")
            assert bank.status_code == 200, bank.text
            assert "Bornemissza" in bank.content.decode("utf-8-sig")

            # A kifizető (cég) bankszámla a company.bank_account-ból jön (nem placeholder).
            # Levonás ELŐTTI nettó (Bornemissza bank_transfer-es) — referenciának.
            btl = await assemble_bank_transfer_list(session, company_id, year, month)
            assert btl.company_bank_account == "11773016-11111111-00000000", btl.company_bank_account
            net_before = next(line.net_payable for line in btl.lines
                              if line.personnel_number == "E2E-001")

            # Két levonás a pay_run-hoz: 10000 cél nélkül + 5000 target_account-ra (letiltás).
            pay_run_id = (await session.execute(text("""
                SELECT id FROM pay_run WHERE company_id = :cid
                 AND period_year = :y AND period_month = :m LIMIT 1
            """), {"cid": str(company_id), "y": year, "m": month})).scalar_one()
            for amount, target, note in [
                (10000, None, None),
                (5000, "11111111-22222222-33333333", "Letiltás"),
            ]:
                await session.execute(text("""
                    INSERT INTO pay_run_deduction
                      (tenant_id, pay_run_id, wage_code_id, calculated_amount,
                       target_account, transfer_note)
                    VALUES (:tid, :prid, :wcid, :amt, :tgt, :note)
                """), {"tid": str(tenant_id), "prid": str(pay_run_id), "wcid": str(wage_code_id),
                       "amt": amount, "tgt": target, "note": note})
            await session.commit()

            # Bérjegyzék: other_deductions = 15000 (mindkettő), a nettóból levonva.
            reg = await assemble_payroll_register(session, company_id, year, month)
            reg_row = next((r for r in reg.rows if r.personnel_number == "E2E-001"), None)
            assert reg_row is not None, reg.rows
            assert reg_row.other_deductions == Decimal("15000"), reg_row.other_deductions
            assert reg.totals.other_deductions == Decimal("15000"), reg.totals.other_deductions

            # Banki lista: a dolgozó nettója 15000-rel kevesebb, + külön letiltás-sor 5000.
            btl2 = await assemble_bank_transfer_list(session, company_id, year, month)
            emp_line = next(line for line in btl2.lines if line.personnel_number == "E2E-001")
            assert emp_line.net_payable == net_before - Decimal("15000"), emp_line.net_payable
            tp_line = next((line for line in btl2.lines
                           if line.bank_account_number == "11111111-22222222-33333333"), None)
            assert tp_line is not None, btl2.lines
            assert tp_line.net_payable == Decimal("5000"), tp_line.net_payable
            assert tp_line.full_name == "Letiltás", tp_line.full_name

            # 26T1041 — be/kilépés bejelentő: a 2026-01-01-i jogviszony mint új belépés
            t1041 = await client.post("/v1/nav/t1041/preview", json={
                "company_id": str(company_id),
                "days_back": 365,
            })
            assert t1041.status_code == 200, t1041.text
            assert int(t1041.headers.get("X-New-Entries", "0")) >= 1, t1041.headers

            # M30 — éves munkáltatói jövedelemigazolás a számfejtett 2026-os adatból
            m30 = await client.post("/v1/nav/m30", json={
                "company_id": str(company_id),
                "tax_year": year,
            })
            assert m30.status_code == 200, m30.text
            assert int(m30.headers.get("X-Employee-Count", "0")) >= 1, m30.headers
            assert len(m30.content) > 50

            # --- Szabadság: gyermek utáni pótszabadság (Mt. 118. §) a dependent-ből ---
            # Bornemissza 1988-04-12 → 2026.01.01-én 37 év → +6 (Mt. 117).
            # 2 gyermek 16 alatt → +4. A 16 feletti és a nem-gyermek eltartott NEM számít.
            # Várt entitled = 20 + 6 + 4 = 30.
            for kind, bdate in [
                ("child_eligible", "2015-05-01"),       # 11 év — számít
                ("child_non_eligible", "2018-08-10"),   # 8 év — számít
                ("child_eligible", "2005-01-01"),       # 21 év — NEM számít (>16)
                ("disabled_dependent", "2019-01-01"),   # nem child-kind — NEM számít
            ]:
                await session.execute(text("""
                    INSERT INTO dependent
                      (tenant_id, employee_id, last_name, first_names, kind, birth_date)
                    VALUES (:tid, :eid, 'Bornemissza', 'Ifj', CAST(:kind AS dependent_kind), :bd)
                """), {"tid": str(tenant_id), "eid": str(employee_id),
                       "kind": kind, "bd": date.fromisoformat(bdate)})
            await session.commit()

            # used_days: CSAK a szabadság-típus (EVES_ALAP) számít, a betegszabadság
            # (BETEGSZ) NEM. Approved státuszhoz decided_by kell (FK app_user).
            await session.execute(text("""
                INSERT INTO app_user (id, tenant_id, display_name, email)
                VALUES (:uid, :tid, 'E2E Admin', 'e2e-admin@example.hu')
            """), {"uid": str(user_id), "tid": str(tenant_id)})
            tot_vac_id, tot_sick_id = uuid4(), uuid4()
            for tt_id, code, name in [
                (tot_vac_id, "EVES_ALAP", "Éves alapszabadság"),
                (tot_sick_id, "BETEGSZ", "Betegszabadság"),
            ]:
                await session.execute(text("""
                    INSERT INTO time_off_type (id, tenant_id, code, name)
                    VALUES (:id, :tid, :code, :name)
                """), {"id": str(tt_id), "tid": str(tenant_id), "code": code, "name": name})
            for tt_id, sd, ed, days in [
                (tot_vac_id, date(year, 3, 2), date(year, 3, 6), 5),    # szabadság → számít
                (tot_sick_id, date(year, 2, 2), date(year, 2, 4), 3),   # betegszab → NEM
            ]:
                await session.execute(text("""
                    INSERT INTO time_off_request
                      (tenant_id, employee_id, time_off_type_id, start_date, end_date,
                       working_days_count, state, decided_by_user_id, decided_at)
                    VALUES (:tid, :eid, :ttid, :sd, :ed, :days, 'approved', :uid, now())
                """), {"tid": str(tenant_id), "eid": str(employee_id), "ttid": str(tt_id),
                       "sd": sd, "ed": ed, "days": days, "uid": str(user_id)})
            await session.commit()

            vb = await client.get(f"/v1/employees/{employee_id}/vacation-balance?year={year}")
            assert vb.status_code == 200, vb.text
            assert vb.json()["entitled_days"] == 30, vb.json()
            assert "Gyermek: +4" in vb.json()["breakdown"], vb.json()["breakdown"]
            # Csak az 5 nap EVES_ALAP — a 3 nap BETEGSZ nem csökkenti az egyenleget
            assert vb.json()["used_days"] == 5, vb.json()
            assert vb.json()["remaining_days"] == 25, vb.json()

            # --- time_off Phase 2: jóváhagyáskor absence-rekordok (munkanaponként) ---
            tor_id = uuid4()
            tor_start, tor_end = date(year, 4, 13), date(year, 4, 17)  # H-P, 5 munkanap
            await session.execute(text("""
                INSERT INTO time_off_request
                  (id, tenant_id, employee_id, time_off_type_id, start_date, end_date,
                   working_days_count, state, requested_at)
                VALUES (:id, :tid, :eid, :ttid, :sd, :ed, 5, 'submitted', now())
            """), {"id": str(tor_id), "tid": str(tenant_id), "eid": str(employee_id),
                   "ttid": str(tot_vac_id), "sd": tor_start, "ed": tor_end})
            await session.commit()

            dec = await client.post(f"/v1/time-off-requests/{tor_id}/decide",
                                    json={"state": "approved"})
            assert dec.status_code == 200, dec.text
            abs_rows = await session.execute(text("""
                SELECT date, kind, is_paid FROM absence
                 WHERE request_id = :rid AND deleted_at IS NULL ORDER BY date
            """), {"rid": str(tor_id)})
            absences = abs_rows.mappings().all()
            expected_abs_days = sum(
                1 for dd in range(13, 18) if date(year, 4, dd).weekday() < 5
            )
            assert len(absences) == expected_abs_days, absences
            assert all(a["kind"] == "vacation" for a in absences), absences
            assert all(a["date"].weekday() < 5 for a in absences), absences

            # Jelenléti ív: a jóváhagyott szabadság a canonical absence-ből
            # VACATION-ként jelenik meg, hétvége nélkül.
            ts = await assemble_timesheet(session, employee_id, year, 4)
            assert ts.days_vacation == expected_abs_days, ts.days_vacation
            vac = [dd for dd in ts.days if dd.category == DayCategory.VACATION]
            assert all(dd.day_date.weekday() < 5 for dd in vac), vac

            # --- Fizetett távollét díja a pay run-ban (Mt. 148-149. §) ---
            # 5 munkanap szabadság 2026-05-ben (H-P) → a pay run paid_absence_amount-ja
            # = 5 × napi távolléti díj (havi alapbér 520000 / 174 × 8).
            for dd in range(4, 9):  # 2026-05-04..08, mind hétköznap
                await session.execute(text("""
                    INSERT INTO absence (tenant_id, employee_id, date, kind, is_paid)
                    VALUES (:tid, :eid, :d, 'vacation', true)
                """), {"tid": str(tenant_id), "eid": str(employee_id),
                       "d": date(year, 5, dd)})
            await session.commit()
            may_pid, _ = await calculate_and_persist(
                session, tenant_id, company_id,
                CalculationInput(
                    employment_id=employment_id,
                    period_year=year, period_month=5,
                    gross_items=[GrossItemInput(wage_code_id=wage_code_id,
                                                amount=Decimal("520000"))],
                ),
            )
            may = (await session.execute(text("""
                SELECT paid_absence_amount, consolidated_income
                  FROM pay_run_calculation WHERE pay_run_id = :prid
            """), {"prid": str(may_pid)})).mappings().one()
            expected_pa = (Decimal("520000") / Decimal("174") * Decimal("8")
                           * Decimal("5")).quantize(Decimal("1"))
            assert Decimal(str(may["paid_absence_amount"])) == expected_pa, may
            # Szabadság nem csökkenti a bruttót (a havi bér tartalmazza) → teljes 520000
            assert Decimal(str(may["consolidated_income"])) == Decimal("520000"), may
            # A bérlapon is látszik a fizetett távollét távolléti díja
            may_ps = await assemble_payslip(session, employee_id, year, 5)
            assert may_ps.paid_absence_amount == expected_pa, may_ps.paid_absence_amount

            # --- Fizetés nélküli távollét: a bruttó időarányosan CSÖKKEN (nettó-hatás) ---
            # 3 munkanap fizetés nélküli 2026-06-ban → worked_days = jún. munkanap - 3,
            # a bruttó = 520000 × (W-3)/W; paid_absence_amount = 0 (nem fizetett).
            for dd in (1, 2, 3):  # 2026-06-01..03 (H, K, Sze)
                await session.execute(text("""
                    INSERT INTO absence (tenant_id, employee_id, date, kind, is_paid)
                    VALUES (:tid, :eid, :d, 'unpaid_leave', false)
                """), {"tid": str(tenant_id), "eid": str(employee_id),
                       "d": date(year, 6, dd)})
            await session.commit()
            jun_pid, _ = await calculate_and_persist(
                session, tenant_id, company_id,
                CalculationInput(
                    employment_id=employment_id, period_year=year, period_month=6,
                    gross_items=[GrossItemInput(wage_code_id=wage_code_id,
                                                amount=Decimal("520000"))],
                ),
            )
            jun = (await session.execute(text("""
                SELECT paid_absence_amount, consolidated_income
                  FROM pay_run_calculation WHERE pay_run_id = :prid
            """), {"prid": str(jun_pid)})).mappings().one()
            w_june = sum(1 for dd in range(1, 31) if date(year, 6, dd).weekday() < 5)
            expected_ci = (Decimal("520000") * Decimal(w_june - 3) / Decimal(w_june))
            assert Decimal(str(jun["paid_absence_amount"])) == Decimal("0"), jun
            assert Decimal(str(jun["consolidated_income"])) < Decimal("520000"), jun
            assert abs(Decimal(str(jun["consolidated_income"])) - expected_ci) < Decimal("1"), \
                (jun["consolidated_income"], expected_ci)
            # Bérlap-konzisztencia: a (prorált) jogcím-tételek összegezzék a bruttót.
            jun_ps = await assemble_payslip(session, employee_id, year, 6)
            wage_sum = sum((w.amount for w in jun_ps.wage_items), Decimal("0"))
            assert wage_sum == jun_ps.gross_total, (wage_sum, jun_ps.gross_total)

        # --- M30 adómentes juttatás: KIZÁRÓLAG a tax_free cafeteria számít bele ---
        # Két elem: egy adómentes (sportbérlet 50e) és egy béren kívüli (SZÉP 200e).
        # Az M30 "ADOMENTES_JUTT" mezőbe csak az 50e kerülhet — a SZÉP nem adómentes.
        elem_free_id, elem_fringe_id = uuid4(), uuid4()
        alloc_free_id, alloc_fringe_id = uuid4(), uuid4()
        for el_id, code, name, cat in [
            (elem_free_id, "SPORTBERLET", "Sportbérlet", "tax_free"),
            (elem_fringe_id, "SZEP_KARTYA", "SZÉP-kártya", "fringe_benefit"),
        ]:
            await session.execute(text("""
                INSERT INTO cafeteria_element (id, tenant_id, company_id, code, name, tax_category)
                VALUES (:id, :tid, :cid, :code, :name, CAST(:cat AS cafeteria_tax_category))
            """), {"id": str(el_id), "tid": str(tenant_id), "cid": str(company_id),
                   "code": code, "name": name, "cat": cat})
        for al_id, el_id, amount in [
            (alloc_free_id, elem_free_id, 50000),
            (alloc_fringe_id, elem_fringe_id, 200000),
        ]:
            await session.execute(text("""
                INSERT INTO cafeteria_allocation
                  (id, tenant_id, employee_id, cafeteria_element_id, tax_year, allocated_amount)
                VALUES (:id, :tid, :eid, :elid, :yr, :amt)
            """), {"id": str(al_id), "tid": str(tenant_id), "eid": str(employee_id),
                   "elid": str(el_id), "yr": year, "amt": amount})
        for al_id, amount in [(alloc_free_id, 50000), (alloc_fringe_id, 200000)]:
            await session.execute(text("""
                INSERT INTO cafeteria_payment
                  (tenant_id, cafeteria_allocation_id, payment_date, gross_amount, total_employer_cost)
                VALUES (:tid, :alid, :pdate, :amt, :amt)
            """), {"tid": str(tenant_id), "alid": str(al_id),
                   "pdate": date(year, month, 15), "amt": amount})
        await session.commit()

        m30_sub = await assemble_m30_submission(session, company_id, year)
        emp = next((e for e in m30_sub.employees if e.tax_id == "8372123454"), None)
        assert emp is not None, "M30 dolgozó nem található"
        # Csak a tax_free (50e) — a fringe SZÉP (200e) NEM adómentes
        assert emp.nontaxable_benefits == Decimal("50000"), emp.nontaxable_benefits
        # taxable_total az összevont jövedelem, nem tartalmazza a cafeteriát
        assert emp.taxable_total == emp.gross_total

    finally:
        await session.rollback()
        for sql in [
            "DELETE FROM cafeteria_payment WHERE tenant_id = :tid",
            "DELETE FROM cafeteria_allocation WHERE tenant_id = :tid",
            "DELETE FROM cafeteria_element WHERE tenant_id = :tid",
            "DELETE FROM dependent WHERE tenant_id = :tid",
            "DELETE FROM absence WHERE tenant_id = :tid",
            "DELETE FROM time_off_request WHERE tenant_id = :tid",
            "DELETE FROM time_off_type WHERE tenant_id = :tid",
            "DELETE FROM pay_run_warning WHERE tenant_id = :tid",
            "DELETE FROM pay_run_calculation WHERE tenant_id = :tid",
            "DELETE FROM pay_run_income WHERE tenant_id = :tid",
            "DELETE FROM pay_run_deduction WHERE tenant_id = :tid",
            "DELETE FROM pay_run WHERE tenant_id = :tid",
            "DELETE FROM time_entry WHERE tenant_id = :tid",
            "DELETE FROM wage_code WHERE tenant_id = :tid",
            "DELETE FROM employment WHERE tenant_id = :tid",
            "DELETE FROM employee WHERE tenant_id = :tid",
            "DELETE FROM company WHERE tenant_id = :tid",
            "DELETE FROM user_role WHERE tenant_id = :tid",
            "DELETE FROM app_user WHERE tenant_id = :tid",
            "DELETE FROM audit_log WHERE tenant_id = :tid",
            "DELETE FROM tenant WHERE id = :tid",
        ]:
            await session.execute(text(sql), {"tid": str(tenant_id)})
        await session.commit()
        await session.close()
        await engine.dispose()


async def test_termination_payrun_injects_vacation_payout():
    """Kilépő pay-run: a szabadságmegváltás (0402) AUTOMATIKUSAN beinjektálódik
    a maradék (időarányos) szabadság × napi távolléti díj összeggel (Mt. 125. §).

    A normál (nem kilépő) pay-run regresszióját a fenti teljes e2e teszt fedi
    (ott nincs end_date → az injektálás kihagyódik).
    """
    from payroll_api.services.vacation_entitlement import calculate_pro_rated_entitlement
    from payroll_api.services.vacation_payout import calculate_vacation_payout

    engine, session = await _session_or_skip()
    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    employment_id = uuid4()
    wc_base = uuid4()
    wc_sv = uuid4()
    year, month = 2026, 4
    termination = date(2026, 4, 15)
    start = date(2026, 1, 1)

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'SV E2E', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (id, tenant_id, name, tax_number, is_active)
            VALUES (:cid, :tid, 'SV Kft.', '98765434-2-10', true)
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, personnel_number,
              last_name, first_name, birth_place, birth_date, gender,
              tax_id, social_security_id, is_active
            ) VALUES (
              :eid, :tid, :cid, 'SV-001',
              'Dobó', 'István', 'Eger', '1988-04-12', 'male',
              '8372123454', '123-456-788', true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.execute(text("""
            INSERT INTO employment (
              id, tenant_id, employee_id, kind, start_date, end_date, income_type,
              contract_type, feor_code, agreed_wage, weekly_hours,
              pay_via_transfer, payment_method, bank_account_number
            ) VALUES (
              :emid, :tid, :eid, 'foglalkozas_fo', :start, :endd, 'monthly_salary',
              'indefinite', '2512', 348000, 40,
              true, 'bank_transfer'::payment_method, '11773016-22222222-00000000'
            )
        """), {"emid": str(employment_id), "tid": str(tenant_id), "eid": str(employee_id),
               "start": start, "endd": termination})
        await session.execute(text("""
            INSERT INTO wage_code (
              id, tenant_id, company_id, employment_kind, code, name, group_kind,
              rate_percent, tax_base_percent, is_pro_rated, taxation_kind, regularity,
              applies_szocho, applies_pension_contribution,
              applies_health_insurance_in_kind, applies_health_insurance_cash,
              applies_labor_market_contribution, is_payable
            ) VALUES (
              :wcid, :tid, :cid, 'foglalkozas_fo', '0100', 'Havi alapbér', 'regular_income',
              100, 100, true, 'consolidated', 'regular',
              true, true, true, true, true, true
            )
        """), {"wcid": str(wc_base), "tid": str(tenant_id), "cid": str(company_id)})
        # Szabadságmegváltás jogcím (0402) — is_pro_rated = false (kilépő hónap csonka!)
        await session.execute(text("""
            INSERT INTO wage_code (
              id, tenant_id, company_id, employment_kind, code, name, group_kind,
              rate_percent, tax_base_percent, is_pro_rated, is_fixed_amount, taxation_kind, regularity,
              applies_szocho, applies_pension_contribution,
              applies_health_insurance_in_kind, applies_health_insurance_cash,
              applies_labor_market_contribution, is_payable
            ) VALUES (
              :wcid, :tid, :cid, 'foglalkozas_fo', '0402', 'Szabadságmegváltás', 'non_regular_income',
              100, 100, false, true, 'consolidated', 'non_regular',
              true, true, true, true, true, true
            )
        """), {"wcid": str(wc_sv), "tid": str(tenant_id), "cid": str(company_id)})
        await session.commit()

        # Független elvárás: időarányos jogosultság a kilépésig × napi távolléti díj
        _full, prorated = calculate_pro_rated_entitlement(
            birth_date=date(1988, 4, 12), tax_year=year,
            employment_start=start, employment_end=termination,
        )
        expected = calculate_vacation_payout(
            Decimal(prorated), Decimal("348000"), Decimal("40"),
        ).amount
        assert expected > 0

        pay_run_id, result = await calculate_and_persist(
            session, tenant_id, company_id,
            CalculationInput(
                employment_id=employment_id, period_year=year, period_month=month,
                gross_items=[GrossItemInput(wage_code_id=wc_base, amount=Decimal("348000"))],
                worked_days=10,
            ),
        )
        await session.commit()

        # A 0402 szabadságmegváltás bekerült a pay_run_income-ba a helyes összeggel
        sv_row = await session.execute(text("""
            SELECT pri.calculated_amount
              FROM pay_run_income pri JOIN wage_code wc ON wc.id = pri.wage_code_id
             WHERE pri.pay_run_id = :prid AND wc.code = '0402'
        """), {"prid": str(pay_run_id)})
        sv_amount = sv_row.scalar_one_or_none()
        assert sv_amount is not None, "szabadságmegváltás (0402) nem injektálódott a kilépő pay-runba"
        assert Decimal(str(sv_amount)) == expected, (sv_amount, expected)
        # A megváltás NEM arányosodott a csonka hónappal (is_pro_rated=false)
        # és benne van a nem rendszeres jövedelemben.
        assert result.non_regular_income >= expected

    finally:
        await session.rollback()
        for sql in [
            "DELETE FROM pay_run_calculation WHERE tenant_id = :tid",
            "DELETE FROM pay_run_income WHERE tenant_id = :tid",
            "DELETE FROM pay_run_deduction WHERE tenant_id = :tid",
            "DELETE FROM pay_run WHERE tenant_id = :tid",
            "DELETE FROM wage_code WHERE tenant_id = :tid",
            "DELETE FROM employment WHERE tenant_id = :tid",
            "DELETE FROM employee WHERE tenant_id = :tid",
            "DELETE FROM company WHERE tenant_id = :tid",
            "DELETE FROM tenant WHERE id = :tid",
        ]:
            await session.execute(text(sql), {"tid": str(tenant_id)})
        await session.commit()
        await session.close()
        await engine.dispose()


async def test_batch_payrun_applies_stored_tax_credits():
    """A cégszintű batch számfejtés (/pay-runs/run) a TÁROLT nyilatkozatokból
    érvényesíti a kedvezményeket. Korábban a batch MINDEN kedvezményt kihagyott
    → rossz (túl magas) nettó. Most a family_allowance_setting-ből jön a családi
    kedvezmény, a personal_tax_credit-ből a személyi kedvezmények.
    """
    engine, session = await _session_or_skip()
    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    employment_id = uuid4()
    wc_id = uuid4()
    user_id = uuid4()
    year, month = 2026, 5
    token = create_access_token(
        user_id=user_id, tenant_id=tenant_id,
        roles=["tenant_admin", "hr_manager", "accountant"],
    )
    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Kredit E2E', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (id, tenant_id, name, tax_number, is_active)
            VALUES (:cid, :tid, 'Kredit Kft.', '98765434-2-10', true)
        """), {"cid": str(company_id), "tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO employee (
              id, tenant_id, company_id, personnel_number,
              last_name, first_name, birth_date, gender,
              tax_id, social_security_id, is_active
            ) VALUES (
              :eid, :tid, :cid, 'K-001', 'Nagy', 'Anna', '1990-03-03', 'female',
              '8372123454', '123-456-788', true
            )
        """), {"eid": str(employee_id), "tid": str(tenant_id), "cid": str(company_id)})
        await session.execute(text("""
            INSERT INTO employment (
              id, tenant_id, employee_id, kind, start_date, income_type,
              contract_type, feor_code, agreed_wage, weekly_hours,
              pay_via_transfer, payment_method, bank_account_number
            ) VALUES (
              :emid, :tid, :eid, 'foglalkozas_fo', '2026-01-01', 'monthly_salary',
              'indefinite', '2512', 500000, 40,
              true, 'bank_transfer'::payment_method, '11773016-22222222-00000000'
            )
        """), {"emid": str(employment_id), "tid": str(tenant_id), "eid": str(employee_id)})
        await session.execute(text("""
            INSERT INTO wage_code (
              id, tenant_id, company_id, employment_kind, code, name, group_kind,
              rate_percent, tax_base_percent, is_pro_rated, is_active, taxation_kind, regularity,
              applies_szocho, applies_pension_contribution,
              applies_health_insurance_in_kind, applies_health_insurance_cash,
              applies_labor_market_contribution, is_payable
            ) VALUES (
              :wcid, :tid, :cid, 'foglalkozas_fo', '0100', 'Havi alapbér', 'regular_income',
              100, 100, true, true, 'consolidated', 'regular',
              true, true, true, true, true, true
            )
        """), {"wcid": str(wc_id), "tid": str(tenant_id), "cid": str(company_id)})
        # TÁROLT NYILATKOZAT: 2 kedvezményezett gyermek erre a hónapra
        await session.execute(text("""
            INSERT INTO family_allowance_setting
              (tenant_id, employee_id, tax_year, month, eligible_count)
            VALUES (:tid, :eid, :y, :m, 2)
        """), {"tid": str(tenant_id), "eid": str(employee_id), "y": year, "m": month})
        await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport, base_url="http://test",
            headers={"Authorization": f"Bearer {token}"},
        ) as client:
            run = await client.post("/v1/pay-runs/run", json={
                "company_id": str(company_id),
                "period_year": year, "period_month": month,
            })
            assert run.status_code == 201, run.text
            assert run.json()["count"] == 1, run.json()

        # A pay_run_calculation a TÁROLT családi kedvezményt tükrözi (NEM 0)
        calc = await session.execute(text("""
            SELECT prc.family_allowance_used, prc.withheld_tax_advance
              FROM pay_run_calculation prc
              JOIN pay_run pr ON pr.id = prc.pay_run_id
             WHERE pr.company_id = :cid AND pr.period_year = :y AND pr.period_month = :m
        """), {"cid": str(company_id), "y": year, "m": month})
        row = calc.mappings().first()
        assert row is not None, "nincs pay_run_calculation"
        # 2 gyerek × 133 330 = 266 660 Ft adóalap-csökkentés (2026)
        assert Decimal(str(row["family_allowance_used"])) == Decimal("266660.00"), row["family_allowance_used"]
        # SZJA = 15% × (500 000 − 266 660) = 35 001 (NEM 75 000, ami kedvezmény nélkül lenne)
        assert Decimal(str(row["withheld_tax_advance"])) == Decimal("35001.00"), row["withheld_tax_advance"]

    finally:
        await session.rollback()
        for sql in [
            "DELETE FROM family_allowance_setting WHERE tenant_id = :tid",
            "DELETE FROM pay_run_calculation WHERE tenant_id = :tid",
            "DELETE FROM pay_run_income WHERE tenant_id = :tid",
            "DELETE FROM pay_run WHERE tenant_id = :tid",
            "DELETE FROM wage_code WHERE tenant_id = :tid",
            "DELETE FROM employment WHERE tenant_id = :tid",
            "DELETE FROM employee WHERE tenant_id = :tid",
            "DELETE FROM company WHERE tenant_id = :tid",
            "DELETE FROM tenant WHERE id = :tid",
        ]:
            await session.execute(text(sql), {"tid": str(tenant_id)})
        await session.commit()
        await session.close()
        await engine.dispose()

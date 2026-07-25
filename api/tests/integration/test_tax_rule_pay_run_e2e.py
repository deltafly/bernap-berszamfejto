"""Fázis-1 integrációs teszt: adatvezérelt tax_rule extra adónem end-to-end.

Valós PostgreSQL ellen: seed + egy `tax_rule` "különadó 2%" a tenanthoz, majd
`calculate_and_persist`. A motor-eredmény (`result`, PRE-levy) a baseline; a
PERSISTÁLT nettónak pontosan a levyvel kevesebbnek kell lennie, a levonásnak
annyival többnek. Ha a szabály nem érvényes/nincs → a meglévő test_pay_run_e2e
bizonyítja a változatlanságot (extra_rules == [] → no-op).
PG nélküli sandboxban skip-el.
"""
from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from payroll_api.services.pay_run_service import (
    CalculationInput, GrossItemInput, Q2, calculate_and_persist,
)
from tests.conftest import TEST_DB_URL

pytestmark = pytest.mark.asyncio


async def _session_or_skip():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    session = Session()
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover
        await session.close()
        await engine.dispose()
        pytest.skip(f"PostgreSQL tesztadatbázis nem elérhető: {exc}")
    return engine, session


async def test_tax_rule_additive_levy_reduces_persisted_net():
    engine, session = await _session_or_skip()

    tenant_id = uuid4()
    company_id = uuid4()
    employee_id = uuid4()
    employment_id = uuid4()
    wage_code_id = uuid4()
    year, month = 2026, 5

    try:
        await session.execute(text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:tid, 'Tax-Rule E2E Kft.', 'accounting_office', 'pro', 50)
        """), {"tid": str(tenant_id)})
        await session.execute(text("""
            INSERT INTO company (
              id, tenant_id, name, tax_number, company_registry_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              bank_account, email, is_active
            ) VALUES (
              :cid, :tid, 'Tax-Rule E2E Kft.', '98765434-2-10', '10-09-987654',
              '1011', 'Budapest', 'Fő utca', '1',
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
              :eid, :tid, :cid, 'TR-001',
              'Balogh', 'Anna', 'Kiss Mária', 'Budapest', '1990-03-15', 'female',
              '8372123454', '123-456-788', '1011', 'Budapest',
              'Vár utca', '7', '11773016-22222222-00000000',
              'anna.balogh@example.hu', true, true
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
              'indefinite', '2512', 500000, 40,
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

        # A tenanthoz egy adatvezérelt "különadó 2%" szabály (az összevont adóalapra),
        # employment_kind-feltétellel — ez bizonyítja a hook meta-átadását is
        # (a jogviszony foglalkozas_fo, tehát illeszkedik).
        await session.execute(text("""
            INSERT INTO tax_rule (
              tenant_id, code, name, category, valid_from, base_selector,
              rate_kind, rate_value, conditions, order_index, output_name, affects
            ) VALUES (
              :tid, 'KULONADO_2PCT', 'Különadó 2%', 'tax', '2026-01-01',
              'consolidated_tax_base', 'flat_percent', 2,
              '{"employment_kind": "foglalkozas_fo"}'::jsonb, 90, 'kulonado', 'net'
            )
        """), {"tid": str(tenant_id)})
        await session.commit()

        pay_run_id, result = await calculate_and_persist(
            session, tenant_id, company_id,
            CalculationInput(
                employment_id=employment_id,
                period_year=year, period_month=month,
                gross_items=[GrossItemInput(wage_code_id=wage_code_id,
                                            amount=Decimal("500000"))],
            ),
        )
        await session.commit()

        # A levy = 2% az összevont adóalapra (a motor-eredményből).
        levy = Q2(result.consolidated_tax_base * Decimal("0.02"))
        assert levy > 0

        row = (await session.execute(text("""
            SELECT net_payable, total_deductions
              FROM pay_run_calculation WHERE pay_run_id = :p
        """), {"p": str(pay_run_id)})).mappings().first()

        # A PERSISTÁLT nettó pontosan a levyvel kevesebb a motor pre-levy nettójánál,
        # a levonás pedig a levyvel több. (A `result` a PRE-levy motor-eredmény.)
        assert Q2(Decimal(str(row["net_payable"]))) == Q2(result.net_payable - levy)
        assert Q2(Decimal(str(row["total_deductions"]))) == Q2(result.total_deductions + levy)

    finally:
        await session.rollback()
        for sql in [
            "DELETE FROM pay_run_calculation WHERE tenant_id = :tid",
            "DELETE FROM pay_run_income WHERE tenant_id = :tid",
            "DELETE FROM pay_run WHERE tenant_id = :tid",
            "DELETE FROM tax_rule WHERE tenant_id = :tid",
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

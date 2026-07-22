"""Bérlap-összeállító szolgáltatás tesztjei.

Ezek élesben hívják a DB-t — a conftest.py rendelkezik a session-fixture-rel.
"""
import pytest
from sqlalchemy import text
from uuid import UUID

from payroll_api.services.payslips.assembly import (
    assemble_payslip, PayslipNotFound, _employment_kind_hu,
)


class TestEmploymentKindMapping:
    def test_known_value_to_hungarian(self):
        assert _employment_kind_hu("foglalkozas_fo") == "Munkaviszony (főállás)"
        assert _employment_kind_hu("megbizas") == "Megbízási jogviszony"
        assert _employment_kind_hu("tartos_megbizas") == "Tartós megbízási jogviszony"

    def test_unknown_value_falls_back_with_underscore_replacement(self):
        # Ha új enum-érték, ami a mappingben nincs, ne dobjon ki, csak
        # underscore-csere
        assert _employment_kind_hu("uj_jogviszony") == "uj jogviszony"

    def test_none_returns_empty(self):
        assert _employment_kind_hu(None) == ""
        assert _employment_kind_hu("") == ""


@pytest.mark.asyncio
async def test_payslip_not_found_raises(db_session):
    """Nem létező hónapra PayslipNotFound jön — sosem fake adat."""
    # Az employee létezik, de 2099.07-re nincs pay_run
    row = await db_session.execute(
        text("SELECT id, tenant_id FROM employee LIMIT 1")
    )
    rec = row.mappings().first()
    if not rec:
        pytest.skip("Üres employee tábla")

    await db_session.execute(
        text(f"SET LOCAL app.tenant_id = '{rec['tenant_id']}'")
    )

    with pytest.raises(PayslipNotFound) as exc_info:
        await assemble_payslip(db_session, rec["id"], 2099, 7)

    assert "2099" in str(exc_info.value)
    assert exc_info.value.year == 2099
    assert exc_info.value.month == 7


@pytest.mark.asyncio
async def test_assemble_payslip_real_data(db_session):
    """Teljes flow: meglévő pay_run snapshot → Payslip dataclass."""
    row = await db_session.execute(text("""
        SELECT e.id, e.tenant_id
          FROM employee e
          JOIN employment em ON em.employee_id = e.id
          JOIN pay_run pr ON pr.employment_id = em.id
         WHERE pr.period_year = 2026 AND pr.period_month = 1
         LIMIT 1
    """))
    rec = row.mappings().first()
    if not rec:
        pytest.skip("Nincs 2026.01-es pay_run a teszt DB-ben")

    await db_session.execute(
        text(f"SET LOCAL app.tenant_id = '{rec['tenant_id']}'")
    )

    payslip = await assemble_payslip(db_session, rec["id"], 2026, 1)

    # Kötelező mezők DB-ből
    assert payslip.employer.name, "Cégnév nem lehet üres"
    assert payslip.employee.full_name, "Dolgozó-név nem lehet üres"
    assert payslip.gross_total > 0, "Bruttónak pozitívnak kell lenni"
    assert payslip.net_payable > 0, "Nettónak pozitívnak kell lenni"
    assert len(payslip.wage_items) > 0, "Legalább 1 jogcím-tétel kell"

    # Adóalap = bruttó - kedvezmény
    if payslip.credits:
        applied_total = sum((c.applied_amount for c in payslip.credits), payslip.tax_base * 0)
        # Ha van kedvezmény, az adóalap < bruttó
        assert payslip.tax_base < payslip.gross_total

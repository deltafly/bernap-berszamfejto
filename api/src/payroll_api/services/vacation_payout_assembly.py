"""Szabadságmegváltás DB-rétege (Mt. 125. §).

A pure `vacation_payout.calculate_vacation_payout` köré gyűjti a DB-ből a
maradék szabadságnapokhoz szükséges adatokat: az időarányos jogosultságot a
kilépésig (`vacation_entitlement.calculate_pro_rated_entitlement`) és a már
kivett (szabadság-típusú) napokat. Ezt használja a `/vacation-payout` endpoint
és a `pay_run_service` automatikus kilépő-injektálása is (DRY).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .vacation_entitlement import calculate_pro_rated_entitlement
from .vacation_payout import VacationPayout, calculate_vacation_payout


# A szabadságmegváltás jogcím-kódja (sql/030_szabadsagmegvaltas_wage_code.sql).
SZABADSAGMEGVALTAS_WAGE_CODE = "0402"


@dataclass
class VacationPayoutResult:
    """A szabadságmegváltás DB-számolás eredménye."""
    payout: VacationPayout
    pro_rated_entitled_days: int   # időarányos jogosultság a kilépésig
    used_days: Decimal             # már kivett szabadság a kilépés évében


async def assemble_vacation_payout(
    session: AsyncSession,
    employee_id: UUID,
    termination_date: date,
    employment_start: date,
    monthly_base_wage: Decimal,
    weekly_hours: Decimal,
) -> VacationPayoutResult | None:
    """A kilépéskori szabadságmegváltás kiszámítása a DB-ből.

    Visszaad: VacationPayoutResult, vagy None ha a dolgozónak nincs születési
    dátuma (a jogosultság nem számítható).
    """
    birth_row = await session.execute(text("""
        SELECT birth_date FROM employee WHERE id = :eid
    """), {"eid": str(employee_id)})
    birth_date = birth_row.scalar_one_or_none()
    if not birth_date:
        return None

    tax_year = termination_date.year

    # Gyermek utáni pótszabadság (Mt. 118. §) — a 16-év-alatti szűrés a service-ben.
    child_rows = await session.execute(text("""
        SELECT birth_date FROM dependent
         WHERE employee_id = :eid
           AND deleted_at IS NULL
           AND kind IN ('child_eligible', 'child_non_eligible')
           AND birth_date IS NOT NULL
    """), {"eid": str(employee_id)})
    children = [r[0] for r in child_rows.all()]

    _full, pro_rated_days = calculate_pro_rated_entitlement(
        birth_date=birth_date,
        tax_year=tax_year,
        employment_start=employment_start,
        employment_end=termination_date,
        children=children,
        is_single_parent=False,
        is_disabled=False,
    )

    # Kivett szabadság a kilépés évében — CSAK szabadság-típus (EVES_ALAP + POT_*).
    used_row = await session.execute(text("""
        SELECT COALESCE(SUM(tr.working_days_count), 0) AS used
          FROM time_off_request tr
          JOIN time_off_type tot ON tot.id = tr.time_off_type_id
         WHERE tr.employee_id = :eid
           AND tr.state = 'approved'
           AND tr.start_date <= :yend
           AND tr.end_date >= :ystart
           AND (tot.code = 'EVES_ALAP' OR tot.code LIKE 'POT%')
    """), {"eid": str(employee_id), "yend": date(tax_year, 12, 31), "ystart": date(tax_year, 1, 1)})
    used_days = Decimal(str(used_row.scalar() or 0))

    remaining = Decimal(pro_rated_days) - used_days
    payout = calculate_vacation_payout(
        remaining_days=remaining,
        monthly_base_wage=monthly_base_wage,
        weekly_hours=weekly_hours,
    )
    return VacationPayoutResult(
        payout=payout,
        pro_rated_entitled_days=pro_rated_days,
        used_days=used_days,
    )

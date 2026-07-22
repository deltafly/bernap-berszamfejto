"""Havi cockpit — könyvelőirodai vezérlőpult.

Egyetlen hónapra, egyetlen tenant-on belül minden cégről:
  - dolgozó-szám
  - jelenléti adatok megléte
  - hiányzó bankszámlák
  - cafeteria-allokáció
  - pay run státusza
  - bérlap-PDF-ek készsége
  - banki lista letöltött-e
  - NAV-export elkészült-e
"""
from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID
from calendar import monthrange

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload

router = APIRouter(prefix="/v1/cockpit", tags=["cockpit"])


class CompanyMonthStatus(BaseModel):
    company_id: UUID
    company_name: str
    company_tax_number: str

    # Dolgozók
    employee_count: int
    employees_with_bank: int
    employees_without_bank: int

    # Jelenléti adatok
    workdays_in_month: int
    time_entries_present: int      # ahány nap jelenléti adat van valakire
    time_entries_missing_days: int  # hiány

    # Cafeteria
    cafeteria_allocations_count: int

    # Pay run
    pay_run_state: Optional[str]  # NULL ha nincs még pay run ehhez a hónaphoz
    pay_runs_total: int
    pay_runs_calculated: int
    pay_runs_finalized: int

    # PDF + Export
    has_payslips: bool
    has_bank_transfer: bool
    has_nav_export: bool

    # Összesítő státusz
    overall_status: str  # 'incomplete' / 'in_progress' / 'ready_to_close' / 'closed'


class MonthlyCockpitResponse(BaseModel):
    tenant_id: UUID
    tenant_name: str
    year: int
    month: int
    label_hu: str  # pl. "2026. január"
    workdays_in_month: int

    total_companies: int
    companies_closed: int
    companies_in_progress: int
    companies_incomplete: int

    companies: list[CompanyMonthStatus]


HU_MONTHS = [
    "", "január", "február", "március", "április", "május", "június",
    "július", "augusztus", "szeptember", "október", "november", "december",
]


def _count_workdays(year: int, month: int) -> int:
    """Munkanapok száma (hétfő-péntek), ünnepnap nélkül.

    Egyszerű közelítés. A pontos magyar ünnepnap-lista a wage_premiums modulban.
    """
    from payroll_api.services.wage_premiums import HUNGARIAN_HOLIDAYS_2026
    from datetime import date
    days_in_month = monthrange(year, month)[1]
    count = 0
    for day in range(1, days_in_month + 1):
        d = date(year, month, day)
        if d.weekday() < 5 and d not in HUNGARIAN_HOLIDAYS_2026:
            count += 1
    return count


@router.get("/{year}/{month}", response_model=MonthlyCockpitResponse)
async def get_monthly_cockpit(
    year: int,
    month: int,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant", "hr_manager"))],
):
    """Havi cockpit-státusz minden céghez.

    A tenant összes cégének (deleted_at IS NULL és is_active=true) a havi
    aggregált státuszát adja vissza.
    """
    from fastapi import HTTPException, status
    if month < 1 or month > 12:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Érvénytelen hónap: {month}. (1-12 közötti érték kell)",
        )
    if year < 2000 or year > 2100:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Érvénytelen év: {year}.",
        )

    workdays = _count_workdays(year, month)

    # Tenant név
    tenant_row = await db.execute(
        text("SELECT name FROM tenant WHERE id = CAST(:tid AS uuid)"),
        {"tid": str(user.tid)},
    )
    tenant_name = tenant_row.scalar() or ""

    # Cégek listája
    company_rows = await db.execute(text("""
        SELECT id, name, tax_number
          FROM company
         WHERE deleted_at IS NULL AND is_active = true
         ORDER BY name
    """))
    companies = list(company_rows.mappings())

    statuses: list[CompanyMonthStatus] = []
    counts_closed = 0
    counts_in_progress = 0
    counts_incomplete = 0

    for c in companies:
        cid = str(c["id"])

        # Dolgozók
        emp_stats = await db.execute(text("""
            SELECT
              COUNT(*) AS total,
              COUNT(*) FILTER (WHERE e.bank_account IS NOT NULL AND e.bank_account != '') AS with_bank,
              COUNT(*) FILTER (WHERE e.bank_account IS NULL OR e.bank_account = '') AS without_bank
              FROM employee e
             WHERE e.company_id = CAST(:cid AS uuid) AND e.deleted_at IS NULL AND e.is_active = true
        """), {"cid": cid})
        es = emp_stats.mappings().first()
        emp_count = es["total"] or 0
        with_bank = es["with_bank"] or 0
        without_bank = es["without_bank"] or 0

        # Jelenléti — DATE(recorded_at) az "entry napja"
        te_stats = await db.execute(text("""
            SELECT COUNT(DISTINCT (te.employee_id, DATE(te.recorded_at))) AS days
              FROM time_entry te
              JOIN employee e ON e.id = te.employee_id
             WHERE e.company_id = CAST(:cid AS uuid)
               AND EXTRACT(YEAR FROM te.recorded_at) = :y
               AND EXTRACT(MONTH FROM te.recorded_at) = :m
        """), {"cid": cid, "y": year, "m": month})
        te_days = te_stats.scalar() or 0

        expected_te_days = emp_count * workdays
        missing_te_days = max(0, expected_te_days - te_days)

        # Cafeteria-allokáció a tárgyévre
        caf_stats = await db.execute(text("""
            SELECT COUNT(*) AS cnt
              FROM cafeteria_allocation a
              JOIN employee e ON e.id = a.employee_id
             WHERE e.company_id = CAST(:cid AS uuid)
               AND a.tax_year = :y
               AND a.status = 'active'
        """), {"cid": cid, "y": year})
        caf_count = caf_stats.scalar() or 0

        # Pay run státusz
        pr_stats = await db.execute(text("""
            SELECT
              COUNT(*) AS total,
              COUNT(*) FILTER (WHERE state IN ('calculated', 'reviewed', 'finalized', 'paid')) AS calculated_or_more,
              COUNT(*) FILTER (WHERE state IN ('finalized', 'paid', 'archived')) AS finalized_or_more
              FROM pay_run
             WHERE company_id = CAST(:cid AS uuid)
               AND period_year = :y AND period_month = :m
        """), {"cid": cid, "y": year, "m": month})
        prs = pr_stats.mappings().first()
        pr_total = prs["total"] or 0
        pr_calc = prs["calculated_or_more"] or 0
        pr_fin = prs["finalized_or_more"] or 0

        # Domináns állapot megállapítása
        pay_state_row = await db.execute(text("""
            SELECT state, COUNT(*) AS n
              FROM pay_run
             WHERE company_id = CAST(:cid AS uuid)
               AND period_year = :y AND period_month = :m
             GROUP BY state
             ORDER BY n DESC
             LIMIT 1
        """), {"cid": cid, "y": year, "m": month})
        pay_state_obj = pay_state_row.mappings().first()
        pay_state = pay_state_obj["state"] if pay_state_obj else None

        # PDF / export
        has_payslips = pr_fin > 0
        has_bank = pr_fin > 0 and with_bank > 0
        has_nav = pr_fin >= pr_total and pr_total > 0

        # Összesítő státusz
        if pr_fin >= emp_count and emp_count > 0 and has_nav:
            overall = "closed"
            counts_closed += 1
        elif pr_total > 0:
            overall = "in_progress"
            counts_in_progress += 1
        else:
            overall = "incomplete"
            counts_incomplete += 1

        statuses.append(CompanyMonthStatus(
            company_id=UUID(cid),
            company_name=c["name"],
            company_tax_number=c["tax_number"] or "",
            employee_count=emp_count,
            employees_with_bank=with_bank,
            employees_without_bank=without_bank,
            workdays_in_month=workdays,
            time_entries_present=te_days,
            time_entries_missing_days=missing_te_days,
            cafeteria_allocations_count=caf_count,
            pay_run_state=pay_state,
            pay_runs_total=pr_total,
            pay_runs_calculated=pr_calc,
            pay_runs_finalized=pr_fin,
            has_payslips=has_payslips,
            has_bank_transfer=has_bank,
            has_nav_export=has_nav,
            overall_status=overall,
        ))

    return MonthlyCockpitResponse(
        tenant_id=user.tid,
        tenant_name=tenant_name,
        year=year,
        month=month,
        label_hu=f"{year}. {HU_MONTHS[month]}",
        workdays_in_month=workdays,
        total_companies=len(companies),
        companies_closed=counts_closed,
        companies_in_progress=counts_in_progress,
        companies_incomplete=counts_incomplete,
        companies=statuses,
    )

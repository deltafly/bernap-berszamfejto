"""Cégcsoport-szintű konszolidáció.

Egy tenant alatt több cég lehet (pl. egy könyvelőiroda 5-10 ügyfél-cégét
kezeli). Ez a service havi KPI-konszolidációt biztosít:

  - Cégenkénti bér-totál és NAV-fizetés
  - Cégcsoport-szintű havi KPI-k (összes dolgozó, összes bruttó, össz nettó, össz NAV)
  - Cégek közötti összehasonlítás (rangsor)
  - Trend-mutató (előző hónaphoz képest)

Az output PDF-ben adható át a tulajdonosnak / könyvelőirodának.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class ConsolidationNotFound(Exception):
    pass


@dataclass
class CompanyKPI:
    """Egy cég havi KPI-jai."""
    company_id: UUID
    company_name: str
    company_tax_number: str

    employee_count: int
    total_gross: Decimal
    total_net: Decimal
    total_szja: Decimal
    total_tbj: Decimal
    total_szocho: Decimal

    # Előző havi referencia (ha van)
    prev_total_gross: Optional[Decimal] = None
    prev_employee_count: Optional[int] = None

    @property
    def total_nav_payment(self) -> Decimal:
        return self.total_szja + self.total_tbj + self.total_szocho

    @property
    def gross_growth_pct(self) -> Optional[Decimal]:
        if self.prev_total_gross and self.prev_total_gross > 0:
            return ((self.total_gross - self.prev_total_gross)
                    / self.prev_total_gross * 100).quantize(Decimal("0.1"))
        return None

    @property
    def avg_gross_per_employee(self) -> Decimal:
        if self.employee_count > 0:
            return (self.total_gross / self.employee_count).quantize(Decimal("1"))
        return Decimal("0")


@dataclass
class ConsolidationReport:
    tenant_id: UUID
    tenant_name: str
    period_year: int
    period_month: int
    generated_at: date
    companies: list[CompanyKPI] = field(default_factory=list)

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"

    @property
    def total_companies(self) -> int:
        return len(self.companies)

    @property
    def total_employees(self) -> int:
        return sum(c.employee_count for c in self.companies)

    @property
    def grand_total_gross(self) -> Decimal:
        return sum((c.total_gross for c in self.companies), Decimal("0"))

    @property
    def grand_total_net(self) -> Decimal:
        return sum((c.total_net for c in self.companies), Decimal("0"))

    @property
    def grand_total_nav(self) -> Decimal:
        return sum((c.total_nav_payment for c in self.companies), Decimal("0"))


# ============================================================================
# Konszolidáció-építő
# ============================================================================

_SZJA_RATE = Decimal("0.15")
_TBJ_RATE = Decimal("0.185")
_SZOCHO_RATE = Decimal("0.13")


async def assemble_consolidation(
    session: AsyncSession,
    tenant_id: UUID,
    year: int,
    month: int,
) -> ConsolidationReport:
    """A tenant összes cégének havi KPI-jait gyűjti össze."""

    tn = await session.execute(text(
        "SELECT name FROM tenant WHERE id = :tid"
    ), {"tid": str(tenant_id)})
    trow = tn.mappings().first()
    if not trow:
        raise ConsolidationNotFound(f"Tenant nem található: {tenant_id}")

    # Az aktuális hónap KPI-jai cégenként
    rows = await session.execute(text("""
        SELECT
          c.id AS company_id,
          c.name AS company_name,
          c.tax_number,
          COUNT(DISTINCT em.employee_id) AS employee_count,
          COALESCE(SUM(prc.consolidated_income), 0) AS total_gross
          FROM company c
          LEFT JOIN pay_run pr ON pr.company_id = c.id
            AND pr.period_year = :y AND pr.period_month = :m
          LEFT JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
            AND prc.revision = (
              SELECT MAX(revision) FROM pay_run_calculation
               WHERE pay_run_id = pr.id
            )
          LEFT JOIN employment em ON em.id = pr.employment_id
         WHERE c.tenant_id = :tid AND c.is_active
         GROUP BY c.id, c.name, c.tax_number
         HAVING COUNT(DISTINCT em.employee_id) > 0
         ORDER BY total_gross DESC
    """), {"tid": str(tenant_id), "y": year, "m": month})

    # Előző havi referencia ugyanazon cégekre
    prev_y = year if month > 1 else year - 1
    prev_m = month - 1 if month > 1 else 12
    prev_rows = await session.execute(text("""
        SELECT
          c.id AS company_id,
          COUNT(DISTINCT em.employee_id) AS employee_count,
          COALESCE(SUM(prc.consolidated_income), 0) AS total_gross
          FROM company c
          LEFT JOIN pay_run pr ON pr.company_id = c.id
            AND pr.period_year = :y AND pr.period_month = :m
          LEFT JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
            AND prc.revision = (
              SELECT MAX(revision) FROM pay_run_calculation
               WHERE pay_run_id = pr.id
            )
          LEFT JOIN employment em ON em.id = pr.employment_id
         WHERE c.tenant_id = :tid AND c.is_active
         GROUP BY c.id
    """), {"tid": str(tenant_id), "y": prev_y, "m": prev_m})

    prev_by_company = {
        UUID(str(r["company_id"])): {
            "gross": Decimal(str(r["total_gross"])),
            "count": int(r["employee_count"] or 0),
        }
        for r in prev_rows.mappings()
    }

    companies: list[CompanyKPI] = []
    for r in rows.mappings():
        gross = Decimal(str(r["total_gross"]))
        szja = (gross * _SZJA_RATE).quantize(Decimal("1"))
        tbj = (gross * _TBJ_RATE).quantize(Decimal("1"))
        szocho = (gross * _SZOCHO_RATE).quantize(Decimal("1"))
        net = gross - szja - tbj
        cid = UUID(str(r["company_id"]))
        prev = prev_by_company.get(cid)

        companies.append(CompanyKPI(
            company_id=cid,
            company_name=r["company_name"],
            company_tax_number=r["tax_number"] or "",
            employee_count=int(r["employee_count"]),
            total_gross=gross,
            total_net=net,
            total_szja=szja,
            total_tbj=tbj,
            total_szocho=szocho,
            prev_total_gross=prev["gross"] if prev else None,
            prev_employee_count=prev["count"] if prev else None,
        ))

    return ConsolidationReport(
        tenant_id=tenant_id,
        tenant_name=trow["name"],
        period_year=year,
        period_month=month,
        generated_at=date.today(),
        companies=companies,
    )

"""Levonási jegyzék — havi cég-szintű letiltások és egyéb levonások.

A magyar bérszámfejtés érzékeny területe: a Munka Törvénykönyve
megszabja a nettó-bérből levonható összegek arányát:
  - gyermektartás:        max nettó 50%
  - egyéb letiltás:       max nettó 33%
  - összes együtt:        max nettó 50%

A levonási jegyzék célja:
  1. Bizonyítani a dolgozó felé, hogy mit és miért vontak le
  2. A pénztárosnak/könyvelőnek listát adni a 3. fél felé átutalandókról
     (gyermektartás → másik szülő, NAV-letiltás → NAV, érdekképv. → szakszervezet)
  3. YTD-követés a felső határok érvényesítéséhez
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class DeductionRegisterNotFound(Exception):
    pass


@dataclass
class DeductionLine:
    """Egy levonás-tétel."""
    employee_personnel_number: str
    employee_full_name: str
    deduction_code: str           # wage_code.code (0900, 0909, 0957, ...)
    deduction_name: str           # "Gyermektartás", "NAV-tartozás letiltás"
    amount: Decimal
    target_account: Optional[str] # ahova utalni kell, ha van
    transfer_note: Optional[str]  # közlemény
    priority: int                 # 10 = legmagasabb (gyermektartás)
    previous_amount_ytd: Decimal  # eddigi YTD


@dataclass
class DeductionGroup:
    """Egy levonás-típus szerint csoportosított összesítő — pl. az összes
    gyermektartás egy csoportban, ami egy átutalási tétel a NAV-felé."""
    deduction_code: str
    deduction_name: str
    target_account: Optional[str]
    line_count: int
    total_amount: Decimal


@dataclass
class DeductionRegister:
    company_name: str
    company_tax_number: str
    period_year: int
    period_month: int
    generated_at: date

    lines: list[DeductionLine]
    groups: list[DeductionGroup]   # típus-szerinti összesítés
    total_amount: Decimal

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


async def assemble_deduction_register(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> DeductionRegister:
    """A `pay_run_deduction` táblákból összeállítja a havi cég-levonási jegyzéket."""
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise DeductionRegisterNotFound(f"Cég nem található: {company_id}")

    rows = await session.execute(text("""
        SELECT
          e.personnel_number, e.last_name, e.first_name,
          wc.code, wc.name,
          prd.calculated_amount, prd.target_account, prd.transfer_note,
          prd.priority, prd.previous_amount_ytd
          FROM pay_run_deduction prd
          JOIN pay_run pr ON pr.id = prd.pay_run_id
          JOIN wage_code wc ON wc.id = prd.wage_code_id
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
         ORDER BY prd.priority, e.last_name, e.first_name, wc.code
    """), {"cid": str(company_id), "y": year, "m": month})

    lines: list[DeductionLine] = []
    total = Decimal("0")
    # Csoportosítás levonás-típus szerint (azonos kódra ugyanaz a target_account)
    group_aggregator: dict[str, dict] = {}

    for r in rows.mappings():
        full_name = f"{r['last_name']} {r['first_name']}"
        amount = Decimal(str(r["calculated_amount"]))
        line = DeductionLine(
            employee_personnel_number=r["personnel_number"] or "",
            employee_full_name=full_name,
            deduction_code=r["code"],
            deduction_name=r["name"],
            amount=amount,
            target_account=r["target_account"],
            transfer_note=r["transfer_note"],
            priority=r["priority"] or 100,
            previous_amount_ytd=Decimal(str(r["previous_amount_ytd"] or 0)),
        )
        lines.append(line)
        total += amount

        # Group aggregálás
        key = r["code"]
        if key not in group_aggregator:
            group_aggregator[key] = {
                "name": r["name"],
                "target_account": r["target_account"],
                "count": 0,
                "total": Decimal("0"),
            }
        group_aggregator[key]["count"] += 1
        group_aggregator[key]["total"] += amount

    if not lines:
        raise DeductionRegisterNotFound(
            f"Nincs levonás a {year}.{month:02d} hónapra"
        )

    groups = [
        DeductionGroup(
            deduction_code=code,
            deduction_name=g["name"],
            target_account=g["target_account"],
            line_count=g["count"],
            total_amount=g["total"],
        )
        for code, g in sorted(group_aggregator.items())
    ]

    return DeductionRegister(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        period_year=year,
        period_month=month,
        generated_at=date.today(),
        lines=lines,
        groups=groups,
        total_amount=total,
    )

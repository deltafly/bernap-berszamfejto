"""Számfejtett dolgozók listája (LstSzamfejtett) — a havi cég-zárás
auditrekordja. Egyszerű lista a számfejtésen átment dolgozókról:
    - személyi adatok (név, törzsszám, adóazonosító, TAJ)
    - jogviszony adatai (típus, kezdés)
    - bruttó / adóalap / SZJA / nettó

Két fő használati eset:
  1. A NAV-2608M-bevallás melléklete (a könyvelő ezt csatolja a saját
     archívumába)
  2. Belső audit (cégen belüli kontroll — "Mind a 47 dolgozó számfejtve van?")
  3. Havi munkajogi nyilvántartás (jogviszony-állapotok dokumentálása)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SettledEmployeesNotFound(Exception):
    pass


# Magyar enum-mapping (konzisztens a többi listával)
_EMPLOYMENT_KIND_HU = {
    "foglalkozas_fo": "főállás",
    "foglalkozas_mellek": "mellékfogl.",
    "foglalkozas_nyugdijas": "nyugdíjas",
    "megbizas": "megbízás",
    "tartos_megbizas": "tartós megb.",
    "egyeni_vallalkozo": "ev",
    "tarsas_vallalkozo": "tv",
    "alkalmi_munka": "alkalmi",
    "egyszerusitett_fogl": "EFO",
    "ekho": "EKHO",
    "diakszovetkezet": "diák",
}

# Konzisztens a többi listával
_SZJA_RATE = Decimal("0.15")
_TBJ_RATE = Decimal("0.185")


@dataclass
class SettledEmployeeRow:
    """Egy dolgozó-sora a listán."""
    personnel_number: str
    full_name: str
    tax_id: str               # adóazonosító 10 jegy
    taj: str                  # TAJ 9 jegy
    employment_kind: str
    employment_start: Optional[date]
    payment_method: str       # bank_transfer / cash / postal

    gross_total: Decimal
    tax_base: Decimal
    szja: Decimal
    net_payable: Decimal


@dataclass
class SettledEmployeesList:
    company_name: str
    company_tax_number: str
    period_year: int
    period_month: int
    generated_at: date

    rows: list[SettledEmployeeRow]

    headcount: int
    total_gross: Decimal
    total_net: Decimal

    # Statisztikák a könyvelő munkájához
    bank_transfer_count: int
    cash_count: int
    postal_count: int

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


_PAYMENT_METHOD_HU = {
    "bank_transfer": "banki",
    "cash": "készpénz",
    "postal": "postai",
}


async def assemble_settled_employees(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> SettledEmployeesList:
    """A pay_run-snapshotokból gyűjti össze a számfejtett dolgozók listáját."""
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise SettledEmployeesNotFound(f"Cég nem található: {company_id}")

    rows = await session.execute(text("""
        SELECT
          e.personnel_number, e.last_name, e.first_name,
          e.tax_id, e.social_security_id,
          em.kind AS employment_kind, em.start_date AS employment_start,
          em.payment_method,
          prc.consolidated_income, prc.consolidated_tax_base,
          prc.family_allowance_used,
          prc.severely_disabled_credit, prc.newlywed_credit,
          prc.young_under_25_credit, prc.young_mother_under_30_credit,
          prc.mother_of_four_credit
          FROM pay_run pr
          JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
           AND prc.revision = (
             SELECT MAX(revision) FROM pay_run_calculation
              WHERE pay_run_id = pr.id
           )
         ORDER BY e.last_name, e.first_name
    """), {"cid": str(company_id), "y": year, "m": month})

    out_rows: list[SettledEmployeeRow] = []
    total_gross = Decimal("0")
    total_net = Decimal("0")
    bank_count = cash_count = postal_count = 0

    for r in rows.mappings():
        gross = Decimal(str(r["consolidated_income"]))
        tax_base = Decimal(str(r["consolidated_tax_base"]))
        family_used = Decimal(str(r["family_allowance_used"]))
        sev_disabled = Decimal(str(r["severely_disabled_credit"]))
        newlywed = Decimal(str(r["newlywed_credit"]))
        young = Decimal(str(r["young_under_25_credit"]))
        young_mother = Decimal(str(r["young_mother_under_30_credit"]))
        mother_of_four = Decimal(str(r["mother_of_four_credit"]))

        # SZJA számolás (konzisztens a többi listával)
        total_credits = (family_used + sev_disabled + newlywed
                         + young + young_mother + mother_of_four)
        szja_gross = tax_base * _SZJA_RATE
        szja = max(Decimal("0"), szja_gross - total_credits * _SZJA_RATE)
        szja = szja.quantize(Decimal("1"))
        tbj = (gross * _TBJ_RATE).quantize(Decimal("1"))
        net = (gross - szja - tbj).quantize(Decimal("1"))

        full_name = f"{r['last_name']} {r['first_name']}"
        kind_hu = _EMPLOYMENT_KIND_HU.get(r["employment_kind"], r["employment_kind"])
        pay_method_hu = _PAYMENT_METHOD_HU.get(r["payment_method"], r["payment_method"])

        # Statisztikák
        if r["payment_method"] == "bank_transfer":
            bank_count += 1
        elif r["payment_method"] == "cash":
            cash_count += 1
        elif r["payment_method"] == "postal":
            postal_count += 1

        out_rows.append(SettledEmployeeRow(
            personnel_number=r["personnel_number"] or "",
            full_name=full_name,
            tax_id=r["tax_id"] or "",
            taj=str(r["social_security_id"] or "").replace("-", "").replace(" ", ""),
            employment_kind=kind_hu,
            employment_start=r["employment_start"],
            payment_method=pay_method_hu,
            gross_total=gross,
            tax_base=tax_base,
            szja=szja,
            net_payable=net,
        ))
        total_gross += gross
        total_net += net

    if not out_rows:
        raise SettledEmployeesNotFound(
            f"Nincs számfejtett dolgozó a {year}.{month:02d} hónapra"
        )

    return SettledEmployeesList(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        period_year=year,
        period_month=month,
        generated_at=date.today(),
        rows=out_rows,
        headcount=len(out_rows),
        total_gross=total_gross,
        total_net=total_net,
        bank_transfer_count=bank_count,
        cash_count=cash_count,
        postal_count=postal_count,
    )

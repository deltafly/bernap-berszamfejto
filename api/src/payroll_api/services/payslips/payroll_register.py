"""Bérjegyzék — havi cég-szintű mátrix dolgozók × jogcímek.

A magyar bérszámfejtés egyik központi listája: a könyvelő havi zárás után
ezt nézi át először, hogy ellenőrizze a teljes cég-szintű totálokat,
mielőtt a bankhoz és a NAV-hoz továbbít.

A DB-ből olvas — kizárólag a már létező pay_run snapshot-okból.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class PayrollRegisterNotFound(Exception):
    """A kért (company, year, month)-ra nincs számfejtés."""

    def __init__(self, company_id: UUID, year: int, month: int):
        self.company_id = company_id
        self.year = year
        self.month = month
        super().__init__(
            f"Nincs számfejtés a {year}.{month:02d} hónapra a "
            f"{company_id} céghez."
        )


@dataclass
class RegisterRow:
    """Egy dolgozó egy sora a bérjegyzéken."""
    personnel_number: str
    full_name: str
    employment_kind: str

    # Bevételek
    gross_total: Decimal

    # Kedvezmények (összevont)
    family_allowance_used: Decimal
    other_credits: Decimal

    # Adóalap
    tax_base: Decimal

    # Adók/járulékok (levont)
    szja: Decimal
    tbj_total: Decimal             # 18.5% összevont (egészségbizt + nyugdíj + munkaerő)

    # Levonások (letiltások, gyermektartás, bérelőleg)
    other_deductions: Decimal

    # Nettó kifizetés
    net_payable: Decimal

    # Munkáltatói teher
    szocho: Decimal


@dataclass
class RegisterTotals:
    gross_total: Decimal = Decimal("0")
    family_allowance_used: Decimal = Decimal("0")
    other_credits: Decimal = Decimal("0")
    tax_base: Decimal = Decimal("0")
    szja: Decimal = Decimal("0")
    tbj_total: Decimal = Decimal("0")
    other_deductions: Decimal = Decimal("0")
    net_payable: Decimal = Decimal("0")
    szocho: Decimal = Decimal("0")
    headcount: int = 0


@dataclass
class PayrollRegister:
    company_name: str
    company_tax_number: str
    period_year: int
    period_month: int
    rows: list[RegisterRow]
    totals: RegisterTotals
    generated_at: date

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


# Magyar enum-mapping (ugyanaz mint az assembly-ben)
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


# Az engine járulék-arányai 2026 — a bérjegyzéken összevontan jelenítjük
# a 18.5%-ot (TBJ), ami a 10% nyugdíj + 4% egbizt term + 3% egbizt pénz +
# 1.5% munkaerő-piaci járulékok összege. Részletes bontás a bérlapon van.
TBJ_AGGREGATE_RATE = Decimal("0.185")
SZJA_RATE = Decimal("0.15")
SZOCHO_RATE = Decimal("0.13")


async def assemble_payroll_register(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> PayrollRegister:
    """A `pay_run` snapshot-okból építi a bérjegyzéket egy cégre, egy hónapra."""
    # 1. Cég-adatok
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise PayrollRegisterNotFound(company_id, year, month)

    # 2. Az összes pay_run sorára olvassuk az aggregátumokat
    rows = await session.execute(text("""
        SELECT
          e.personnel_number, e.last_name, e.first_name,
          em.kind AS employment_kind,
          prc.consolidated_income,
          prc.consolidated_tax_base,
          prc.family_allowance_used,
          prc.severely_disabled_credit,
          prc.newlywed_credit,
          prc.mother_of_four_credit,
          -- Egyéb (nettó utáni) levonások: letiltás, előleg-visszavonás stb.
          -- a pay_run_deduction-ből (korrelált, hogy ne fanolja a fő sorokat).
          COALESCE((
            SELECT SUM(prd.calculated_amount) FROM pay_run_deduction prd
             WHERE prd.pay_run_id = pr.id
          ), 0) AS other_deductions
          FROM pay_run pr
          JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y
           AND pr.period_month = :m
           AND prc.revision = (
             SELECT MAX(revision) FROM pay_run_calculation
              WHERE pay_run_id = pr.id
           )
         ORDER BY e.last_name, e.first_name
    """), {"cid": str(company_id), "y": year, "m": month})

    register_rows: list[RegisterRow] = []
    totals = RegisterTotals()

    for r in rows.mappings():
        gross = Decimal(str(r["consolidated_income"]))
        family_used = Decimal(str(r["family_allowance_used"]))
        sev_disabled = Decimal(str(r["severely_disabled_credit"]))
        newlywed = Decimal(str(r["newlywed_credit"]))
        mother_of_four = Decimal(str(r["mother_of_four_credit"]))
        other_credits = sev_disabled + newlywed + mother_of_four

        # Adóalap = bruttó - családi kedv. (a többi adó-csökkentő kedv. már a SZJA-ból)
        tax_base = max(Decimal("0"), gross - family_used)
        szja = (tax_base * SZJA_RATE).quantize(Decimal("1"))
        # other_credits csökkenti a SZJA-előleget (nem az adóalapot)
        other_credits_value = (other_credits * SZJA_RATE).quantize(Decimal("1"))
        szja = max(Decimal("0"), szja - other_credits_value)

        tbj = (gross * TBJ_AGGREGATE_RATE).quantize(Decimal("1"))
        szocho = (gross * SZOCHO_RATE).quantize(Decimal("1"))
        other_deductions = Decimal(str(r["other_deductions"] or 0))
        net = gross - szja - tbj - other_deductions

        full_name = f"{r['last_name']} {r['first_name']}"
        kind_hu = _EMPLOYMENT_KIND_HU.get(r["employment_kind"], r["employment_kind"])

        row = RegisterRow(
            personnel_number=r["personnel_number"] or "",
            full_name=full_name,
            employment_kind=kind_hu,
            gross_total=gross,
            family_allowance_used=family_used,
            other_credits=other_credits,
            tax_base=tax_base,
            szja=szja,
            tbj_total=tbj,
            other_deductions=other_deductions,
            net_payable=net,
            szocho=szocho,
        )
        register_rows.append(row)

        # Totals
        totals.gross_total += gross
        totals.family_allowance_used += family_used
        totals.other_credits += other_credits
        totals.tax_base += tax_base
        totals.szja += szja
        totals.tbj_total += tbj
        totals.other_deductions += other_deductions
        totals.net_payable += net
        totals.szocho += szocho
        totals.headcount += 1

    if not register_rows:
        raise PayrollRegisterNotFound(company_id, year, month)

    return PayrollRegister(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        period_year=year,
        period_month=month,
        rows=register_rows,
        totals=totals,
        generated_at=date.today(),
    )

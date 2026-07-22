"""Kifizetési listák — banki átutalási lista és készpénzes kifizetési jegyzék.

Kétféle kimenet:
  1. Banki átutalási lista — azokra, akiknek `payment_method = 'bank_transfer'`
     és van bankszámlaszámuk. CSV-formátum, magyar netbank-importálható.
  2. Készpénzes kifizetési jegyzék — `payment_method = 'cash'` esetén,
     pénztári listára, dolgozói aláírással átvéve.

A `pay_run_calculation.consolidated_income`-ból + a kapcsolódó SZJA/TBJ-ből
számoljuk a `net_payable`-t (mint a bérjegyzéken). Egyszerűsített modell:
a `net_payable`-t most ismét számoljuk az engine-bevezetett rate-ekkel.
A jövőben (Phase 13) a `pay_run_calculation`-ba is bevezetünk egy
`net_payable` mezőt, amit az engine ír, és innen csak olvasunk.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import StringIO
from typing import Optional
from uuid import UUID
import csv

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class PayoutListNotFound(Exception):
    pass


@dataclass
class PayoutLine:
    """Egy dolgozó egy sora a kifizetési listán."""
    personnel_number: str
    full_name: str
    net_payable: Decimal
    bank_account_number: Optional[str] = None
    note: str = ""  # közlemény: pl. "2026.02 bér Tinódi Sebestyén"


@dataclass
class BankTransferList:
    company_name: str
    company_tax_number: str
    company_bank_account: str  # a cég kifizető számlája (lesz egy beállítás)
    period_year: int
    period_month: int
    payment_date: date
    lines: list[PayoutLine]
    total_amount: Decimal

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


@dataclass
class CashPayoutList:
    company_name: str
    company_tax_number: str
    period_year: int
    period_month: int
    payment_date: date
    lines: list[PayoutLine]
    total_amount: Decimal

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


# ============================================================================
# Egyszerűsített net-számolás (engine kompatibilis)
# ============================================================================

SZJA_RATE = Decimal("0.15")
TBJ_RATE = Decimal("0.185")


def _net_from_calc(consolidated_income: Decimal,
                   tax_base: Decimal,
                   family_used: Decimal,
                   sev_disabled: Decimal,
                   newlywed: Decimal,
                   mother_of_four: Decimal) -> Decimal:
    """A pay_run_calculation aggregátumokból számolja a nettót.
    Konzisztens a bérjegyzékkel és az engine eredményével.

    Az engine a `consolidated_tax_base`-t a teljes bruttóként tárolja, és
    a kedvezményeket SZJA-csökkentésként alkalmazza (modern magyar logika):
        SZJA = max(0, tax_base × 15% − összes kedv. × 15%)
    """
    total_credits = family_used + sev_disabled + newlywed + mother_of_four
    szja_gross = tax_base * SZJA_RATE
    szja = max(Decimal("0"), szja_gross - total_credits * SZJA_RATE)
    szja = szja.quantize(Decimal("1"))
    tbj = (consolidated_income * TBJ_RATE).quantize(Decimal("1"))
    return (consolidated_income - szja - tbj).quantize(Decimal("1"))


# ============================================================================
# Banki átutalási lista
# ============================================================================

async def assemble_bank_transfer_list(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
    payment_date: Optional[date] = None,
    company_bank_account: Optional[str] = None,  # None → a cég saját bankszámlája
) -> BankTransferList:
    """Az adott (company, year, month)-ra kigyűjti a banki átutalásokat.
    Csak azokat sorolja, akiknek a `payment_method = 'bank_transfer'`.

    A kifizető (cég) bankszámla alapból a company.bank_account; hívó
    felülírhatja a `company_bank_account` paraméterrel."""
    company_row = await session.execute(text("""
        SELECT name, tax_number, bank_account FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise PayoutListNotFound(f"Cég nem található: {company_id}")

    rows = await session.execute(text("""
        SELECT
          e.personnel_number, e.last_name, e.first_name,
          em.bank_account_number,
          prc.consolidated_income,
          prc.consolidated_tax_base,
          prc.family_allowance_used,
          prc.severely_disabled_credit,
          prc.newlywed_credit,
          prc.mother_of_four_credit,
          COALESCE((
            SELECT SUM(prd.calculated_amount) FROM pay_run_deduction prd
             WHERE prd.pay_run_id = pr.id
          ), 0) AS other_deductions
          FROM pay_run pr
          JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
           AND em.payment_method = 'bank_transfer'
           AND em.bank_account_number IS NOT NULL
         ORDER BY e.last_name, e.first_name
    """), {"cid": str(company_id), "y": year, "m": month})

    lines: list[PayoutLine] = []
    total = Decimal("0")
    for r in rows.mappings():
        net = _net_from_calc(
            Decimal(str(r["consolidated_income"])),
            Decimal(str(r["consolidated_tax_base"])),
            Decimal(str(r["family_allowance_used"])),
            Decimal(str(r["severely_disabled_credit"])),
            Decimal(str(r["newlywed_credit"])),
            Decimal(str(r["mother_of_four_credit"])),
        )
        # A nettó utáni levonások (letiltás, előleg) csökkentik a dolgozó utalását;
        # a levonás összege külön sorban a target_account-ra megy (lentebb).
        net -= Decimal(str(r["other_deductions"] or 0))
        full_name = f"{r['last_name']} {r['first_name']}"
        lines.append(PayoutLine(
            personnel_number=r["personnel_number"] or "",
            full_name=full_name,
            net_payable=net,
            bank_account_number=r["bank_account_number"],
            note=f"{year}.{month:02d} bér {full_name}",
        ))
        total += net

    # Harmadik-fél utalások: a target_account-os levonások (a period összes pay_run-ja,
    # fuggetlenul a dolgozo fizetesi modjatol) — letiltas, eloleg-visszavonas stb.
    tp_rows = await session.execute(text("""
        SELECT prd.target_account, prd.transfer_note,
               SUM(prd.calculated_amount) AS amount
          FROM pay_run_deduction prd
          JOIN pay_run pr ON pr.id = prd.pay_run_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
           AND prd.target_account IS NOT NULL
         GROUP BY prd.target_account, prd.transfer_note
         ORDER BY prd.target_account
    """), {"cid": str(company_id), "y": year, "m": month})
    for tr in tp_rows.mappings():
        amount = Decimal(str(tr["amount"] or 0))
        lines.append(PayoutLine(
            personnel_number="",
            full_name=tr["transfer_note"] or "Levonás utalása",
            net_payable=amount,
            bank_account_number=tr["target_account"],
            note=tr["transfer_note"] or f"{year}.{month:02d} levonás",
        ))
        total += amount

    if not lines:
        raise PayoutListNotFound(
            f"Nincs banki kifizetésre váró dolgozó: {year}.{month:02d}"
        )

    return BankTransferList(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        company_bank_account=company_bank_account or crow["bank_account"] or "",
        period_year=year,
        period_month=month,
        payment_date=payment_date or date.today(),
        lines=lines,
        total_amount=total,
    )


# ============================================================================
# Készpénzes kifizetési jegyzék
# ============================================================================

async def assemble_cash_payout_list(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
    payment_date: Optional[date] = None,
) -> CashPayoutList:
    """Az adott (company, year, month)-ra kigyűjti a készpénzes
    kifizetéseket (`payment_method = 'cash'`). Pénztári lista."""
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise PayoutListNotFound(f"Cég nem található: {company_id}")

    rows = await session.execute(text("""
        SELECT
          e.personnel_number, e.last_name, e.first_name,
          prc.consolidated_income,
          prc.consolidated_tax_base,
          prc.family_allowance_used,
          prc.severely_disabled_credit,
          prc.newlywed_credit,
          prc.mother_of_four_credit,
          COALESCE((
            SELECT SUM(prd.calculated_amount) FROM pay_run_deduction prd
             WHERE prd.pay_run_id = pr.id
          ), 0) AS other_deductions
          FROM pay_run pr
          JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
           AND em.payment_method = 'cash'
         ORDER BY e.last_name, e.first_name
    """), {"cid": str(company_id), "y": year, "m": month})

    lines: list[PayoutLine] = []
    total = Decimal("0")
    for r in rows.mappings():
        net = _net_from_calc(
            Decimal(str(r["consolidated_income"])),
            Decimal(str(r["consolidated_tax_base"])),
            Decimal(str(r["family_allowance_used"])),
            Decimal(str(r["severely_disabled_credit"])),
            Decimal(str(r["newlywed_credit"])),
            Decimal(str(r["mother_of_four_credit"])),
        )
        # A nettó utáni levonások a készpénzben kapott összeget is csökkentik;
        # a target_account-os levonások utalása a banki listán jelenik meg.
        net -= Decimal(str(r["other_deductions"] or 0))
        full_name = f"{r['last_name']} {r['first_name']}"
        lines.append(PayoutLine(
            personnel_number=r["personnel_number"] or "",
            full_name=full_name,
            net_payable=net,
        ))
        total += net

    if not lines:
        raise PayoutListNotFound(
            f"Nincs készpénzes kifizetésre váró dolgozó: {year}.{month:02d}"
        )

    return CashPayoutList(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        period_year=year,
        period_month=month,
        payment_date=payment_date or date.today(),
        lines=lines,
        total_amount=total,
    )


# ============================================================================
# CSV-export (magyar netbank-formátum)
# ============================================================================

def export_bank_transfer_csv(transfer_list: BankTransferList) -> str:
    """Magyar bank-importálható CSV-formátum.

    A leggyakoribb generikus mezőképzés ami minden hazai bank
    (OTP, Erste, K&H, Raiffeisen, MKB) impert tűr:
      Sorszám;Bankszámlaszám;Kedvezményezett neve;Összeg;Közlemény
    Pontosvesszős, UTF-8, Windows-CRLF.
    """
    out = StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(["Sorszám", "Bankszámlaszám", "Kedvezményezett neve",
                     "Összeg", "Közlemény"])
    for i, line in enumerate(transfer_list.lines, start=1):
        writer.writerow([
            i,
            line.bank_account_number or "",
            line.full_name,
            f"{line.net_payable:.0f}",
            line.note,
        ])
    # Footer-sor a totállal — sok bank tűri, de felülírható
    return out.getvalue()

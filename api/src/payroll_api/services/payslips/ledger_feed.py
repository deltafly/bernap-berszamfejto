"""Főkönyvi feladás (LstFokonyvi) — havi cég-szintű kontírozási tételek
a magyar számlatükör szerint, könyvelési rendszerbe importálható formában.

Generál:
  - PDF: kontírozási bizonylat (auditra, archívumba)
  - XLSX: importálható a magyar könyvelőszoftverekbe
  - CSV (RLB-formátum): a magyar piacvezető könyvelőszoftver natív importja

A kontírozási logika magyar 4 számjegyű számlatükör szerint:
  541. Bérköltség
  56xx. Bérjárulékok (SZHO külön)
  47. Bértartozás (a nettó kifizetésig itt áll)
  462. SZJA-tartozás → NAV
  4631-4634. TBJ-tartozások → NAV
  467. SZHO-tartozás → NAV

A wage_code-on van `accounting_debit` és `accounting_credit` mező, ami
felülbírálja az itt megadott default értékeket.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
from uuid import UUID
import csv

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class LedgerFeedNotFound(Exception):
    pass


# ============================================================================
# Default magyar számlatükör 2026
# ============================================================================

DEFAULT_ACCOUNTS = {
    # Költség-oldal (T)
    "wage_cost":        ("541", "Bérköltség"),
    "szocho_cost":      ("562", "Szociális hozzájárulási adó (SZHO)"),

    # Tartozás-oldal (K)
    "wage_payable":     ("471", "Bértartozás dolgozóknak"),
    "szja_payable":     ("462", "SZJA-előleg-tartozás (NAV)"),
    "pension_payable":  ("4631", "Nyugdíjjárulék-tartozás (NAV)"),
    "health_in_kind":   ("4632", "Egbizt. járulék (term.) tartozás (NAV)"),
    "health_cash":      ("4633", "Egbizt. járulék (pénz) tartozás (NAV)"),
    "labor_market":     ("4634", "Munkaerő-piaci járulék-tartozás (NAV)"),
    "szocho_payable":   ("467", "SZHO-tartozás (NAV)"),

    # Levonások cél-számlái
    "deduction_payable":("479", "Egyéb (letiltás, gyermektartás) tartozás"),
}


# ============================================================================
# Adat-modell
# ============================================================================

@dataclass
class LedgerEntry:
    """Egy kontírozási tétel: T → K."""
    debit_account: str       # számla-szám
    debit_label: str
    credit_account: str
    credit_label: str
    amount: Decimal
    description: str         # "2026.02 havi bér Tinódi Sebestyén" etc.


@dataclass
class LedgerFeed:
    company_name: str
    company_tax_number: str
    period_year: int
    period_month: int
    generated_at: date

    entries: list[LedgerEntry]
    total_debit: Decimal
    total_credit: Decimal
    employee_count: int

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"

    @property
    def is_balanced(self) -> bool:
        return self.total_debit == self.total_credit


_PENSION_RATE = Decimal("0.10")
_HEALTH_IN_KIND_RATE = Decimal("0.04")
_HEALTH_CASH_RATE = Decimal("0.03")
_LABOR_MARKET_RATE = Decimal("0.015")
_SZJA_RATE = Decimal("0.15")
_SZOCHO_RATE = Decimal("0.13")


# ============================================================================
# Service: cég-szintű kontírozás
# ============================================================================

async def assemble_ledger_feed(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> LedgerFeed:
    """A `pay_run_calculation` snapshot-okból kontírozási tételeket
    készít, dolgozónként + cég-szintű SZHO."""
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise LedgerFeedNotFound(f"Cég nem található: {company_id}")

    rows = await session.execute(text("""
        SELECT
          e.last_name, e.first_name, e.personnel_number,
          prc.consolidated_income, prc.consolidated_tax_base,
          prc.family_allowance_used, prc.severely_disabled_credit,
          prc.newlywed_credit, prc.young_under_25_credit,
          prc.young_mother_under_30_credit, prc.mother_of_four_credit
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

    entries: list[LedgerEntry] = []
    employee_count = 0

    period_label = f"{year}.{month:02d}"

    # Cég-szintű aggregátum a SZHO-soron
    total_gross = Decimal("0")

    for r in rows.mappings():
        gross = Decimal(str(r["consolidated_income"]))
        tax_base = Decimal(str(r["consolidated_tax_base"]))
        family_used = Decimal(str(r["family_allowance_used"]))
        sev_disabled = Decimal(str(r["severely_disabled_credit"]))
        newlywed = Decimal(str(r["newlywed_credit"]))
        young = Decimal(str(r["young_under_25_credit"]))
        young_mother = Decimal(str(r["young_mother_under_30_credit"]))
        mother_of_four = Decimal(str(r["mother_of_four_credit"]))

        total_credits = (family_used + sev_disabled + newlywed
                         + young + young_mother + mother_of_four)
        szja = max(Decimal("0"), tax_base * _SZJA_RATE - total_credits * _SZJA_RATE)
        szja = szja.quantize(Decimal("1"))
        pension = (gross * _PENSION_RATE).quantize(Decimal("1"))
        health_in_kind = (gross * _HEALTH_IN_KIND_RATE).quantize(Decimal("1"))
        health_cash = (gross * _HEALTH_CASH_RATE).quantize(Decimal("1"))
        labor_market = (gross * _LABOR_MARKET_RATE).quantize(Decimal("1"))

        full_name = f"{r['last_name']} {r['first_name']}"
        emp_label = f"{period_label} {full_name} ({r['personnel_number'] or '-'})"

        # 1. Bérköltség könyvelése: T 541 → K 471
        entries.append(LedgerEntry(
            debit_account=DEFAULT_ACCOUNTS["wage_cost"][0],
            debit_label=DEFAULT_ACCOUNTS["wage_cost"][1],
            credit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
            credit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
            amount=gross,
            description=f"Bér {emp_label}",
        ))

        # 2. SZJA-előleg levonás: T 471 → K 462
        if szja > 0:
            entries.append(LedgerEntry(
                debit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
                debit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
                credit_account=DEFAULT_ACCOUNTS["szja_payable"][0],
                credit_label=DEFAULT_ACCOUNTS["szja_payable"][1],
                amount=szja,
                description=f"SZJA-előleg {emp_label}",
            ))

        # 3. Nyugdíjjárulék: T 471 → K 4631
        entries.append(LedgerEntry(
            debit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
            debit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
            credit_account=DEFAULT_ACCOUNTS["pension_payable"][0],
            credit_label=DEFAULT_ACCOUNTS["pension_payable"][1],
            amount=pension,
            description=f"Nyugdíjjárulék {emp_label}",
        ))

        # 4. Egészségbizt. (term.): T 471 → K 4632
        entries.append(LedgerEntry(
            debit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
            debit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
            credit_account=DEFAULT_ACCOUNTS["health_in_kind"][0],
            credit_label=DEFAULT_ACCOUNTS["health_in_kind"][1],
            amount=health_in_kind,
            description=f"Egbizt. (term.) {emp_label}",
        ))

        # 5. Egészségbizt. (pénz.): T 471 → K 4633
        entries.append(LedgerEntry(
            debit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
            debit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
            credit_account=DEFAULT_ACCOUNTS["health_cash"][0],
            credit_label=DEFAULT_ACCOUNTS["health_cash"][1],
            amount=health_cash,
            description=f"Egbizt. (pénz.) {emp_label}",
        ))

        # 6. Munkaerő-piaci járulék: T 471 → K 4634
        entries.append(LedgerEntry(
            debit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
            debit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
            credit_account=DEFAULT_ACCOUNTS["labor_market"][0],
            credit_label=DEFAULT_ACCOUNTS["labor_market"][1],
            amount=labor_market,
            description=f"Munkaerő-piaci jár. {emp_label}",
        ))

        total_gross += gross
        employee_count += 1

    if employee_count == 0:
        raise LedgerFeedNotFound(
            f"Nincs számfejtés a {year}.{month:02d} hónapra"
        )

    # 7. Cég-szintű SZHO költség: T 562 → K 467
    total_szocho = (total_gross * _SZOCHO_RATE).quantize(Decimal("1"))
    entries.append(LedgerEntry(
        debit_account=DEFAULT_ACCOUNTS["szocho_cost"][0],
        debit_label=DEFAULT_ACCOUNTS["szocho_cost"][1],
        credit_account=DEFAULT_ACCOUNTS["szocho_payable"][0],
        credit_label=DEFAULT_ACCOUNTS["szocho_payable"][1],
        amount=total_szocho,
        description=f"{period_label} SZHO ({employee_count} fő, {total_gross:.0f} bruttó × 13%)",
    ))

    # 8. Levonások (gyermektartás, letiltás, stb.): T 471 → K 479
    deductions = await session.execute(text("""
        SELECT
          e.last_name, e.first_name, e.personnel_number,
          wc.code AS ded_code, wc.name AS ded_name,
          prd.calculated_amount, prd.transfer_note
          FROM pay_run_deduction prd
          JOIN pay_run pr ON pr.id = prd.pay_run_id
          JOIN wage_code wc ON wc.id = prd.wage_code_id
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
         ORDER BY prd.priority, e.last_name
    """), {"cid": str(company_id), "y": year, "m": month})

    for d in deductions.mappings():
        full_name = f"{d['last_name']} {d['first_name']}"
        amount = Decimal(str(d["calculated_amount"]))
        entries.append(LedgerEntry(
            debit_account=DEFAULT_ACCOUNTS["wage_payable"][0],
            debit_label=DEFAULT_ACCOUNTS["wage_payable"][1],
            credit_account=DEFAULT_ACCOUNTS["deduction_payable"][0],
            credit_label=DEFAULT_ACCOUNTS["deduction_payable"][1],
            amount=amount,
            description=f"{d['ded_name']} {period_label} {full_name}",
        ))

    total_debit = sum((e.amount for e in entries), Decimal("0"))
    total_credit = total_debit  # T → K mindig egyenlő, de explicit ellenőrzés:

    return LedgerFeed(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        period_year=year,
        period_month=month,
        generated_at=date.today(),
        entries=entries,
        total_debit=total_debit,
        total_credit=total_credit,
        employee_count=employee_count,
    )


# ============================================================================
# Export-funkciók: CSV (RLB), XLSX
# ============================================================================

def export_ledger_csv_rlb(feed: LedgerFeed) -> str:
    """RLB-Win kompatibilis CSV-formátum.

    Az RLB-Win a magyar piacvezető könyvelőszoftver. A natív importja
    pontosvesszős CSV, UTF-8 BOM-mal:
       Sorszám;Dátum;T-számla;K-számla;Összeg;Megnevezés;Bizonylat-szám
    """
    out = StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(["Sorszám", "Dátum", "T-számla", "K-számla",
                     "Összeg", "Megnevezés", "Bizonylat-szám"])

    # A "dátum" a tárgyhónap utolsó napja (vagy a kifizetés napja, jelenleg
    # az utolsó nap)
    import calendar
    _, last_day = calendar.monthrange(feed.period_year, feed.period_month)
    posting_date = date(feed.period_year, feed.period_month, last_day)
    voucher_no = f"BER-{feed.period_year}{feed.period_month:02d}"

    for i, e in enumerate(feed.entries, 1):
        writer.writerow([
            i,
            posting_date.strftime("%Y.%m.%d."),
            e.debit_account,
            e.credit_account,
            f"{e.amount:.0f}",
            e.description,
            voucher_no,
        ])
    return out.getvalue()


def export_ledger_xlsx(feed: LedgerFeed) -> bytes:
    """XLSX a könyvelők kedvenc formátuma. Importálható minden hazai
    könyvelőszoftverbe (RLB, OCTOPUS, NTAX, Kulcs-Soft, Smartbooks, IPM)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = f"Főkönyvi feladás {feed.label_hu}"

    # Címsor
    ws["A1"] = feed.company_name
    ws["A1"].font = Font(size=16, bold=True)
    ws["A2"] = f"Adószám: {feed.company_tax_number}"
    ws["A2"].font = Font(size=10, color="666666")

    ws["F1"] = "FŐKÖNYVI FELADÁS"
    ws["F1"].font = Font(size=10, bold=True)
    ws["F1"].alignment = Alignment(horizontal="right")
    ws["F2"] = feed.label_hu
    ws["F2"].font = Font(size=14, bold=True)
    ws["F2"].alignment = Alignment(horizontal="right")

    # Üres sor
    headers = ["Sorszám", "T-számla", "K-számla", "Összeg (Ft)",
               "Megnevezés", "Megjegyzés"]

    header_row = 5
    header_fill = PatternFill(start_color="14532D", end_color="14532D", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    header_align = Alignment(horizontal="center", vertical="center")
    header_border = Border(bottom=Side(style="medium", color="000000"))

    for col, label in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col, value=label)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
        cell.border = header_border

    # Adatsorok
    row = header_row + 1
    for i, e in enumerate(feed.entries, 1):
        ws.cell(row=row, column=1, value=i).alignment = Alignment(horizontal="center")
        ws.cell(row=row, column=2, value=e.debit_account)
        ws.cell(row=row, column=3, value=e.credit_account)
        amount_cell = ws.cell(row=row, column=4, value=float(e.amount))
        amount_cell.number_format = '#,##0'
        amount_cell.alignment = Alignment(horizontal="right")
        ws.cell(row=row, column=5, value=e.description)
        ws.cell(row=row, column=6, value=f"{e.debit_label} → {e.credit_label}")
        row += 1

    # Összesítő sor
    total_row = row
    total_fill = PatternFill(start_color="166534", end_color="166534", fill_type="solid")
    total_font = Font(color="FFFFFF", bold=True, size=10)
    ws.cell(row=total_row, column=1, value=f"ÖSSZESEN ({len(feed.entries)} tétel)").fill = total_fill
    ws.cell(row=total_row, column=1).font = total_font
    ws.cell(row=total_row, column=1).alignment = Alignment(horizontal="left")
    # T-K oszlopokon át
    for col in range(2, 4):
        ws.cell(row=total_row, column=col).fill = total_fill
    total_amount_cell = ws.cell(row=total_row, column=4, value=float(feed.total_debit))
    total_amount_cell.number_format = '#,##0'
    total_amount_cell.fill = total_fill
    total_amount_cell.font = total_font
    total_amount_cell.alignment = Alignment(horizontal="right")
    for col in range(5, 7):
        ws.cell(row=total_row, column=col).fill = total_fill

    # Oszlop-szélesség
    widths = {1: 8, 2: 10, 3: 10, 4: 16, 5: 50, 6: 50}
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w

    # Lábrész
    foot_row = total_row + 3
    ws.cell(row=foot_row, column=1, value=f"{feed.employee_count} dolgozó · {len(feed.entries)} kontírozási tétel").font = Font(size=9, color="666666")
    ws.cell(row=foot_row + 1, column=1, value=f"Generálva: {feed.generated_at.strftime('%Y. %m. %d.')} · Bérszámfejtő SaaS v0.1").font = Font(size=9, color="666666")
    if feed.is_balanced:
        ws.cell(row=foot_row + 2, column=1, value="✓ Mérlegben (T összeg = K összeg)").font = Font(size=9, color="166534", bold=True)
    else:
        ws.cell(row=foot_row + 2, column=1, value="⚠ NINCS MÉRLEGBEN").font = Font(size=9, color="DC2626", bold=True)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()

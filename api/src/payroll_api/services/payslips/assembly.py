"""Payslip-összeállító szolgáltatás.

Kizárólag DB-olvasással építi a `Payslip` dataclass-t. NINCS hardcoded
demo-adat — ha a kért (employee, year, month)-ra még nem volt számfejtés,
404-et dob (PayslipNotFound).

A séma a 001_initial_schema-ból:
  - employee  → személyes adatok
  - company   → munkáltató (a tax_number, name, ...)
  - employment → jogviszony (kind, start_date)
  - pay_run   → egy hónap számfejtés (period_year, period_month, state)
  - pay_run_income     → jogcímenkénti tételek
  - pay_run_calculation → aggregátum (consolidated_income, tax_base, ...)
"""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .model import (
    Payslip, Employer, Employee, Period, WageItem, CreditItem, Deduction,
)


class PayslipNotFound(Exception):
    """A kért (employee, year, month) hármasra még nem volt számfejtés."""

    def __init__(self, employee_id: UUID, year: int, month: int):
        self.employee_id = employee_id
        self.year = year
        self.month = month
        super().__init__(
            f"Nincs számfejtés a {year}.{month:02d} hónapra a {employee_id} dolgozóhoz."
        )


# Magyar SZJA / TBJ / SZHO kulcsok 2026-ra (ezeket élesben a tax_constants-ből
# olvassuk dátumtartomány-szerint; itt most a fix konstansokkal használjuk a
# snapshot-számokhoz, mert a jövedelem-aggregátum már a calculation táblában van).
SZJA_RATE = Decimal("0.15")
TBJ_RATE = Decimal("0.185")
SZOCHO_RATE = Decimal("0.13")


# Magyar megjelenítés a séma `employment_kind` enum-értékeihez
_EMPLOYMENT_KIND_HU = {
    "foglalkozas_fo": "Munkaviszony (főállás)",
    "foglalkozas_mellek": "Munkaviszony (mellékfoglalkozású)",
    "foglalkozas_nyugdijas": "Nyugdíjas munkaviszony",
    "megbizas": "Megbízási jogviszony",
    "tartos_megbizas": "Tartós megbízási jogviszony",
    "egyeni_vallalkozo": "Egyéni vállalkozó",
    "tarsas_vallalkozo": "Társas vállalkozó",
    "alkalmi_munka": "Alkalmi munka",
    "egyszerusitett_fogl": "Egyszerűsített foglalkoztatás",
    "ekho": "EKHO szerinti",
    "diakszovetkezet": "Diákszövetkezeti",
}


def _employment_kind_hu(raw: str | None) -> str:
    if not raw:
        return ""
    return _EMPLOYMENT_KIND_HU.get(raw, raw.replace("_", " "))


async def assemble_payslip(
    session: AsyncSession,
    employee_id: UUID,
    year: int,
    month: int,
) -> Payslip:
    """A DB-ből összerakja a `Payslip` adatcsomagot."""

    # --- 1. Employee + Company ---
    employee_row = await session.execute(
        text("""
            SELECT
              e.id, e.first_name, e.last_name, e.tax_id, e.social_security_id,
              e.personnel_number, e.birth_date,
              c.id AS company_id, c.name AS company_name, c.tax_number AS company_tax,
              c.address_postal_code AS company_postal_code, c.address_city AS company_city,
              c.address_street_name AS company_street, c.address_house_number AS company_house,
              t.id AS tenant_id
            FROM employee e
            JOIN company c ON c.id = e.company_id
            JOIN tenant  t ON t.id = e.tenant_id
            WHERE e.id = :eid
        """),
        {"eid": str(employee_id)},
    )
    erow = employee_row.mappings().first()
    if not erow:
        raise PayslipNotFound(employee_id, year, month)

    # --- 2. Pay_run + employment ---
    pr_row = await session.execute(
        text("""
            SELECT pr.id AS pay_run_id, pr.payment_date, pr.state,
                   em.kind AS employment_kind, em.start_date AS employment_start
              FROM pay_run pr
              JOIN employment em ON em.id = pr.employment_id
             WHERE em.employee_id = :eid
               AND pr.period_year = :year
               AND pr.period_month = :month
             ORDER BY pr.created_at DESC
             LIMIT 1
        """),
        {"eid": str(employee_id), "year": year, "month": month},
    )
    pr = pr_row.mappings().first()
    if not pr:
        raise PayslipNotFound(employee_id, year, month)

    # --- 3. pay_run_calculation aggregátum ---
    calc_row = await session.execute(
        text("""
            SELECT consolidated_income, regular_income, non_regular_income,
                   consolidated_tax_base, regular_tax_base,
                   family_allowance_used, family_contribution_credit_used,
                   severely_disabled_credit, newlywed_credit, mother_of_four_credit,
                   paid_absence_amount
              FROM pay_run_calculation
             WHERE pay_run_id = :prid
             ORDER BY revision DESC
             LIMIT 1
        """),
        {"prid": str(pr["pay_run_id"])},
    )
    calc = calc_row.mappings().first()
    if not calc:
        raise PayslipNotFound(employee_id, year, month)

    # --- 4. pay_run_income (jogcímenkénti tételek) ---
    items_rows = await session.execute(
        text("""
            SELECT pri.calculated_amount, pri.tax_base_amount,
                   wc.code, wc.name
              FROM pay_run_income pri
              JOIN wage_code wc ON wc.id = pri.wage_code_id
             WHERE pri.pay_run_id = :prid
             ORDER BY wc.code
        """),
        {"prid": str(pr["pay_run_id"])},
    )
    wage_items = [
        WageItem(
            code=str(r["code"]),
            name=str(r["name"]),
            amount=Decimal(str(r["calculated_amount"])),
            is_taxable=Decimal(str(r["tax_base_amount"])) > 0,
        )
        for r in items_rows.mappings()
    ]

    # --- 5. Levonások (pay_run_deduction) — opcionális, lehet üres ---
    deds_rows = await session.execute(
        text("""
            SELECT prd.calculated_amount, wc.code, wc.name
              FROM pay_run_deduction prd
              JOIN wage_code wc ON wc.id = prd.wage_code_id
             WHERE prd.pay_run_id = :prid
        """),
        {"prid": str(pr["pay_run_id"])},
    )
    other_deductions = [
        Deduction(
            code=str(r["code"]),
            name=str(r["name"]),
            amount=Decimal(str(r["calculated_amount"])),
        )
        for r in deds_rows.mappings()
    ]

    # --- 6. Aggregátumokból összeállítás ---
    gross_total = Decimal(str(calc["consolidated_income"]))
    tax_base_pre_credit = Decimal(str(calc["consolidated_tax_base"]))
    family_used = Decimal(str(calc["family_allowance_used"]))
    severely_disabled = Decimal(str(calc["severely_disabled_credit"]))
    newlywed = Decimal(str(calc["newlywed_credit"]))
    mother_of_four = Decimal(str(calc["mother_of_four_credit"]))

    # A `consolidated_tax_base` a kedvezmény ELŐTTI alap (engine konvenció).
    # A kedvezmény-levonás után számolódik az SZJA. Az adóalap nem mehet 0 alá.
    total_credits = family_used + severely_disabled + newlywed + mother_of_four
    tax_base = max(tax_base_pre_credit - total_credits, Decimal("0"))

    # SZJA = 15% × kedvezménnyel csökkentett adóalap
    szja = (tax_base * SZJA_RATE).quantize(Decimal("1"))
    tbj = (gross_total * TBJ_RATE).quantize(Decimal("1"))
    szocho = (gross_total * SZOCHO_RATE).quantize(Decimal("1"))
    net_payable = gross_total - szja - tbj - sum(
        (d.amount for d in other_deductions), Decimal("0")
    )

    # Kedvezmények listájának építése (ami nem 0)
    credits: list[CreditItem] = []
    if family_used > 0:
        credits.append(CreditItem(
            name="Családi kedvezmény",
            base_amount=family_used,
            applied_amount=family_used,
        ))
    if severely_disabled > 0:
        credits.append(CreditItem(
            name="Súlyos fogyatékos kedvezmény",
            base_amount=severely_disabled,
            applied_amount=severely_disabled,
        ))
    if newlywed > 0:
        credits.append(CreditItem(
            name="Első házasok kedvezménye",
            base_amount=newlywed,
            applied_amount=newlywed,
        ))
    if mother_of_four > 0:
        credits.append(CreditItem(
            name="4+ gyermekes anyák kedvezménye",
            base_amount=mother_of_four,
            applied_amount=mother_of_four,
        ))

    # Adó/járulék-tétellista
    deductions = [
        Deduction(code="SZJA", name="Személyi jövedelemadó (előleg)",
                  rate=SZJA_RATE, base_amount=tax_base, amount=szja),
        Deduction(code="TBJ", name="TB-járulék (egészségbizt. + nyugdíj + munkaerőpiaci)",
                  rate=TBJ_RATE, base_amount=gross_total, amount=tbj),
    ]

    # --- 7. Period — tényleges ledolgozott napok/órák a time_entries-ből ---
    # A havi munkanapok (hétfő-péntek) a naptárból; a tényleges ledolgozott
    # napokat/órákat a jelenléti összesítő (time_entry clock-párok) adja.
    # Ha a jelenléti adat hiányzik/hibás, a bérlap NE bukjon — fallback a havi
    # munkanapszámra (8 óra/nap).
    working_days_in_month = sum(
        1 for dd in range(1, calendar.monthrange(year, month)[1] + 1)
        if date(year, month, dd).weekday() < 5
    )
    actual_working_days = working_days_in_month
    actual_hours = Decimal(working_days_in_month) * Decimal("8")
    try:
        from payroll_api.services.timesheet.timesheet_assembly import assemble_timesheet
        ts = await assemble_timesheet(session, employee_id, year, month)
        actual_working_days = ts.days_worked
        actual_hours = ts.total_worked_hours
    except Exception:
        pass  # jelenléti adat nélkül marad a naptári fallback

    period = Period(
        year=year, month=month,
        working_days_in_month=working_days_in_month,
        actual_working_days=actual_working_days,
        actual_hours=actual_hours,
    )

    # Cég-cím a company address-oszlopaiból (irányítószám város, utca házszám.)
    comp_addr_parts = [p for p in [erow["company_postal_code"], erow["company_city"]] if p]
    if erow["company_street"]:
        street = erow["company_street"]
        if erow["company_house"]:
            street += f" {erow['company_house']}."
        comp_addr_parts.append(street)
    employer = Employer(
        name=str(erow["company_name"]),
        address=" ".join(comp_addr_parts),
        tax_number=str(erow["company_tax"] or ""),
    )

    full_name = f"{erow['last_name']} {erow['first_name']}"
    employee = Employee(
        full_name=full_name,
        personnel_number=str(erow["personnel_number"] or ""),
        tax_id=str(erow["tax_id"] or ""),
        taj=str(erow["social_security_id"] or "").replace("-", ""),
        birth_date=erow["birth_date"],
        employment_kind=_employment_kind_hu(pr["employment_kind"]),
        employment_start=pr["employment_start"],
    )

    return Payslip(
        employer=employer,
        employee=employee,
        period=period,
        wage_items=wage_items,
        credits=credits,
        deductions=deductions,
        other_deductions=other_deductions,
        gross_total=gross_total,
        tax_base=tax_base,
        contribution_base=gross_total,
        szja=szja,
        tbj=tbj,
        szocho=szocho,
        net_payable=net_payable,
        paid_absence_amount=Decimal(str(calc["paid_absence_amount"] or 0)),
        payment_date=pr["payment_date"],
    )

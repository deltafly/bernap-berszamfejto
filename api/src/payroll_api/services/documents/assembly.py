"""Dokumentum-adatok összeállítása a DB-ből.

Egyetlen `DocumentContext`-et készít, ami minden lehetséges adatot tartalmaz.
A template-ek azt használják, ami a saját szövegükhöz kell.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .registry import DocumentTypeInfo


# ============================================================================
# Sub-dataclassok
# ============================================================================

@dataclass
class CompanyInfo:
    name: str
    tax_number: str
    company_registration_number: Optional[str] = None
    address: Optional[str] = None
    representative_name: Optional[str] = None  # cégjegyzésre jogosult
    representative_title: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None


@dataclass
class EmployeeInfo:
    full_name: str
    last_name: str
    first_name: str
    birth_name: Optional[str]
    birth_place: Optional[str]
    birth_date: Optional[date]
    mother_name: Optional[str]
    tax_id: str
    taj: str
    address: Optional[str] = None
    nationality: str = "magyar"
    personnel_number: Optional[str] = None


@dataclass
class EmploymentInfo:
    kind: str               # magyar megjelenítés
    feor_code: Optional[str]
    job_title: Optional[str]
    weekly_hours: Optional[Decimal]
    start_date: Optional[date]
    end_date: Optional[date]
    workplace: Optional[str]
    agreed_wage: Optional[Decimal]
    income_type: str        # 'monthly_salary' / 'hourly_wage' magyarul
    payment_method: str
    bank_account_number: Optional[str]
    is_indefinite: bool = True   # határozatlan / határozott
    probation_period_months: Optional[int] = None  # próbaidő


@dataclass
class PayHistoryItem:
    year: int
    month: int
    gross_total: Decimal
    net_payable: Decimal
    label_hu: str  # "2026. február"


@dataclass
class DocumentContext:
    """Egy dokumentum összes lehetséges adata."""
    document_type: DocumentTypeInfo
    issue_date: date              # a dokumentum kiállításának napja
    issue_place: str = "Budapest"  # default

    company: Optional[CompanyInfo] = None
    employee: Optional[EmployeeInfo] = None
    employment: Optional[EmploymentInfo] = None
    pay_history: list[PayHistoryItem] = field(default_factory=list)

    # Szabad-formátumú extra mezők (purpose-of-issuance, custom_clauses, etc.)
    extras: dict = field(default_factory=dict)

    @property
    def issue_date_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        d = self.issue_date
        return f"{d.year}. {months[d.month - 1]} {d.day}."

    @property
    def total_pay_history_gross(self) -> Decimal:
        return sum((p.gross_total for p in self.pay_history), Decimal("0"))

    @property
    def total_pay_history_net(self) -> Decimal:
        return sum((p.net_payable for p in self.pay_history), Decimal("0"))

    @property
    def avg_monthly_net(self) -> Decimal:
        if not self.pay_history:
            return Decimal("0")
        return (self.total_pay_history_net / len(self.pay_history)).quantize(Decimal("1"))


# ============================================================================
# Magyar megjelenítés-mappingek
# ============================================================================

_EMPLOYMENT_KIND_HU = {
    "foglalkozas_fo": "munkaviszony (főállás)",
    "foglalkozas_mellek": "munkaviszony (mellékfoglalkozású)",
    "foglalkozas_nyugdijas": "nyugdíjas munkaviszony",
    "megbizas": "megbízási jogviszony",
    "tartos_megbizas": "tartós megbízási jogviszony",
    "egyeni_vallalkozo": "egyéni vállalkozó",
    "tarsas_vallalkozo": "társas vállalkozó",
    "alkalmi_munka": "alkalmi munka",
    "egyszerusitett_fogl": "egyszerűsített foglalkoztatás",
    "ekho": "EKHO szerinti",
    "diakszovetkezet": "diákszövetkezeti",
}

_INCOME_TYPE_HU = {
    "monthly_salary": "havi bér",
    "hourly_wage": "órabér",
    "entrepreneur_withdrawal": "vállalkozói kivét",
}

_PAYMENT_METHOD_HU = {
    "bank_transfer": "banki átutalás",
    "cash": "készpénz",
    "postal": "postai utalvány",
}


def _hu_month(year: int, month: int) -> str:
    months = ["január", "február", "március", "április", "május", "június",
              "július", "augusztus", "szeptember", "október", "november", "december"]
    return f"{year}. {months[month - 1]}"


# ============================================================================
# Számolási segéd (konzisztens a többi listával)
# ============================================================================

_SZJA_RATE = Decimal("0.15")
_TBJ_RATE = Decimal("0.185")


def _net_from_calc(gross: Decimal, tax_base: Decimal,
                   family: Decimal, sev: Decimal, newl: Decimal,
                   young: Decimal, young_mother: Decimal,
                   mother4: Decimal) -> Decimal:
    total_credits = family + sev + newl + young + young_mother + mother4
    szja_gross = tax_base * _SZJA_RATE
    szja = max(Decimal("0"), szja_gross - total_credits * _SZJA_RATE)
    szja = szja.quantize(Decimal("1"))
    tbj = (gross * _TBJ_RATE).quantize(Decimal("1"))
    return (gross - szja - tbj).quantize(Decimal("1"))


# ============================================================================
# Fő összeállító
# ============================================================================

async def assemble_document_context(
    session: AsyncSession,
    document_type: DocumentTypeInfo,
    employee_id: UUID,
    employment_id: Optional[UUID] = None,
    issue_date: Optional[date] = None,
    issue_place: str = "Budapest",
    extras: Optional[dict] = None,
) -> DocumentContext:
    """A megadott dokumentum-típushoz minden szükséges adatot összegyűjt
    a DB-ből, és visszaad egy `DocumentContext`-et."""

    # 1. Employee + company
    emp_row = await session.execute(text("""
        SELECT
          e.id, e.last_name, e.first_name, e.birth_name, e.birth_place,
          e.birth_date, e.mother_name, e.tax_id, e.social_security_id,
          e.permanent_postal_code, e.permanent_city,
          e.permanent_street_name, e.permanent_house_number,
          e.nationality_2012, e.personnel_number,
          c.id AS company_id, c.name AS company_name, c.tax_number,
          c.company_registry_number,
          c.address_postal_code AS c_zip, c.address_city AS c_city,
          c.address_street_name AS c_street, c.address_house_number AS c_house,
          c.email AS c_email, c.phone AS c_phone
          FROM employee e
          JOIN company c ON c.id = e.company_id
         WHERE e.id = :eid
    """), {"eid": str(employee_id)})
    erow = emp_row.mappings().first()
    if not erow:
        from .registry import DocumentNotFound
        raise DocumentNotFound(f"Dolgozó nem található: {employee_id}")

    # Cég-cím
    company_address_parts = []
    if erow["c_zip"]:
        company_address_parts.append(erow["c_zip"])
    if erow["c_city"]:
        company_address_parts.append(erow["c_city"])
    if erow["c_street"]:
        s = erow["c_street"]
        if erow["c_house"]:
            s = f"{s} {erow['c_house']}."
        company_address_parts.append(s)
    company_address = " ".join(company_address_parts) if company_address_parts else None

    # Dolgozó-cím
    emp_address_parts = []
    if erow["permanent_postal_code"]:
        emp_address_parts.append(erow["permanent_postal_code"])
    if erow["permanent_city"]:
        emp_address_parts.append(erow["permanent_city"])
    if erow["permanent_street_name"]:
        s = erow["permanent_street_name"]
        if erow["permanent_house_number"]:
            s = f"{s} {erow['permanent_house_number']}."
        emp_address_parts.append(s)
    emp_address = " ".join(emp_address_parts) if emp_address_parts else None

    company = CompanyInfo(
        name=erow["company_name"],
        tax_number=erow["tax_number"] or "",
        company_registration_number=erow["company_registry_number"],
        address=company_address,
        representative_name=None,
        representative_title="cégszerű aláírás",
        contact_email=erow["c_email"],
        contact_phone=erow["c_phone"],
    )

    employee = EmployeeInfo(
        full_name=f"{erow['last_name']} {erow['first_name']}",
        last_name=erow["last_name"],
        first_name=erow["first_name"],
        birth_name=erow["birth_name"],
        birth_place=erow["birth_place"],
        birth_date=erow["birth_date"],
        mother_name=erow["mother_name"],
        tax_id=erow["tax_id"] or "",
        taj=str(erow["social_security_id"] or "").replace("-", "").replace(" ", ""),
        address=emp_address,
        nationality="magyar" if (erow["nationality_2012"] or "HU") == "HU"
                              else (erow["nationality_2012"] or "magyar"),
        personnel_number=erow["personnel_number"],
    )

    # 2. Employment (ha kell)
    employment: Optional[EmploymentInfo] = None
    if document_type.requires_employment:
        if employment_id:
            empq = await session.execute(text("""
                SELECT em.* FROM employment em
                 WHERE em.id = :emid AND em.employee_id = :eid
            """), {"emid": str(employment_id), "eid": str(employee_id)})
        else:
            empq = await session.execute(text("""
                SELECT em.* FROM employment em
                 WHERE em.employee_id = :eid
                 ORDER BY (em.end_date IS NULL) DESC, em.start_date DESC
                 LIMIT 1
            """), {"eid": str(employee_id)})
        emrow = empq.mappings().first()
        if emrow:
            # Az employment-en lehet hogy nincs job_title / workplace mező a sémában
            cols = emrow.keys()
            employment = EmploymentInfo(
                kind=_EMPLOYMENT_KIND_HU.get(emrow["kind"], emrow["kind"]),
                feor_code=emrow.get("feor_code") or emrow.get("feor08_code"),
                job_title=emrow.get("job_title") if "job_title" in cols else None,
                weekly_hours=emrow["weekly_hours"],
                start_date=emrow["start_date"],
                end_date=emrow["end_date"],
                workplace=emrow.get("workplace_address") if "workplace_address" in cols else None,
                agreed_wage=emrow["agreed_wage"],
                income_type=_INCOME_TYPE_HU.get(emrow["income_type"], emrow["income_type"]),
                payment_method=_PAYMENT_METHOD_HU.get(emrow["payment_method"], emrow["payment_method"]),
                bank_account_number=emrow["bank_account_number"],
                is_indefinite=emrow["end_date"] is None,
                probation_period_months=(emrow.get("probation_period_months")
                                         if "probation_period_months" in cols else None),
            )

    # 3. Pay-history (ha kell)
    pay_history: list[PayHistoryItem] = []
    if document_type.needs_pay_history > 0:
        rows = await session.execute(text("""
            SELECT
              pr.period_year, pr.period_month,
              prc.consolidated_income, prc.consolidated_tax_base,
              prc.family_allowance_used, prc.severely_disabled_credit,
              prc.newlywed_credit, prc.young_under_25_credit,
              prc.young_mother_under_30_credit, prc.mother_of_four_credit
              FROM pay_run pr
              JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
              JOIN employment em ON em.id = pr.employment_id
             WHERE em.employee_id = :eid
               AND prc.revision = (
                 SELECT MAX(revision) FROM pay_run_calculation
                  WHERE pay_run_id = pr.id
               )
             ORDER BY pr.period_year DESC, pr.period_month DESC
             LIMIT :n
        """), {"eid": str(employee_id), "n": document_type.needs_pay_history})

        for r in rows.mappings():
            gross = Decimal(str(r["consolidated_income"]))
            net = _net_from_calc(
                gross,
                Decimal(str(r["consolidated_tax_base"])),
                Decimal(str(r["family_allowance_used"])),
                Decimal(str(r["severely_disabled_credit"])),
                Decimal(str(r["newlywed_credit"])),
                Decimal(str(r["young_under_25_credit"])),
                Decimal(str(r["young_mother_under_30_credit"])),
                Decimal(str(r["mother_of_four_credit"])),
            )
            pay_history.append(PayHistoryItem(
                year=r["period_year"],
                month=r["period_month"],
                gross_total=gross,
                net_payable=net,
                label_hu=_hu_month(r["period_year"], r["period_month"]),
            ))
        # Visszaforgatva ascending sorrendbe a megjelenítéshez
        pay_history.reverse()

    return DocumentContext(
        document_type=document_type,
        issue_date=issue_date or date.today(),
        issue_place=issue_place,
        company=company,
        employee=employee,
        employment=employment,
        pay_history=pay_history,
        extras=extras or {},
    )


def _format_address(zip_code: Optional[str], city: Optional[str],
                    street: Optional[str]) -> Optional[str]:
    parts = [p for p in [zip_code, city, street] if p]
    if not parts:
        return None
    return " ".join(parts)

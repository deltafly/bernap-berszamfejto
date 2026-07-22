"""M30 munkáltatói éves jövedelemigazolás ÁNYK-export.

A NAV az M30-at egyszerűsített IMP-formátumban fogadja a 2353-as
nyomtatványra felépítve. Az adóév végén jan 31-ig minden alkalmazottért,
illetve kilépéskor a kilépést követő 30 napon belül a munkavállalóért.

Output: ÁNYK importálható .imp fájl.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .imp_writer import ImpWriter


@dataclass
class M30EmployeeData:
    """Egy dolgozó M30-os adatai."""
    tax_id: str                    # 10-jegyű
    full_name: str
    address: str
    period_from: date
    period_to: date

    # Jövedelem-aggregátumok
    gross_total: Decimal           # Bruttó munkabér
    nontaxable_benefits: Decimal   # Adómentes (tax_free) cafeteria — NEM a SZÉP/béren kívüli
    taxable_total: Decimal         # Adóköteles összes (gross_total fő része)

    # Adóelőleg-levonások
    szja_advance: Decimal          # Levont SZJA-előleg
    tbj: Decimal                   # Levont TBJ
    # A 25M30 ÁNYK-lap a nevet vezeték-/utónévre, a címet irányítószám/város
    # bontásban kéri (külön fid-ek), ezért a strukturált tagokat is tartjuk.
    last_name: str = ""
    first_name: str = ""
    postal_code: str = ""
    city: str = ""
    family_credit_used: Decimal = Decimal("0")
    young_under_25_credit: Decimal = Decimal("0")
    young_mother_credit: Decimal = Decimal("0")
    first_marriage_credit: Decimal = Decimal("0")
    mother_of_four_credit: Decimal = Decimal("0")
    disability_credit: Decimal = Decimal("0")


@dataclass
class M30Submission:
    company_tax_number: str        # 8-1-2 formátum (pl. 12345678-2-43)
    company_name: str
    company_address: str
    tax_year: int
    employees: list[M30EmployeeData] = field(default_factory=list)
    is_partial_year: bool = False  # ha True: kilépéses (csonka évi)
    company_postal_code: str = ""  # munkáltató címe — irányítószám (külön fid)
    company_city: str = ""         # munkáltató címe — város (külön fid)


# ============================================================================
# Aggregator
# ============================================================================

async def assemble_m30_submission(
    session: AsyncSession,
    company_id: UUID,
    tax_year: int,
    employee_ids: Optional[list[UUID]] = None,
    is_partial_year: bool = False,
    period_from: Optional[date] = None,
    period_to: Optional[date] = None,
) -> M30Submission:
    """A megadott időszakra (alapból a teljes adóév) gyűjti össze
    az M30-as adatokat.

    Ha is_partial_year=True és period_from/to meg van adva, akkor
    kilépéses (csonka évi) M30-at generál.
    """
    crow = await session.execute(text("""
        SELECT
          c.name, c.tax_number,
          c.address_postal_code, c.address_city,
          c.address_street_name, c.address_house_number
          FROM company c WHERE c.id = :cid
    """), {"cid": str(company_id)})
    c = crow.mappings().first()
    if not c:
        raise ValueError(f"Company nem található: {company_id}")

    addr_parts = [p for p in [c["address_postal_code"], c["address_city"]] if p]
    if c["address_street_name"]:
        s = c["address_street_name"]
        if c["address_house_number"]:
            s += f" {c['address_house_number']}."
        addr_parts.append(s)
    company_address = " ".join(addr_parts)

    # Időszak
    if period_from is None:
        period_from = date(tax_year, 1, 1)
    if period_to is None:
        period_to = date(tax_year, 12, 31)

    # Dolgozói szűrés
    where_emp = ""
    params = {"cid": str(company_id), "p_from": period_from, "p_to": period_to}
    if employee_ids:
        where_emp = "AND e.id = ANY(:eids::uuid[])"
        params["eids"] = [str(e) for e in employee_ids]

    rows = await session.execute(text(f"""
        SELECT
          e.id AS employee_id,
          e.tax_id, e.last_name, e.first_name,
          e.permanent_postal_code AS address_postal_code,
          e.permanent_city        AS address_city,
          e.permanent_street_name AS address_street_name,
          e.permanent_house_number AS address_house_number,
          COALESCE(SUM(prc.consolidated_income), 0) AS gross_total,
          -- M30 = éves jövedelemigazolás → a ténylegesen levont SZJA-t jelenti.
          COALESCE(SUM(prc.withheld_tax_advance), 0) AS szja,
          -- A TBJ-nek nincs aggregát oszlopa; a 4 komponens összege.
          COALESCE(SUM(prc.pension_contribution + prc.health_insurance_in_kind
                       + prc.health_insurance_cash + prc.labor_market_contribution), 0) AS tbj,
          COALESCE(SUM(prc.family_allowance_used), 0) AS family_credit,
          -- Adómentes juttatások (M30 "ADOMENTES_JUTT"): KIZÁRÓLAG a tax_free
          -- kategóriájú cafeteria. A béren kívüli (SZÉP, fringe_benefit) és az
          -- egyes meghatározott (specified) juttatás NEM adómentes — azokat a
          -- munkáltató 08-as bevallása viszi, az M30-on nem szerepelnek.
          -- Korrelált al-lekérdezés, hogy ne fanolja ki a fenti SUM-okat.
          COALESCE((
            SELECT SUM(cp.gross_amount)
              FROM cafeteria_payment cp
              JOIN cafeteria_allocation ca ON ca.id = cp.cafeteria_allocation_id
              JOIN cafeteria_element ce ON ce.id = ca.cafeteria_element_id
             WHERE ca.employee_id = e.id
               AND ce.tax_category = 'tax_free'
               AND cp.payment_date BETWEEN :p_from AND :p_to
          ), 0) AS nontaxable_benefits
          FROM employee e
          LEFT JOIN employment em ON em.employee_id = e.id
          LEFT JOIN pay_run pr ON pr.employment_id = em.id
            AND DATE(MAKE_DATE(pr.period_year, pr.period_month, 1)) BETWEEN :p_from AND :p_to
          LEFT JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
            AND prc.revision = (SELECT MAX(revision) FROM pay_run_calculation WHERE pay_run_id = pr.id)
         WHERE e.company_id = :cid {where_emp}
         GROUP BY e.id, e.tax_id, e.last_name, e.first_name,
                  e.permanent_postal_code, e.permanent_city,
                  e.permanent_street_name, e.permanent_house_number
         HAVING COALESCE(SUM(prc.consolidated_income), 0) > 0
    """), params)

    employees: list[M30EmployeeData] = []
    for r in rows.mappings():
        emp_addr_parts = [p for p in [r["address_postal_code"], r["address_city"]] if p]
        if r["address_street_name"]:
            ss = r["address_street_name"]
            if r["address_house_number"]:
                ss += f" {r['address_house_number']}."
            emp_addr_parts.append(ss)

        gross = Decimal(str(r["gross_total"] or 0))
        szja = Decimal(str(r["szja"] or 0))
        tbj = Decimal(str(r["tbj"] or 0))
        nontaxable = Decimal(str(r["nontaxable_benefits"] or 0))

        employees.append(M30EmployeeData(
            tax_id=r["tax_id"],
            full_name=f"{r['last_name']} {r['first_name']}",
            address=" ".join(emp_addr_parts),
            last_name=r["last_name"] or "",
            first_name=r["first_name"] or "",
            postal_code=str(r["address_postal_code"] or ""),
            city=str(r["address_city"] or ""),
            period_from=period_from,
            period_to=period_to,
            gross_total=gross,
            nontaxable_benefits=nontaxable,
            taxable_total=gross,
            szja_advance=szja,
            tbj=tbj,
            family_credit_used=Decimal(str(r["family_credit"] or 0)),
        ))

    return M30Submission(
        company_tax_number=c["tax_number"] or "",
        company_name=c["name"],
        company_address=company_address,
        company_postal_code=str(c["address_postal_code"] or ""),
        company_city=str(c["address_city"] or ""),
        tax_year=tax_year,
        employees=employees,
        is_partial_year=is_partial_year,
    )


# ============================================================================
# IMP-output
# ============================================================================

def submission_to_imp(submission: M30Submission) -> bytes:
    """Az M30-as adatokat ÁNYK importálható IMP-fájllá konvertálja.

    VALÓDI ÁNYK mezőazonosítókkal (fid) — a hivatalos NAV 25M30 template-ből
    (`NAV_25M30_1_0.tem.enyk`) + kitöltési útmutató párosból visszafejtve
    (korrekt-by-construction, NEM tipp). A korábbi fejlesztői mnemonikok
    (`MUNKALTATO_ADOSZAM`, `BRUTTO_OSSZESEN`, `M30_DOLGOZO_…`…) SOHA nem
    importáltak volna ÁNYK-ba.

    Lapok (a 25M30 magánszemélyenkénti igazolás):
      - `25M30` főlap (fid `0A0001…`): azonosító adatok + I. összevont adóalapba
        tartozó jövedelmek (1., 22. sor) + levont adóelőleg (65. sor).
      - `01` lap (fid `0B0001…`): IV. kedvezmények (606/608/609/610/611/612. sor).

    Az M30 SZJA-jövedelemigazolás → a levont társadalombiztosítási járuléknak és az
    adómentes juttatásnak NINCS önálló összesítő sora a formon (a járulék csak a V.
    havi-bontású táblában szerepel), ezért azokat itt nem emitáljuk.

    ⚠️ ÁNYK-VALIDATION PENDING — a fid-ek és lapnevek a template-ből egyértelműek,
    de a TÖBB magánszemély egy IMP-fájlon belüli szerializációja (ismételt
    `[B]25M30`/`[B]01` lap-példányok) csak ÁNYK-ból exportált kontroll `.imp`-pel
    erősíthető meg véglegesen. Mivel az M30-at személyenként adják ki, éles
    használatban dolgozónként külön fájl is generálható.

    Returns: Win-1250 kódolt IMP-fájl bytes.
    """
    writer = ImpWriter(barcode="0000000001")
    emp_tax_number = submission.company_tax_number.replace("-", "")

    for emp in submission.employees:
        # === 25M30 főlap — azonosítás + jövedelmek (fid 0A0001…) ===
        m = writer.new_sheet("25M30")
        m.add("0A0001C001A", submission.company_name)        # munkáltató neve
        m.add("0A0001C002A", emp_tax_number)                 # munkáltató adószáma
        m.add("0A0001C003A", submission.company_postal_code) # munkáltató cím — irányítószám
        m.add("0A0001C004A", submission.company_city)        # munkáltató cím — város
        m.add("0A0001C005A", emp.tax_id)                     # dolgozó adóazonosító jele
        m.add("0A0001C007A", emp.last_name)                  # dolgozó (vezeték)neve
        m.add("0A0001C008A", emp.first_name)                 # dolgozó utóneve
        m.add("0A0001C014A", emp.postal_code)                # dolgozó cím — irányítószám
        m.add("0A0001C015A", emp.city)                       # dolgozó cím — város
        # I. Összevont adóalapba tartozó jövedelmek
        m.add("0A0001D0001DA", emp.gross_total)              # 1. sor: munkaviszonyból szárm. bérjövedelem (d)
        m.add("0A0001D0022DA", emp.taxable_total)            # 22. sor: összevont adóalapba tartozó jöv. összege (d)
        # Levont adóelőleg
        m.add("0A0001E0065BA", emp.szja_advance)             # 65. sor: levont adóelőleg összege

        # === 01 lap — IV. kedvezmények (fid 0B0001…) ===
        credits = (
            emp.mother_of_four_credit + emp.young_under_25_credit
            + emp.young_mother_credit + emp.disability_credit
            + emp.first_marriage_credit + emp.family_credit_used
        )
        if credits > 0:
            c = writer.new_sheet("01")
            c.add("0B0001C0606BA", emp.mother_of_four_credit)   # 606: négy+ gyermekes anyák kedv.
            c.add("0B0001C0608BA", emp.young_under_25_credit)   # 608: 25 év alatti fiatalok kedv.
            c.add("0B0001C0609BA", emp.young_mother_credit)     # 609: 30 év alatti anyák kedv.
            c.add("0B0001C0610BA", emp.disability_credit)       # 610: súlyos fogyatékosság (személyi) kedv.
            c.add("0B0001C0611BA", emp.first_marriage_credit)   # 611: első házasok kedv.
            c.add("0B0001C0612BA", emp.family_credit_used)      # 612: családi kedvezmény

    return writer.to_bytes()

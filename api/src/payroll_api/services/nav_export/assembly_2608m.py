"""2608M bevallás összeállítása valódi pay_run snapshot-okból.

A `services/nav_export/forms/form_2608m.py` definiálja az
`Form2608EmployeeLine` adatszerkezetet. Ez a modul tölti fel azt
a `pay_run_calculation` aggregátumokból, és a teljes ÁNYK-importálható
IMP-fájlt visszaadja.

Egy hónapra egy cég-szintű 2608M bevallás készül, dolgozók = jogviszonyok.
"""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .forms import (
    Form2608Employer, Form2608Period, Form2608EmployeeLine,
    generate_2608m,
)


# A magyar `employment.kind` enum → 2608M jogviszony-kód mapping
# Forrás: NAV 2608M kitöltési útmutató 2026
_EMPLOYMENT_KIND_TO_2608_CODE = {
    "foglalkozas_fo":        "20",   # munkaviszony, főfoglalkozás
    "foglalkozas_mellek":    "21",   # munkaviszony, mellékfoglalkozású
    "foglalkozas_nyugdijas": "22",   # nyugdíjas munkaviszony
    "megbizas":              "30",   # megbízási jogviszony
    "tartos_megbizas":       "31",   # tartós megbízási — ÚJ 2026
    "egyeni_vallalkozo":     "40",
    "tarsas_vallalkozo":     "41",
    "alkalmi_munka":         "50",
    "egyszerusitett_fogl":   "51",
    "ekho":                  "60",
    "diakszovetkezet":       "70",
}


# Magyar járulék-kulcsok 2026 — egyéni levont
# A 2020.07.01 óta hatályos EGYSÉGES 18,5%-os társadalombiztosítási járulékot a
# 2608M-09-02 lap egy összegben kéri (a generátor számolja a járulékalapból),
# ezért itt nincs külön nyugdíj/egészségbiztosítási/munkaerőpiaci kulcs.
_SZOCHO_RATE = Decimal("0.13")
_SZJA_RATE = Decimal("0.15")


class Form2608AssemblyError(Exception):
    pass


async def assemble_2608m_lines(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> list[Form2608EmployeeLine]:
    """A pay_run_calculation snapshot-okból tölti az employee-sorokat.

    Egy sor = egy jogviszony × hónap. A NAV-bevallás ezeket gyűjti össze
    a havi 2608M-be.
    """
    rows = await session.execute(text("""
        SELECT
          e.tax_id, e.social_security_id, e.last_name, e.first_name,
          e.birth_name, e.mother_name, e.birth_date,
          em.kind AS employment_kind, em.feor_code, em.start_date AS emp_start,
          em.end_date AS emp_end,
          prc.consolidated_income, prc.regular_income, prc.non_regular_income,
          prc.in_kind_benefit, prc.consolidated_tax_base,
          prc.family_allowance_used, prc.family_contribution_credit_used,
          prc.severely_disabled_credit, prc.newlywed_credit,
          prc.young_under_25_credit, prc.young_mother_under_30_credit,
          prc.mother_of_four_credit, prc.other_credits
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

    lines: list[Form2608EmployeeLine] = []
    for r in rows.mappings():
        gross = Decimal(str(r["consolidated_income"] or 0))
        tax_base = Decimal(str(r["consolidated_tax_base"] or 0))
        family_used = Decimal(str(r["family_allowance_used"] or 0))
        sev_disabled = Decimal(str(r["severely_disabled_credit"] or 0))
        newlywed = Decimal(str(r["newlywed_credit"] or 0))
        young = Decimal(str(r["young_under_25_credit"] or 0))
        young_mother = Decimal(str(r["young_mother_under_30_credit"] or 0))
        mother_of_four = Decimal(str(r["mother_of_four_credit"] or 0))
        other_credits = Decimal(str(r["other_credits"] or 0))
        # 2 + 3 gyermekes anyák kedvezménye (2025. évi XIV-XV. tv.). A DB-oszlopok
        # az `sql/023_mother_two_three_columns.sql` migrációval kerülnek be a
        # `pay_run_calculation`-ba. Ha az oszlop még nem létezik (régebbi adatbázis),
        # a `r.get(..., 0)` szintaxis defenzíven 0-t ad.
        mother_of_two = Decimal(str(r.get("mother_of_two_credit", 0) or 0))
        mother_of_three = Decimal(str(r.get("mother_of_three_credit", 0) or 0))

        # SZJA-előleg számolása (konzisztens a többi listával).
        # Tartalmaz minden személyi kedvezményt: family + severely_disabled + newlywed
        # + young (Szja 29/F §) + young_mother (29/D §) + 2/3/4-gyermekes anya + egyéb.
        total_credits = (
            family_used + sev_disabled + newlywed + young + young_mother
            + mother_of_two + mother_of_three + mother_of_four + other_credits
        )
        szja_gross = tax_base * _SZJA_RATE
        szja = max(Decimal("0"), szja_gross - total_credits * _SZJA_RATE)
        szja = szja.quantize(Decimal("1"))

        # Egyéni TB-járulékot (egységes 18,5%) a 2608M-09-02 generátor számolja a
        # járulékalapból (consolidated_income) + a családi járulékkedvezmény alapjából
        # (family_contribution_credit_used) — itt nem bontjuk szét rész-kulcsokra.

        # Foglalkoztatói
        szocho = (gross * _SZOCHO_RATE).quantize(Decimal("1"))

        kind_code = _EMPLOYMENT_KIND_TO_2608_CODE.get(r["employment_kind"], "20")

        lines.append(Form2608EmployeeLine(
            tax_id=r["tax_id"] or "",
            taj=str(r["social_security_id"] or "").replace("-", "").replace(" ", ""),
            last_name=r["last_name"] or "",
            first_name=r["first_name"] or "",
            birth_name=r["birth_name"],
            mother_name=r["mother_name"],
            birth_date=r["birth_date"],

            employment_kind_code=kind_code,
            feor08_code=r["feor_code"],
            insurance_start_date=r["emp_start"],
            insurance_end_date=r["emp_end"],

            consolidated_income=gross,
            regular_income=Decimal(str(r["regular_income"] or 0)),
            non_regular_income=Decimal(str(r["non_regular_income"] or 0)),
            in_kind_benefit=Decimal(str(r["in_kind_benefit"] or 0)),

            consolidated_tax_base=tax_base,
            family_allowance_used=family_used,
            family_contribution_credit_used=Decimal(str(r["family_contribution_credit_used"] or 0)),
            young_under_25_credit=young,
            young_mother_under_30_credit=young_mother,
            mother_of_two_credit=mother_of_two,
            mother_of_three_credit=mother_of_three,
            mother_of_four_credit=mother_of_four,
            severely_disabled_credit=sev_disabled,
            newlywed_credit=newlywed,
            other_credits=other_credits,
            withheld_tax_advance=szja,

            szocho=szocho,

            is_long_term_commission=(r["employment_kind"] == "tartos_megbizas"),
        ))

    return lines


async def assemble_2608m_imp(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> tuple[bytes, int]:
    """A teljes 2608M ÁNYK-IMP fájlt összeállítja a DB-ből.

    Visszaad: (imp_bytes, employee_count)
    """
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise Form2608AssemblyError(f"Cég nem található: {company_id}")
    if not crow["tax_number"]:
        raise Form2608AssemblyError("A cég adószáma hiányzik")

    employer = Form2608Employer(
        tax_number=crow["tax_number"],
        name=crow["name"],
        contact_email=None,
    )
    period = Form2608Period(year=year, month=month)
    lines = await assemble_2608m_lines(session, company_id, year, month)

    if not lines:
        raise Form2608AssemblyError(
            f"Nincs számfejtés a {year}.{month:02d} hónapra a 2608M bevalláshoz"
        )

    imp_bytes = generate_2608m(employer, period, lines)
    return imp_bytes, len(lines)

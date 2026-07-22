"""26T1041 be- és kilépés-bejelentő összeállítása valódi `employment` rekordokból.

A NAV-felé minden új jogviszonyt (és minden megszűnést) **8 napon belül**
be kell jelenteni a 26T1041 nyomtatványon. Ez a service megkeresi az
adott időszakban (pl. utóbbi 30 nap) történt eseményeket és összeállít
egy IMP-fájlt.

Két alapvető használati eset:
  - "Mit kell még bejelentenem?" — a nem-elküldött belépéseket/kilépéseket
  - "Generáld a fájlt egy adott személyre" — egy konkrét bejelentés
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .forms import T1041Employer, T1041Person, T1041Entry, generate_26t1041


# Magyar `employment.kind` enum → 26T1041 jogviszony-kód
# Forrás: NAV 26T1041 kitöltési útmutató 2026
_EMPLOYMENT_KIND_TO_T1041_CODE = {
    "foglalkozas_fo":        "1101",  # munkaviszony, főfoglalkozás
    "foglalkozas_mellek":    "1102",  # munkaviszony, mellékfoglalkozású
    "foglalkozas_nyugdijas": "1103",  # nyugdíjas munkaviszony
    "megbizas":              "1201",  # megbízási jogviszony
    "tartos_megbizas":       "1202",  # tartós megbízás (új 2026)
    "egyeni_vallalkozo":     "1301",
    "tarsas_vallalkozo":     "1302",
    "alkalmi_munka":         "1401",
    "egyszerusitett_fogl":   "1402",
    "ekho":                  "1501",
    "diakszovetkezet":       "1601",
}


class T1041AssemblyError(Exception):
    pass


def _row_to_t1041_entry(row, operation: str) -> T1041Entry:
    """DB-sor → T1041Entry konverzió."""
    person = T1041Person(
        last_name=row["last_name"] or "",
        first_name=row["first_name"] or "",
        birth_name=row["birth_name"],
        mother_name=row["mother_name"],
        birth_place=row["birth_place"],
        birth_date=row["birth_date"],
        tax_id=(row["tax_id"] or "").replace("-", "").replace(" ", "") or None,
        taj=(row["social_security_id"] or "").replace("-", "").replace(" ", "") or None,
        nationality=row["nationality"] or "HU",
    )
    return T1041Entry(
        operation=operation,
        person=person,
        employment_kind_code=_EMPLOYMENT_KIND_TO_T1041_CODE.get(
            row["employment_kind"], "1101"
        ),
        feor08_code=row["feor_code"],
        insurance_start_date=row["start_date"],
        insurance_end_date=row["end_date"],
        weekly_hours=row["weekly_hours"],
    )


async def find_unreported_entries(
    session: AsyncSession,
    company_id: UUID,
    days_back: int = 30,
) -> list[T1041Entry]:
    """Megkeresi az utóbbi `days_back` napban felvett vagy megszüntetett
    jogviszonyokat. Phase 13.3-ban: `nav_submission` táblát hozzáadjuk
    ami nyomon követi a már elküldött bejelentéseket.

    Most: minden, ami az időablakban történt — a könyvelő dönti el mit jelent.
    """
    cutoff = date.today() - timedelta(days=days_back)

    # Belépések (új jogviszonyok)
    new_rows = await session.execute(text("""
        SELECT
          e.last_name, e.first_name, e.birth_name, e.mother_name,
          e.birth_place, e.birth_date, e.tax_id, e.social_security_id,
          e.nationality_2012 AS nationality,
          em.kind AS employment_kind, em.feor_code,
          em.start_date, em.end_date, em.weekly_hours
          FROM employment em
          JOIN employee e ON e.id = em.employee_id
         WHERE e.company_id = :cid
           AND em.start_date >= :cutoff
         ORDER BY em.start_date DESC, e.last_name
    """), {"cid": str(company_id), "cutoff": cutoff})

    entries: list[T1041Entry] = []
    for r in new_rows.mappings():
        entries.append(_row_to_t1041_entry(r, "entry"))

    # Kilépések (megszűnt jogviszonyok)
    exit_rows = await session.execute(text("""
        SELECT
          e.last_name, e.first_name, e.birth_name, e.mother_name,
          e.birth_place, e.birth_date, e.tax_id, e.social_security_id,
          e.nationality_2012 AS nationality,
          em.kind AS employment_kind, em.feor_code,
          em.start_date, em.end_date, em.weekly_hours
          FROM employment em
          JOIN employee e ON e.id = em.employee_id
         WHERE e.company_id = :cid
           AND em.end_date IS NOT NULL
           AND em.end_date >= :cutoff
         ORDER BY em.end_date DESC, e.last_name
    """), {"cid": str(company_id), "cutoff": cutoff})

    for r in exit_rows.mappings():
        entries.append(_row_to_t1041_entry(r, "exit"))

    return entries


async def assemble_t1041_imp(
    session: AsyncSession,
    company_id: UUID,
    days_back: int = 30,
    submission_date: Optional[date] = None,
) -> tuple[bytes, list[T1041Entry]]:
    """A teljes 26T1041 IMP-fájlt összeállítja a DB-ből.

    Visszaad: (imp_bytes, entries_list).
    """
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise T1041AssemblyError(f"Cég nem található: {company_id}")
    if not crow["tax_number"]:
        raise T1041AssemblyError("A cég adószáma hiányzik")

    employer = T1041Employer(
        tax_number=crow["tax_number"],
        name=crow["name"],
    )
    entries = await find_unreported_entries(session, company_id, days_back)

    if not entries:
        raise T1041AssemblyError(
            f"Nincs bejelentésre váró esemény az utóbbi {days_back} napban"
        )

    imp_bytes = generate_26t1041(employer, entries, submission_date=submission_date)
    return imp_bytes, entries

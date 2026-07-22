"""08E (korábban T1041) — Biztosítotti be- és kilépés / változásbejelentő.

2026.01.01-től a T1041 nyomtatvány neve **08E**, de az ÁNYK-ban a telepített
nyomtatvány azonosítója és fájlneve TOVÁBBRA IS T1041 marad (a tem-XML
`NAV_T1041_5_0.tem.enyk`). A 8 napos törvényi bejelentési kötelezettség miatt
minden új belépő, minden kilépő és minden jogviszony-változás bejelentendő.

Forrás (korrekt-by-construction, NEM tipp):
  https://nav.gov.hu/.../nyomtatvanykitolto_programok_nav/08E
  template JAR: `nav_08e` → `NAV_T1041_5_0.tem.enyk`
  kitöltési útmutató: `08e-kitoltesi-utmutato`

A korábbi fejlesztői mnemonik-kódok (`D_AZONOSITO`, `M_OPERACIO`, `M_VEZNEV`…)
SOHA nem importáltak volna ÁNYK-ba; ezek most a valódi `0A0001…` (08E főlap) és
`0BXXXX…` (13. pótlap) fid-ekre cserélődtek.

Lapok:
  - `08E` főlap (fid `0A0001…`): adózó + ügyintéző adatok, pótlapszám.
  - `13.pótlap` (fid `0BXXXX…`, dinamikus): magánszemélyenként egy lap a
    biztosítotti jogviszony adataival.

A „jelleg" (E001A) kódjai: **U** = új jogviszony (belépés), **V** = változás
(ide tartozik a jogviszony vége = kilépés is), H = helyesbítés, T = törlés.
A jogviszony-adatok A/B oszlopos táblában: A oszlop = azonosító/eredeti adat,
B oszlop = új/változott érték.
  A3 = jogviszony kezdete · A4/B4 = jogviszony vége · A5 = jogviszonykód ·
  A6 = FEOR(-08) · A7 = heti munkaóra · A11/B11 = jogviszony sorszáma (ÚJ 2026,
  csak ha a jogviszony kezdete 2025.12.31 utáni).

⚠️ ÁNYK-VALIDATION PENDING — a fid-ek és a főlapnév (08E) a template-ből
egyértelműek, de a több magánszemély egy IMP-en belüli `13.pótlap`-
szerializációja (a working `form_t1042e` mintájára `13.pótlap-NNNN` egyedi
lapnév + `0BNNNN` fid-instance) csak ÁNYK-ból exportált kontroll `.imp`-pel
erősíthető meg véglegesen.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional, Literal

from ..imp_writer import ImpWriter
from ..validators import validate_tax_id, validate_taj, validate_employer_tax_number


# A 08E főlap és a 13. pótlap `<PAGE name="...">` értékei a tem-XML-ből.
_FOLAP_SHEET_NAME = "08E"
_POTLAP_SHEET_NAME_FMT = "13.pótlap-{idx}"

# A „jogviszony sorszáma" (A11/B11) csak akkor kötelező, ha a jogviszony kezdete
# 2025.12.31 utáni (08E kitöltési útmutató).
_JOGVISZONY_SORSZAM_FROM = date(2026, 1, 1)


@dataclass
class T1041Employer:
    """A bejelentő adózó (cég)."""
    tax_number: str           # 12345678-1-23
    name: str
    short_name: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None


@dataclass
class T1041Person:
    """A bejelentett természetes személy."""
    last_name: str
    first_name: str
    birth_name: Optional[str] = None  # születési név
    mother_name: Optional[str] = None  # anyja neve
    birth_place: Optional[str] = None
    birth_date: Optional[date] = None
    tax_id: Optional[str] = None  # 10 számjegy
    taj: Optional[str] = None     # 9 számjegy
    nationality: Optional[str] = None  # ISO 2-betűs / állampolgárság-kód


@dataclass
class T1041Entry:
    """Egy bejelentési sor: be- vagy kilépés."""
    operation: Literal["entry", "exit"]   # belépés (U) / kilépés (V: jogviszony vége)
    person: T1041Person
    employment_kind_code: str              # NAV-jogviszony kód (pl. "1101" = munkaviszony) → A5
    feor08_code: Optional[str] = None     # FEOR-08 → A6
    teaor_code: Optional[str] = None       # (08E 13. pótlapon nem szerepel — megőrizve)
    professional_code: Optional[str] = None  # (08E 13. pótlapon nem szerepel — megőrizve)
    insurance_start_date: Optional[date] = None  # jogviszony kezdete → A3
    insurance_end_date: Optional[date] = None    # jogviszony vége → B4 (kilépésnél)
    weekly_hours: Optional[Decimal] = None       # heti munkaóra → A7
    is_minimum_wage_paid: Optional[bool] = None  # (08E 13. pótlapon nem szerepel — megőrizve)
    termination_reason_code: Optional[str] = None  # (08E-ben nincs külön kilépés-ok mező)
    jogviszony_sorszam: Optional[int] = None     # jogviszony sorszáma → A11 (2026.01.01-től)


def generate_26t1041(
    employer: T1041Employer,
    entries: list[T1041Entry],
    submission_date: Optional[date] = None,
) -> bytes:
    """08E (T1041) IMP-fájl generálás VALÓDI ÁNYK mezőazonosítókkal (fid).

    A bejelentésen több személy is szerepelhet egy fájlban (személyenként egy
    13. pótlap). Returns: Win-1250 kódolt IMP fájl bytes.
    Raises: NavValidationError ha bármelyik azonosító hibás.
    """
    # Validáció pre-flight
    validate_employer_tax_number(employer.tax_number)
    for e in entries:
        if e.person.tax_id:
            validate_tax_id(e.person.tax_id)
        if e.person.taj:
            validate_taj(e.person.taj)

    if submission_date is None:
        submission_date = date.today()

    if len(entries) > 3000:
        raise ValueError(
            f"08E főlaphoz max 3000 db 13. pótlap csatolható, kapott: {len(entries)}"
        )

    barcode = "0000000001"  # ÁNYK-ban generálódik a tényleges
    writer = ImpWriter(barcode=barcode)
    emp_tax_number = employer.tax_number.replace("-", "")

    # ------------------- FŐLAP: 08E (fid 0A0001…) -------------------
    a = writer.sheet(_FOLAP_SHEET_NAME)
    a.add("0A0001E001A", emp_tax_number)                  # Adózó adószáma
    a.add("0A0001E008A", employer.name)                   # Adózó neve
    if employer.contact_name:
        a.add("0A0001E009A", employer.contact_name)       # Ügyintéző neve
    if employer.contact_phone:
        a.add("0A0001E010A", employer.contact_phone)      # Ügyintéző telefonszáma
    if employer.contact_email:
        a.add("0A0001E011A", employer.contact_email)      # Ügyintéző e-mail címe
    a.add("0A0001E012A", str(len(entries)))               # 13. pótlapok darabszáma
    a.add("0A0001E028A", submission_date)                 # Aláírás dátuma

    # ------------------- 13. PÓTLAPOK: magánszemélyenként egy -------------------
    for idx, entry in enumerate(entries, start=1):
        pad = f"{idx:04d}"
        m = writer.sheet(_POTLAP_SHEET_NAME_FMT.format(idx=pad))
        p = entry.person

        # Pótlap-sorszám (automatikusan tölthető, de küldjük is)
        m.add(f"0B{pad}A001A", pad)
        # Fejléc: munkáltató azonosítói
        m.add(f"0B{pad}B001A", employer.name)             # munkáltató neve
        m.add(f"0B{pad}B002A", emp_tax_number)            # munkáltató adószáma

        # Biztosított azonosító adatai
        m.add(f"0B{pad}D002A", p.tax_id)                  # adóazonosító jele
        m.add(f"0B{pad}D004A", p.taj)                     # TAJ-szám
        m.add(f"0B{pad}D007A", p.last_name)               # családi név
        m.add(f"0B{pad}D008A", p.first_name)              # utónév
        # A születési és anyja nevet a NAV vezeték-/utónév bontásban kéri; a DB
        # egy összevont stringet tárol → a teljes nevet a családi-név mezőbe tesszük
        # (adat-bontási korlát, ÁNYK elfogadja).
        m.add(f"0B{pad}D010A", p.birth_name)              # születési családi név
        m.add(f"0B{pad}D013A", p.mother_name)             # anyja születési családi neve
        m.add(f"0B{pad}D016A", p.birth_place)             # születési hely
        m.add(f"0B{pad}D018A", p.birth_date)              # születési idő
        m.add(f"0B{pad}D019A", p.nationality or "HU")     # állampolgárság kódja

        # Jelleg + jogviszony-adatok (A/B oszlopos tábla)
        start = entry.insurance_start_date
        needs_sorszam = bool(start and start >= _JOGVISZONY_SORSZAM_FROM)
        sorszam = str(entry.jogviszony_sorszam or 1) if needs_sorszam else None

        if entry.operation == "entry":
            # U = új jogviszony bejelentése — A oszlop kitöltése
            m.add(f"0B{pad}E001A", "U")                   # jelleg
            m.add(f"0B{pad}F0001CA", start)               # A3 jogviszony kezdete
            m.add(f"0B{pad}F0003BA", entry.employment_kind_code)  # A5 jogviszonykód
            m.add(f"0B{pad}F0004BA", entry.feor08_code)   # A6 FEOR-08
            m.add(f"0B{pad}F0006CA", entry.weekly_hours)  # A7 heti munkaóra
            m.add(f"0B{pad}F0010CA", sorszam)             # A11 jogviszony sorszáma
            # Határozott idejű jogviszonynál a már ismert vége egy pótlapon belül (B4)
            if entry.insurance_end_date:
                m.add(f"0B{pad}F0002FA", entry.insurance_end_date)  # B4 jogviszony vége
        else:
            # V = változás (jogviszony vége = kilépés): A3+A5 azonosításhoz, B4 a vége
            m.add(f"0B{pad}E001A", "V")                   # jelleg
            m.add(f"0B{pad}F0001CA", start)               # A3 jogviszony kezdete (azonosítás)
            m.add(f"0B{pad}F0003BA", entry.employment_kind_code)  # A5 jogviszonykód (azonosítás)
            m.add(f"0B{pad}F0010CA", sorszam)             # A11 jogviszony sorszáma (azonosítás)
            m.add(f"0B{pad}F0002FA", entry.insurance_end_date)    # B4 jogviszony vége

    return writer.to_bytes()

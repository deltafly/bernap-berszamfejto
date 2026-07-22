"""T1042E — Bejelentő és változásbejelentő elektronikus adatlap az
egyszerűsített foglalkoztatásra irányuló atipikus jogviszony adatairól.

Forrás: hivatalos NAV ÁNYK csomag (`NAV_T1042E_1_0.tem.enyk` XML-template
+ 40 oldalas kitöltési útmutató PDF). A JAR-ból kibontott template-XML alapján
az alábbi NAV-mező-azonosítók (`fid`) a hivatalos azonosítók — a NAV pontosan
ezeket várja az IMP-fájlban.

A nyomtatványt **a munkavégzés MEGKEZDÉSE ELŐTT** kell benyújtani.

Forma:
  - 1 db **FŐLAP** (max 1) — `<PAGE name="T1042E">`. A foglalkoztató adatai.
  - 0-999 db **23-as PÓTLAP** — `<PAGE name="23pótlap">`, `dynamic="yes"`,
    `maxpagecount="999"`. Egy pótlap = egy munkavállalói munkaviszony.

Az `0BXXXX...` mezők XXXX-helye a 4-jegyű pótlap-sorszámmal van pótolva
(`0001`, `0002`, ...).

A foglalkoztatás-jelleg ÁNYK-kódjai a kitöltési útmutató szerint:
    03 — Mezőgazdasági idénymunka
    05 — Turisztikai idénymunka
    06 — Alkalmi munka
    07 — Filmipari statiszta
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional

from ..imp_writer import ImpWriter
from ..validators import (
    validate_tax_id,
    validate_taj,
    validate_employer_tax_number,
)


class T1042EKind(str, Enum):
    """EFO foglalkoztatás-típus a T1042E-n (Efo. tv. 2. §).

    Az 1-120 és 121-210 napos mezőgazdasági alfaj a saját engine-cnek
    differenciálódik (közteher %-arány miatt), de a NAV ÁNYK-ban
    mindkettő `03` ("Mezőgazdasági idénymunka") jelleggel megy.
    """
    MEZOGAZD_IDENYMUNKA_1_120 = "mezogazd_1_120"
    MEZOGAZD_IDENYMUNKA_121_210 = "mezogazd_121_210"
    TURISZTIKAI_IDENYMUNKA = "turisztikai"
    ALKALMI_MUNKA = "alkalmi"
    FILMIPARI_STATISZTA = "filmipari"


class T1042ENotification(str, Enum):
    """5. mező — adatbejelentés jellege (ÁNYK-template: `0BXXXXD0005AA`)."""
    NEW = "U"           # Új jogviszony bejelentése (vagy módosítás)
    CANCEL = "T"        # Korábbi bejelentés törlése / visszavonása


# A `T1042EKind` → ÁNYK `0BXXXXD0008AA` ("foglalkoztatás jellege") leképzés
_KIND_TO_ANYK_CODE: dict[T1042EKind, str] = {
    T1042EKind.MEZOGAZD_IDENYMUNKA_1_120: "03",
    T1042EKind.MEZOGAZD_IDENYMUNKA_121_210: "03",
    T1042EKind.TURISZTIKAI_IDENYMUNKA: "05",
    T1042EKind.ALKALMI_MUNKA: "06",
    T1042EKind.FILMIPARI_STATISZTA: "07",
}


@dataclass
class T1042EEmployer:
    """A bejelentő foglalkoztató (a főlap adatai)."""
    tax_number: str                            # 11 jegyű adószám (vagy üres az előtárs.)
    tax_id: Optional[str] = None               # 10 jegyű adóazonosító (egyéni váll. / magán)
    is_pre_company_without_tax_number: bool = False  # 1.b kódkocka
    is_repeated_after_obtaining_tax_number: bool = False  # 1.c kódkocka
    previous_nav_iktato_number: Optional[str] = None  # 1.d előtárs. korábbi iktatószám
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None


@dataclass
class T1042EWorker:
    """Egy 23-as pótlapra kerülő munkavállalói bejelentés."""
    # 1. mező: a foglalkoztatott neve (személyazonosító okmány szerinti viselt név)
    full_name: str
    # 2. mező: foglalkoztatott 10 jegyű adóazonosító jele
    tax_id: str
    # 3. mező: foglalkoztatott 9 jegyű TAJ-száma. Üres lehet, ha a 4. mező X-elve.
    taj: Optional[str] = None
    # 4. mező: nyilatkozat — más EU-tagállamban biztosított-e (X = igen)
    insured_in_other_state: bool = False
    # 5. mező: bejelentés jellege (U = új/módosítás, T = törlés/visszavonás)
    notification_kind: T1042ENotification = T1042ENotification.NEW
    # 6. mező: korábbi bejelentés iktatószáma (csak felszólítás vagy előtárs.
    # ismételt bejelentés esetén)
    previous_registration_number: Optional[str] = None
    # 6.b mező: igazolási kérelemmel benyújtott bejelentés (X)
    is_justification_request: bool = False
    # 7. mező: foglalkoztatás jellege (saját enum; az ÁNYK 03/05/06/07-re alakítja)
    efo_kind: T1042EKind = T1042EKind.ALKALMI_MUNKA
    # 8. mező: foglalkoztatás kezdetének naptári napja
    work_start_date: Optional[date] = None
    # 9. mező: bejelentett munkanapok száma
    days_worked: int = 0


def _pad_idx(idx: int) -> str:
    """A `0BXXXX...` mező-azonosító XXXX-helyét 4 jegyű sorszámmal tölti ki."""
    if idx < 1 or idx > 9999:
        raise ValueError(f"Pótlap-sorszám 1..9999 között lehet, kapott: {idx}")
    return f"{idx:04d}"


def generate_t1042e(
    employer: T1042EEmployer,
    workers: list[T1042EWorker],
) -> bytes:
    """T1042E IMP-fájl generálás. Win-1250 kódolású bytes a NAV-bejelentéshez.

    Validálás-után minden mező a hivatalos ÁNYK `fid` szerint kerül a fájlba.

    ⚠️ A két lap-név (`T1042E` főlap, `23pótlap-NNNN` pótlapok) a tem-XML
    `<PAGE name="...">` értékéből származik. Ha a NAV az IMP-export-szabványa
    szerint más-formátum (pl. `T1042E-A`, `T1042E-23-NNNN`), a `_FOLAP_SHEET_NAME`
    és `_POTLAP_SHEET_NAME_FMT` konstansokat kell igazítani — egy próba-IMP-et
    az ÁNYK-be töltve azonnal kiderül.
    """
    if employer.tax_number and not employer.is_pre_company_without_tax_number:
        validate_employer_tax_number(employer.tax_number)
    for w in workers:
        validate_tax_id(w.tax_id)
        if w.taj and not w.insured_in_other_state:
            validate_taj(w.taj)

    barcode = "0000000001"  # ÁNYK-ban generálódik a tényleges
    writer = ImpWriter(barcode=barcode)

    # =======================================================================
    # FŐLAP — `<PAGE pid="0" name="T1042E">`
    # =======================================================================
    main = writer.sheet(_FOLAP_SHEET_NAME)

    # 1.a — Foglalkoztató adószáma (fid: 0A0001C001A)
    if employer.tax_number and not employer.is_pre_company_without_tax_number:
        main.add("0A0001C001A", employer.tax_number.replace("-", ""))

    # 1.b — Előtársaságként adószámmal még nem rendelkezem (X)
    if employer.is_pre_company_without_tax_number:
        main.add("0A0001C002A", "X")

    # 1.c — Az adószám megszerzését követően megismételt bejelentés (X)
    if employer.is_repeated_after_obtaining_tax_number:
        main.add("0A0001C003A", "X")

    # 1.d — Előtársaságként benyújtott korábbi bejelentés NAV-iktatószáma
    if employer.previous_nav_iktato_number:
        main.add("0A0001C004A", employer.previous_nav_iktato_number)

    # 2. — Foglalkoztató 10 jegyű adóazonosító jele (egyéni váll. / magánszemély)
    if employer.tax_id:
        main.add("0A0001C005A", employer.tax_id)

    # 3. — Pótlapok darabszáma (automatikusan jelenik meg, de küldjük is)
    main.add("0A0001D001A", str(len(workers)))

    # 4. — Ügyintéző neve + telefonszáma
    if employer.contact_name:
        main.add("0A0001E001A", employer.contact_name)
    if employer.contact_phone:
        main.add("0A0001E002A", employer.contact_phone)

    # =======================================================================
    # PÓTLAPOK — `<PAGE pid="2" name="23pótlap">` × N (max 999)
    # =======================================================================
    if len(workers) > 999:
        raise ValueError(
            f"T1042E főlaphoz max 999 pótlap csatolható, kapott: {len(workers)}"
        )

    for idx, w in enumerate(workers, start=1):
        pad = _pad_idx(idx)
        sheet = writer.sheet(_POTLAP_SHEET_NAME_FMT.format(idx=pad))

        # Pótlap-sorszám (automatikusan tölthető, de küldjük is) — `0BXXXXA001A`
        sheet.add(f"0B{pad}A001A", pad)

        # B-blokk (kopír a főlapról — a NAV automatikusan kitölti, de
        # küldjük megerősítésként):
        if employer.tax_number and not employer.is_pre_company_without_tax_number:
            sheet.add(f"0B{pad}B001A", employer.tax_number.replace("-", ""))
        if employer.tax_id:
            sheet.add(f"0B{pad}B002A", employer.tax_id)

        # 1. mező — foglalkoztatott neve  (`0BXXXXC0001AA`)
        sheet.add(f"0B{pad}C0001AA", w.full_name)
        # 2. mező — foglalkoztatott adóazonosító jele  (`0BXXXXC0002AA`)
        sheet.add(f"0B{pad}C0002AA", w.tax_id)
        # 3. mező — foglalkoztatott TAJ-száma  (`0BXXXXC0003BA`)
        if w.taj:
            sheet.add(f"0B{pad}C0003BA", w.taj)
        # 4. mező — más államban biztosított-e (X)  (`0BXXXXC0004AA`)
        if w.insured_in_other_state:
            sheet.add(f"0B{pad}C0004AA", "X")

        # 5. mező — adatbejelentés jellege (U/T)  (`0BXXXXD0005AA`)
        sheet.add(f"0B{pad}D0005AA", w.notification_kind.value)
        # 6. mező — korábbi bejelentés iktatószáma  (`0BXXXXD0006AA`)
        if w.previous_registration_number:
            sheet.add(f"0B{pad}D0006AA", w.previous_registration_number)
        # 6.b — igazolási kérelemmel  (`0BXXXXD0007AA`)
        if w.is_justification_request:
            sheet.add(f"0B{pad}D0007AA", "X")
        # 7. mező — foglalkoztatás jellege (03/05/06/07)  (`0BXXXXD0008AA`)
        sheet.add(f"0B{pad}D0008AA", _KIND_TO_ANYK_CODE[w.efo_kind])
        # 8. mező — foglalkoztatás kezdete  (`0BXXXXD0009AA`)
        if w.work_start_date:
            sheet.add(f"0B{pad}D0009AA", w.work_start_date)
        # 9. mező — bejelentett munkanapok száma  (`0BXXXXD0010AA`)
        sheet.add(f"0B{pad}D0010AA", w.days_worked)

    return writer.to_bytes()


# A `<PAGE name="...">` szerinti default-lapnevek. Ha a NAV ÁNYK-export-formátum
# más-szerinti lap-azonosítót vár (pl. `T1042E-A` / `T1042E-23-NNNN`), a hívó
# kódjában cserélhető — vagy itt a konstans módosítható.
_FOLAP_SHEET_NAME = "T1042E"
_POTLAP_SHEET_NAME_FMT = "23pótlap-{idx}"

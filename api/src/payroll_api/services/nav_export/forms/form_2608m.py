"""2608 — Havi adó- és járulékbevallás (a 2025-ös 2508 utódja).

Forrás:
  https://nav.gov.hu/nyomtatvanyok/letoltesek/nyomtatvanykitolto_programok/nyomtatvanykitolto_programok_nav/2608

A 2608 nyomtatvány a magyar bérszámfejtés legkomplexebb havi adatszolgáltatása:
  - 2608A — adózói főlap (összesítő)
  - 2608A-01-01 — összevont jövedelmek
  - 2608M — magánszemélyenkénti alap
  - 2608M-04 — járulékok
  - 2608M-05 — adóelőleg + kedvezmények
  - 2608M-06 — családi kedvezmény
  - 2608M-08 — kifizetések részletezése
  - 2608M-09 — egyéb adó-kedvezmények
  - 2608M-11 — szakképzési hozzájárulás (2024-től beolvadt — minimális adat)

Ez a generátor jelenleg a **fő szerkezetet** és a **legfontosabb mezőket** állítja
elő. A teljes ~150 mezős leképzés Phase 6-ban véglegesítődik a hivatalos NAV-PDF
mező-azonosítók alapján. A `nav_form_definition.field_definitions` JSONB-ből
olvassa a mező-térképet, hogy évenként új mezők hozzáadhatók legyenek deploy nélkül.

A 2026-os 2608 új sorai:
  - 2 gyermekes anyák kedvezménye
  - Tartós megbízási jogviszony jelölőmező
  - Korhatár előtti ellátás keresetkorlát módosítás
  - 08M-11 lap 800. sor: gyakorló ápolók új szakmakód (5 0913 03 04)
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional

from ..imp_writer import ImpWriter
from ..validators import (
    validate_tax_id,
    validate_taj,
    validate_employer_tax_number,
)

# Egységes társadalombiztosítási járulék kulcsa (2020.07.01 óta, Tbj.) — 18,5%.
_TB_CONTRIBUTION_RATE = Decimal("0.185")
# A családi járulékkedvezmény összege = a kedvezmény alapjának 15%-a
# (2608M-09-02 útmutató, 621. sor: „a 620. sorból számított összeg 15%-a").
_FAMILY_CREDIT_RATE = Decimal("0.15")


@dataclass
class Form2608Employer:
    """A bevalló adózó (cég)."""
    tax_number: str
    name: str
    contact_email: Optional[str] = None


@dataclass
class Form2608Period:
    """Bevallási időszak."""
    year: int
    month: int  # 1-12

    @property
    def code(self) -> str:
        return f"{self.year}{self.month:02d}"

    @property
    def start(self) -> date:
        return date(self.year, self.month, 1)

    @property
    def end(self) -> date:
        last = calendar.monthrange(self.year, self.month)[1]
        return date(self.year, self.month, last)


@dataclass
class Form2608EmployeeLine:
    """Egy dolgozó egy havi sora a 2608M-en.

    Ez a leíró a `pay_run_calculation` snapshot-ból töltődik fel a generátor
    meghívásakor. A teljes mezőlista nagyon terjedelmes (~150), itt a kulcsokat
    tartjuk; a teljes mező-térkép Phase 6-ban véglegesítődik.
    """
    # Személyi azonosítók
    tax_id: str
    taj: str
    last_name: str
    first_name: str
    birth_name: Optional[str] = None
    mother_name: Optional[str] = None
    birth_date: Optional[date] = None

    # Jogviszony
    employment_kind_code: str = ""
    employment_form_code: Optional[str] = None
    feor08_code: Optional[str] = None
    insurance_start_date: Optional[date] = None
    insurance_end_date: Optional[date] = None

    # Bevételek
    consolidated_income: Decimal = Decimal("0")     # összevont jövedelem
    regular_income: Decimal = Decimal("0")           # rendszeres
    non_regular_income: Decimal = Decimal("0")       # nem rendszeres
    in_kind_benefit: Decimal = Decimal("0")          # béren kívüli juttatás

    # Adóalap és SZJA
    consolidated_tax_base: Decimal = Decimal("0")
    family_allowance_used: Decimal = Decimal("0")
    family_contribution_credit_used: Decimal = Decimal("0")
    young_under_25_credit: Decimal = Decimal("0")
    young_mother_under_30_credit: Decimal = Decimal("0")  # Szja tv. 29/D §
    mother_of_two_credit: Decimal = Decimal("0")     # ÚJ 2026
    mother_of_three_credit: Decimal = Decimal("0")
    mother_of_four_credit: Decimal = Decimal("0")    # négy és többgyermekes anyák kedv.
    severely_disabled_credit: Decimal = Decimal("0")
    newlywed_credit: Decimal = Decimal("0")
    other_credits: Decimal = Decimal("0")            # egyéb személyi kedvezmények aggregált
    withheld_tax_advance: Decimal = Decimal("0")

    # Egyéni társadalombiztosítási járulék — EGYSÉGES 18,5% (2020.07.01 óta, Tbj.).
    # A korábbi 10+4+3+1,5%-os szétbontás megszűnt; a 2608M-09-02 a 18,5%-ot egy
    # összegben (629. sor) kéri. A levont TB-járulékot a `consolidated_income`
    # (járulékalap) alapján számoljuk a generátorban; a `family_contribution_credit_used`
    # a családi járulékkedvezmény ALAPJA (a 620. sor — a 15%-os összeget a generátor képzi).
    szocho: Decimal = Decimal("0")

    # Családi kedvezmény részletezés
    eligible_dependents_count: int = 0
    non_eligible_dependents_count: int = 0
    family_credit_partner_tax_id: Optional[str] = None

    # 2026 új flag-ek
    is_long_term_commission: bool = False     # tartós megbízási jogviszony
    has_mother_credit: bool = False            # 2/3/4 gyermekes anya?
    children_count_for_mother_credit: int = 0


def generate_2608m(
    employer: Form2608Employer,
    period: Form2608Period,
    employees: list[Form2608EmployeeLine],
) -> bytes:
    """2608M IMP-fájl generálás VALÓDI ÁNYK mezőazonosítókkal (fid).

    A mezőkódok és lapnevek a hivatalos NAV ÁNYK-template-ből (`NAV_2608_5_0.tem.enyk`)
    + súgó-htm + kitöltési útmutató hármasból visszafejtve (korrekt-by-construction,
    NEM tipp). A korábbi fejlesztői mnemonik-kódok (`M_ADOAZON`, `M04_NYUGDIJJAR`…)
    SOHA nem importáltak volna ÁNYK-ba; ezek most a valódi `0A0001…/0B0001…/0C0001…`
    fid-ekre cserélődtek. A sor-hivatkozások (270., 288., 311…) a kitöltési útmutató
    sorszámai.

    ⚠️ ÁNYK-VALIDATION PENDING — a template a fid-eket és lapneveket egyértelműen adja,
    de a TÖBB magánszemély egy IMP-fájlon belüli szerializációját (ismételt `[B]2608M`
    lap-példányok sorrend szerint vs. külön nyomtatvány-instance) NEM. Ezt egyetlen,
    ÁNYK-ból kézzel exportált kontroll `.imp` dönti el véglegesen. Itt a leginkább
    template-konzisztens konvenciót használjuk: a valódi lapnevek dolgozónként
    ismétlődnek (lásd `ImpWriter.new_sheet`).

    ⚠️ A 2608A cég-szintű összesítő KÜLÖN nyomtatvány (formid 2608A) — azt a
    `generate_2608a` állítja elő, nem ez a függvény.

    Returns: Win-1250 kódolt IMP-fájl bytes.
    """
    # Validáció
    validate_employer_tax_number(employer.tax_number)
    for emp in employees:
        validate_tax_id(emp.tax_id)
        validate_taj(emp.taj)

    barcode = "0000000001"  # ÁNYK-ban generálódik a tényleges
    writer = ImpWriter(barcode=barcode)
    emp_tax_number = employer.tax_number.replace("-", "")

    # ------ 2608M magánszemélyenként ------
    for emp in employees:
        # === 2608M főlap — azonosítás (fid 0A0001…) ===
        m = writer.new_sheet("2608M")
        m.add("0A0001C001A", emp_tax_number)        # Adózó (cég) adószáma
        m.add("0A0001C003A", employer.name)         # Adózó (cég) neve
        m.add("0A0001C007A", emp.tax_id)            # Munkavállaló adóazonosító jele
        m.add("0A0001C017A", emp.last_name)         # Munkavállaló vezetékneve
        m.add("0A0001C018A", emp.first_name)        # Munkavállaló keresztneve
        m.add("0A0001D001A", emp.taj)               # TAJ-szám (C blokk)
        m.add("0A0001C027A", emp.birth_date)        # születési idő (dátum)
        # Születési név / anyja neve a NAV-on vezeték+kereszt bontásban kérendő; a
        # DB egy összevont stringet tárol → a teljes nevet a vezetéknév-mezőbe tesszük.
        # (Adat-bontási korlát; ÁNYK elfogadja, de a teljes pontossághoz bontás kell.)
        m.add("0A0001C022A", emp.birth_name)        # születési (vezeték)név
        m.add("0A0001C024A", emp.mother_name)       # anyja születési (vezeték)neve
        m.add("0A0001E001A", period.start)          # bevallási időszak kezdete
        m.add("0A0001E002A", period.end)            # bevallási időszak vége

        # === 2608M-04 — összevont adóalapba tartozó jövedelmek (fid 0B0001…) ===
        m04 = writer.new_sheet("2608M-04")
        m04.add("0B0001B001A", emp_tax_number)      # fejléc: cég adószáma
        m04.add("0B0001B003A", emp.tax_id)          # fejléc: munkavállaló adóazonosító
        # 270. sor: Munkaviszonyból származó bérjövedelem (d) oszlop
        m04.add("0B0001D0270DA", emp.regular_income)
        # 288. sor: Összevont adóalapba tartozó jövedelmek összege (d) oszlop
        m04.add("0B0001D0288DA", emp.consolidated_income)

        # === 2608M-05 — adóelőleg + összevont adóalapot csökkentő kedvezmények ===
        m05 = writer.new_sheet("2608M-05")
        m05.add("0C0001B001A", emp_tax_number)      # fejléc: cég adószáma
        m05.add("0C0001B003A", emp.tax_id)          # fejléc: munkavállaló adóazonosító
        # 311–322. sor — kedvezmények b) oszlopa (ezek a KORÁBBAN BLOCKED mezők,
        # most a template-ből VERIFIKÁLT fid-ekkel; lásd nav-anyk-field-codes memória).
        m05.add("0C0001C0311BA", emp.young_mother_under_30_credit)  # 311: 30 év alatti anya
        m05.add("0C0001C0312BA", emp.mother_of_two_credit)         # 312: két gyermekes anya
        m05.add("0C0001C0313BA", emp.mother_of_three_credit)       # 313: három gyermekes anya
        m05.add("0C0001C0314BA", emp.mother_of_four_credit)        # 314: négy+ gyermekes anya
        m05.add("0C0001C0319BA", emp.young_under_25_credit)        # 319: 25 év alatti fiatal
        m05.add("0C0001C0320BA", emp.severely_disabled_credit)     # 320: személyi (rokkant) kedv.
        m05.add("0C0001C0321BA", emp.newlywed_credit)             # 321: első házasok
        m05.add("0C0001C0322BA", emp.family_allowance_used)       # 322: családi kedvezmény
        # 331. sor: az összevont adóalapot terhelő adóelőleg levont összege
        m05.add("0C0001D0331BA", emp.withheld_tax_advance)

        # === 2608M-09-02 — egyéni TB-járulék (egységes 18,5%), DINAMIKUS lap (fid 0IXXXX…) ===
        # 2020.07.01 óta EGYSÉGES 18,5% társadalombiztosítási járulék (nincs külön
        # nyugdíj/egbizt/munkaerőpiaci sor). A blokk a kitöltési útmutató szerint
        # (629/620/621/623/630/633. sorok) korrekt-by-construction:
        #   626 = járulékalap; 629 = 18,5% × járulékalap (kedvezmény ELŐTT);
        #   620 = családi járulékkedvezmény alapja; 621 = 620 × 15%;
        #   623 = 630 = a TB-járulék terhére érvényesített kedvezmény (max. 629-ig);
        #   633 = fizetendő = 629 − 630.
        pad = "0001"  # egy jogviszony → 1. instance; több jogviszonynál növelendő
        tb_base = Decimal(emp.consolidated_income)
        tb_gross = (tb_base * _TB_CONTRIBUTION_RATE).quantize(Decimal("1"))   # 629
        credit_base = Decimal(emp.family_contribution_credit_used)            # 620
        credit_amount = (credit_base * _FAMILY_CREDIT_RATE).quantize(Decimal("1"))  # 621
        credit_applied = min(credit_amount, tb_gross)                         # 623 = 630
        tb_payable = tb_gross - credit_applied                               # 633
        m0902 = writer.new_sheet("2608M-09-02")
        m0902.add(f"0I{pad}B002A", emp_tax_number)   # fejléc: cég adószáma
        m0902.add(f"0I{pad}B004A", emp.tax_id)       # fejléc: munkavállaló adóazonosító
        if credit_base > 0:
            m0902.add(f"0I{pad}C007A", "I")          # „Családi járulékkedvezmény igénybevétele" = Igen
        m0902.add(f"0I{pad}D0626CA", tb_base)            # 626: járulékalap
        m0902.add(f"0I{pad}D0629CA", tb_gross)           # 629: levont TB-járulék (18,5%)
        if credit_base > 0:
            m0902.add(f"0I{pad}D0620CA", credit_base)    # 620: családi járulékkedvezmény alapja
            m0902.add(f"0I{pad}D0621CA", credit_amount)  # 621: kedvezmény összege (620 × 15%)
            m0902.add(f"0I{pad}D0623CA", credit_applied) # 623: érvényesíthető összeg
            m0902.add(f"0I{pad}D0630CA", credit_applied) # 630: TB-járulékból érvényesített kedvezmény
        m0902.add(f"0I{pad}D0633CA", tb_payable)         # 633: fizetendő TB-járulék

    return writer.to_bytes()


def generate_2608a(
    employer: Form2608Employer,
    period: Form2608Period,
    employees: list[Form2608EmployeeLine],
) -> bytes:
    """2608A — cég-szintű összesítő bevallás (KÜLÖN nyomtatvány, formid 2608A).

    Valódi ÁNYK fid-ekkel a template-ből. A 2608A-01-01 lap az adózót terhelő
    SZJA-kötelezettséget összesíti adónem-kódonként (1. sor = 103, 8. sor = 290).
    """
    validate_employer_tax_number(employer.tax_number)
    writer = ImpWriter(barcode="0000000001")
    emp_tax_number = employer.tax_number.replace("-", "")

    # === 2608A főlap (fid 0A0001…) ===
    a = writer.sheet("2608A")
    a.add("0A0001C002A", emp_tax_number)            # Adózó adószáma
    a.add("0A0001C013A", employer.name)             # Adózó neve
    a.add("0A0001C027A", period.start)              # Bevallási időszak kezdete
    a.add("0A0001C028A", period.end)                # Bevallási időszak vége
    a.add("0A0001C032A", str(len(employees)))       # Magánszemélyek száma

    # === 2608A-01-01 — adózót terhelő SZJA összesítés (fid 0B0001…) ===
    total_szja = sum((e.withheld_tax_advance for e in employees), Decimal("0"))
    a0101 = writer.sheet("2608A-01-01")
    a0101.add("0B0001B001A", emp_tax_number)        # fejléc: adószám
    # 1. sor: Személyi jövedelemadó összesen (adónemkód 103)
    a0101.add("0B0001C0001CA", total_szja)
    # 8. sor: Természetes személytől levont SZJA összesen (adónemkód 290)
    a0101.add("0B0001C0008CA", total_szja)

    return writer.to_bytes()

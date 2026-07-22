"""Payslip (bérlap) data model.

A magyar bérlap kötelező tartalma:
  - Munkáltató (cég) adatai: név, cím, adószám
  - Munkavállaló adatai: név, születési adatok, TAJ, adóazonosító, törzsszám,
    munkakör, jogviszony típusa
  - Időszak: év, hónap, ledolgozott napok / órák
  - Jövedelmek (jogcímenként): alapbér, pótlékok, jutalmak, természetbeni juttatások
  - Adóalap: összevont adóalapot képező jövedelem
  - Adóalap-csökkentő tételek: családi kedvezmény, 25 alatti, 30 alatti anya,
    4+ gyermekes anya, súlyos fogyatékos, első házas
  - Adók: SZJA előleg, SZHO (munkáltató)
  - Járulékok: TBJ (18.5%) — egészségbiztosítási + nyugdíj + munkaerőpiaci
  - Kifizetési adatok: nettó, már kifizetett, tartozás
  - Aláírás-helyek: dátum, dolgozó aláírás, számfejtő aláírás

A `Payslip` egy "snapshot" — egy konkrét hónap egy konkrét dolgozóra,
a `pay_run_calculation` táblából eredeztethető.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional


@dataclass
class Employer:
    """Munkáltató adatai (cégjegyzéki + adóhatósági adatok)."""
    name: str
    address: str
    tax_number: str           # 12345678-1-23 alakban
    company_registration: Optional[str] = None  # cégjegyzékszám
    bank_account: Optional[str] = None


@dataclass
class Employee:
    """Munkavállaló adatai."""
    full_name: str            # 'Kovács József'
    personnel_number: str     # 0001
    tax_id: str               # adóazonosító 10 jegy
    taj: str                  # TAJ 9 jegy
    birth_date: Optional[date] = None
    birth_place: Optional[str] = None
    mother_name: Optional[str] = None
    address: Optional[str] = None
    job_title: Optional[str] = None
    employment_kind: Optional[str] = None  # pl. 'munkaviszony'
    employment_start: Optional[date] = None
    bank_account: Optional[str] = None


@dataclass
class WageItem:
    """Egy sor a bérlapon: jogcím + összeg."""
    code: str                 # 0001, 0002, stb. (jogcím-kód)
    name: str                 # 'Alapbér', 'Túlóra-pótlék 50%', stb.
    quantity: Optional[Decimal] = None  # óra, nap, db
    unit: Optional[str] = None          # 'óra', 'nap', 'db'
    unit_amount: Optional[Decimal] = None
    amount: Decimal = Decimal('0')
    is_taxable: bool = True
    is_contribution_base: bool = True


@dataclass
class CreditItem:
    """Adóalap-csökkentő kedvezmény."""
    name: str                # 'Családi kedvezmény (2 gyermek)'
    base_amount: Decimal     # az alapösszeg (a kedvezmény, nem az adó)
    applied_amount: Decimal  # ténylegesen érvényesített
    note: Optional[str] = None


@dataclass
class Deduction:
    """Levonás tétel — adó, járulék, vagy egyéb (letiltás, előleg)."""
    code: str                # 'SZJA', 'TBJ', '*tartas*', '*eloleg*'
    name: str
    rate: Optional[Decimal] = None   # százalékos kulcs ha van
    base_amount: Decimal = Decimal('0')  # alap
    amount: Decimal = Decimal('0')   # levont összeg


@dataclass
class Period:
    """Tárgyhónap."""
    year: int
    month: int
    working_days_in_month: int = 0
    actual_working_days: int = 0
    actual_hours: Decimal = Decimal('0')

    @property
    def label_hu(self) -> str:
        months = ['', 'január', 'február', 'március', 'április', 'május', 'június',
                  'július', 'augusztus', 'szeptember', 'október', 'november', 'december']
        return f"{self.year}. {months[self.month]}"


@dataclass
class Payslip:
    """Egy teljes bérlap-adatcsomag."""
    employer: Employer
    employee: Employee
    period: Period

    # Összetevők
    wage_items: list[WageItem] = field(default_factory=list)
    credits: list[CreditItem] = field(default_factory=list)
    deductions: list[Deduction] = field(default_factory=list)
    other_deductions: list[Deduction] = field(default_factory=list)  # letiltás, előleg

    # Számolt aggregátumok
    gross_total: Decimal = Decimal('0')
    tax_base: Decimal = Decimal('0')               # SZJA-alap a kedvezmények után
    contribution_base: Decimal = Decimal('0')      # TBJ-alap
    szja: Decimal = Decimal('0')
    tbj: Decimal = Decimal('0')                    # 18.5% összesen (4+10+1.5)
    szocho: Decimal = Decimal('0')                 # munkáltatói 13%
    net_payable: Decimal = Decimal('0')
    # A bruttóból a fizetett távollét (szabadság 100%, betegszabadság 70%)
    # távolléti díj része — Mt. 148-149. § (tájékoztató bontás).
    paid_absence_amount: Decimal = Decimal('0')

    # Az M30/26M30 kumulált adatok ide is rákerülnek (éves)
    ytd_gross: Optional[Decimal] = None
    ytd_szja: Optional[Decimal] = None
    ytd_tbj: Optional[Decimal] = None

    # Kifizetési metaadatok
    payment_date: Optional[date] = None
    payment_method: str = "bank_transfer"

    # Számfejtő aláíró neve
    payroll_clerk_name: Optional[str] = None
    notes: Optional[str] = None

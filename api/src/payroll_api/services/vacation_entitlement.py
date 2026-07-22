"""Szabadság-jogosultság számítás (Mt. 116–125. §).

A magyar Munka Törvénykönyve szerint a szabadság-jogosultság az alábbiakból áll:

  Mt. 116. § — Alapszabadság: 20 nap (mindenkinek jár)

  Mt. 117. § — Életkor szerinti pótszabadság:
      25. évtől  + 1 nap
      28. évtől  + 2 nap
      31. évtől  + 3 nap
      33. évtől  + 4 nap
      35. évtől  + 5 nap
      37. évtől  + 6 nap
      39. évtől  + 7 nap
      41. évtől  + 8 nap
      43. évtől  + 9 nap
      45. évtől  + 10 nap (max)

  Mt. 118. § — Gyermekek után pótszabadság:
      1 gyermek    + 2 nap
      2 gyermek    + 4 nap
      3+ gyermek   + 7 nap

      Egyedülálló szülőnek + 1 további nap az első 16 év alatti gyermekért.

  Mt. 119. § — Fiatal munkavállaló (18 év alatt) + 5 nap
  Mt. 120. § — Fogyatékos munkavállaló + 5 nap

A képlet:
  Total = 20 + age_extra + child_extra + young_extra + disability_extra

A jogosultság **a tárgyév első napján** érvényes életkor / gyermekszám alapján
kerül meghatározásra (Mt. 117. § (3) bek.).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional


# Mt. 117. § - Életkor szerinti pótszabadság-tábla
AGE_EXTRA_DAYS: dict[int, int] = {
    25: 1, 28: 2, 31: 3, 33: 4, 35: 5,
    37: 6, 39: 7, 41: 8, 43: 9, 45: 10,
}


# Mt. 118. § - Gyermekek után járó pótszabadság
CHILD_EXTRA_DAYS: dict[int, int] = {
    1: 2,
    2: 4,
    3: 7,
}


# A pótszabadság gyermekenként legfeljebb 16 éves korig vehető figyelembe
CHILD_AGE_LIMIT = 16

# Mt. 119. § - Fiatal munkavállaló (18 év alatt)
YOUNG_WORKER_AGE_LIMIT = 18
YOUNG_WORKER_EXTRA_DAYS = 5

# Mt. 120. § - Fogyatékos munkavállaló
DISABLED_WORKER_EXTRA_DAYS = 5


@dataclass
class VacationEntitlement:
    """Egy munkavállaló adott évi szabadság-jogosultsága."""
    base_days: int = 20                  # Mt. 116. §
    age_extra_days: int = 0              # Mt. 117. §
    child_extra_days: int = 0            # Mt. 118. §
    single_parent_extra_days: int = 0    # Mt. 118. § (3) bek.
    young_worker_extra_days: int = 0     # Mt. 119. §
    disability_extra_days: int = 0       # Mt. 120. §

    @property
    def total_days(self) -> int:
        return (self.base_days + self.age_extra_days + self.child_extra_days
                + self.single_parent_extra_days + self.young_worker_extra_days
                + self.disability_extra_days)

    @property
    def breakdown_text(self) -> str:
        parts = [f"Alap: {self.base_days}"]
        if self.age_extra_days:
            parts.append(f"Életkor: +{self.age_extra_days}")
        if self.child_extra_days:
            parts.append(f"Gyermek: +{self.child_extra_days}")
        if self.single_parent_extra_days:
            parts.append(f"Egyedülálló: +{self.single_parent_extra_days}")
        if self.young_worker_extra_days:
            parts.append(f"Fiatal: +{self.young_worker_extra_days}")
        if self.disability_extra_days:
            parts.append(f"Fogyatékos: +{self.disability_extra_days}")
        return ", ".join(parts) + f" = {self.total_days} nap"


def _age_at(birth_date: date, ref_date: date) -> int:
    """Életkor a ref_date napján."""
    return (ref_date.year - birth_date.year
            - ((ref_date.month, ref_date.day) < (birth_date.month, birth_date.day)))


def _age_extra(age: int) -> int:
    """Életkor szerinti extra napok."""
    extra = 0
    for threshold in sorted(AGE_EXTRA_DAYS.keys()):
        if age >= threshold:
            extra = AGE_EXTRA_DAYS[threshold]
        else:
            break
    return extra


def _child_extra(eligible_children: int) -> int:
    """Gyermek-szám utáni extra (max 3 gyermek számít)."""
    if eligible_children >= 3:
        return CHILD_EXTRA_DAYS[3]
    return CHILD_EXTRA_DAYS.get(eligible_children, 0)


def calculate_entitlement(
    birth_date: date,
    tax_year: int,
    children: Optional[list[date]] = None,  # gyermekek születési dátuma
    is_single_parent: bool = False,
    is_disabled: bool = False,
) -> VacationEntitlement:
    """A teljes szabadság-jogosultság kiszámítása a Mt. szerint.

    Az életkor és gyermek-szám a tárgyév jan 1-i adat alapján.
    """
    ref_date = date(tax_year, 1, 1)
    age = _age_at(birth_date, ref_date)

    entitlement = VacationEntitlement()

    # Életkor (Mt. 117. §)
    entitlement.age_extra_days = _age_extra(age)

    # Gyermekek (Mt. 118. §) — csak 16 év alatti gyermekek számítanak
    if children:
        eligible = sum(1 for c in children if _age_at(c, ref_date) <= CHILD_AGE_LIMIT)
        entitlement.child_extra_days = _child_extra(eligible)

        # Egyedülálló szülő + 1 nap (Mt. 118. § (3) bek.)
        if is_single_parent and eligible >= 1:
            entitlement.single_parent_extra_days = 1

    # Fiatal munkavállaló (Mt. 119. §) — 18 alatt
    if age < YOUNG_WORKER_AGE_LIMIT:
        entitlement.young_worker_extra_days = YOUNG_WORKER_EXTRA_DAYS

    # Fogyatékos (Mt. 120. §)
    if is_disabled:
        entitlement.disability_extra_days = DISABLED_WORKER_EXTRA_DAYS

    return entitlement


def calculate_pro_rated_entitlement(
    birth_date: date,
    tax_year: int,
    employment_start: date,
    employment_end: Optional[date] = None,
    children: Optional[list[date]] = None,
    is_single_parent: bool = False,
    is_disabled: bool = False,
) -> tuple[VacationEntitlement, int]:
    """Az időarányos jogosultság (ha az adóévben részleges a foglalkoztatás).

    Visszaadja a teljes éves jogosultságot ÉS az időarányos napokat.
    """
    full = calculate_entitlement(
        birth_date, tax_year, children, is_single_parent, is_disabled,
    )

    year_start = date(tax_year, 1, 1)
    year_end = date(tax_year, 12, 31)

    actual_start = max(employment_start, year_start)
    actual_end = min(employment_end or year_end, year_end)

    if actual_end < year_start or actual_start > year_end:
        return full, 0

    days_in_year = (year_end - year_start).days + 1
    employed_days = (actual_end - actual_start).days + 1

    pro_rated = round(full.total_days * employed_days / days_in_year)
    return full, pro_rated

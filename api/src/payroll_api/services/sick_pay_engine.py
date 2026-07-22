"""Betegszabadság / táppénz számoló (Mt. 126 § + Eb. tv. 46. §).

A magyar betegellátás-szabályok 2026-ban:

  ┌───────────────────┬────────────────────────────────────────────────────────┐
  │ Időszak           │ Ki fizet, mennyit                                      │
  ├───────────────────┼────────────────────────────────────────────────────────┤
  │ 1-15. naptári nap │ **MUNKÁLTATÓ** fizet betegszabadság-díjat (Mt. 126):    │
  │                   │   70% távolléti díj. SZJA + járulékkötelezett.          │
  ├───────────────────┼────────────────────────────────────────────────────────┤
  │ 16. naptól         │ **NEAK** fizet TÁPPÉNZT (Eb. tv. 46. §) közvetlenül:    │
  │                   │   - 60%, ha biztosítási idő ≥ 730 nap (folyamatos)     │
  │                   │   - 50%, ha kevesebb VAGY kórház/fekvőbeteg            │
  │                   │ MUNKÁLTATÓ ITT NEM SZÁMFEJT — csak T1041-et bejelent.   │
  └───────────────────┴────────────────────────────────────────────────────────┘

A jelen modul:
  - Pure-funkcionális kalkulátor: bemenet a betegség kezdő- és záró-dátuma,
    a folyamatos biztosítási idő (napokban), kórházi-státusz; output a
    napi szintű részletezés és a munkáltató/NEAK-pénzbontás.
  - **NEM** tartja nyilván a folyamatos állapotot — azt a hívó kezeli a
    `sick_pay_period` DB-táblán át.
  - **NEM** generál admin-UI-t — ez külön feature-fejlesztés (lásd README).

A 15-napos éves keret (Mt. 126 § (1)) **éves** szabály: ha a dolgozó
adott évben már elhasznált pl. 12 nap betegszabadságot, akkor a friss
betegség első 3 napja munkáltatói, a többi NEAK. A hívónak kell
átadnia a `days_already_used_in_year` mezőt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum


class SickPayKind(str, Enum):
    """A napi besorolás."""
    EMPLOYER_PAID_70 = "employer_paid_70"                     # Mt. 126 § (2)
    NEAK_PAID_60 = "neak_paid_60"                              # Eb. tv. 46 § — 730+ nap
    NEAK_PAID_50_SHORT_INSURANCE = "neak_paid_50_short_insurance"
    NEAK_PAID_50_HOSPITAL = "neak_paid_50_hospital"


@dataclass
class SickPayDayEntry:
    """Egy napi besorolás."""
    day_index: int   # 1, 2, 3, … a betegség első napjától
    day_date: date
    kind: SickPayKind
    rate_pct: Decimal              # 0.70 / 0.60 / 0.50
    daily_pay: Decimal             # tényleges nap-Ft
    is_employer_paid: bool         # True = munkáltató, False = NEAK


@dataclass
class SickPayInput:
    """Egy betegség-időszak számolási bemenete."""
    start_date: date
    end_date: date                 # ÉS-szabály a végén — a hívó adja át
    daily_average_wage: Decimal    # tételenkénti táv-díj (Mt. 148-154 §)
    continuous_insurance_days: int = 730  # default: van 730 nap biztosítás
    is_hospital: bool = False
    # Az éves Mt. 126 § (1) 15-napos keretből a betegség kezdete előtt
    # már mennyi munkáltatói-betegszabadság-nap volt használva (0..15)
    days_already_used_in_year: int = 0


@dataclass
class SickPayResult:
    """A betegség-időszak teljes felbontása."""
    total_days: int
    employer_days: int
    employer_total_amount: Decimal
    neak_days: int
    neak_total_amount: Decimal        # tájékoztatás (a NEAK fizet ki, nem mi)
    daily_breakdown: list[SickPayDayEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def Q0(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def calculate_sick_pay(inp: SickPayInput) -> SickPayResult:
    """Egy betegség-időszak teljes felbontása nap-szinten.

    Munkáltatói-betegszabadság-szabály:
      - Évi max 15 nap a teljes folyó évre (Mt. 126 § (1))
      - A betegség első napjától számolva, amíg az éves keret tart
      - 70% távolléti díj

    NEAK-táppénz-szabály (Eb. tv. 46 §):
      - A 16. naptól, ha a 15 napos munkáltatói-keret kimerült
      - 60% (≥ 730 nap folyamatos biztosítás) / 50% (kevesebb v. kórház)
      - A NEAK fizet közvetlenül — a munkáltatónál a `daily_pay` 0
    """
    result = SickPayResult(
        total_days=0,
        employer_days=0,
        employer_total_amount=Decimal("0"),
        neak_days=0,
        neak_total_amount=Decimal("0"),
    )

    if inp.end_date < inp.start_date:
        result.warnings.append("end_date < start_date — érvénytelen.")
        return result

    days_in_period = (inp.end_date - inp.start_date).days + 1
    result.total_days = days_in_period

    # NEAK-mértékek meghatározása
    if inp.is_hospital:
        neak_kind = SickPayKind.NEAK_PAID_50_HOSPITAL
        neak_pct = Decimal("0.50")
    elif inp.continuous_insurance_days >= 730:
        neak_kind = SickPayKind.NEAK_PAID_60
        neak_pct = Decimal("0.60")
    else:
        neak_kind = SickPayKind.NEAK_PAID_50_SHORT_INSURANCE
        neak_pct = Decimal("0.50")

    # Évi 15-napos munkáltatói keret figyelése
    remaining_employer_days = max(0, 15 - inp.days_already_used_in_year)

    for i in range(days_in_period):
        day_index = i + 1
        day_date = inp.start_date + timedelta(days=i)

        # Az első 15 napon (a folyó-éves keret erejéig) munkáltatói-betegszabadság
        if day_index <= 15 and remaining_employer_days > 0:
            kind = SickPayKind.EMPLOYER_PAID_70
            rate = Decimal("0.70")
            daily_pay = Q0(inp.daily_average_wage * rate)
            result.employer_days += 1
            result.employer_total_amount += daily_pay
            result.daily_breakdown.append(SickPayDayEntry(
                day_index=day_index,
                day_date=day_date,
                kind=kind,
                rate_pct=rate,
                daily_pay=daily_pay,
                is_employer_paid=True,
            ))
            remaining_employer_days -= 1
        else:
            # 16+ napon NEAK fizet
            kind = neak_kind
            daily_pay = Q0(inp.daily_average_wage * neak_pct)
            result.neak_days += 1
            result.neak_total_amount += daily_pay
            result.daily_breakdown.append(SickPayDayEntry(
                day_index=day_index,
                day_date=day_date,
                kind=kind,
                rate_pct=neak_pct,
                daily_pay=daily_pay,
                is_employer_paid=False,
            ))

    if result.neak_days > 0:
        result.warnings.append(
            f"A {result.neak_days} NEAK-fizetett nap után a munkáltató NEM "
            f"számfejt — a NEAK közvetlenül utal a dolgozónak. "
            f"Bejelentési kötelezettség: T1041 'munkaviszony szünetelése' (16. naptól)."
        )

    if inp.days_already_used_in_year >= 15 and inp.start_date.year == inp.end_date.year:
        result.warnings.append(
            f"Az éves 15 napos munkáltatói betegszabadság-keret "
            f"kimerült ({inp.days_already_used_in_year} nap). Ez a betegség "
            f"első naptól NEAK-táppénz."
        )

    return result

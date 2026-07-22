"""Bérpótlékok számítása — Mt. 140–145. §

A magyar Munka Törvénykönyve a következő bérpótlékokat írja elő:

  Mt. 140. § — Vasárnapi pótlék: 50%
  Mt. 141. § — Munkaszüneti napi pótlék: 100%
  Mt. 142. § — Éjszakai pótlék: 15% (22:00 – 06:00 között végzett munkáért)
  Mt. 143. § — Műszakpótlék: 30% (több műszakos rendben végzett munka)
  Mt. 144. § — Készenléti pótlék: 20% (a munkaviszonyban lévő ideje alatt rendelkezésre áll)
  Mt. 145. § — Túlóra-pótlék: 50% (rendkívüli munkaidő, hétköznap)

  ÉS:
    - vasárnapi munka rendkívüli munkaidőben: 50% + 100% = 150%
    - munkaszüneti napi rendkívüli: 100% + 100% = 200%
    - éjszakai túlmunka: 15% + 50% = 65%

A pótlékok alapja a Mt. 145. § szerinti **alapbér** (alapbér / havi
munkaóra-szám × pótlék-óra-szám).

Ez a modul:
  1. Egy adott bérelemenkénti pótlék-arányt számol
  2. Több pótlék együttes alkalmazásánál a magyar gyakorlat szerinti
     összeadást alkalmazza (nem szorzandó!)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum


class PremiumKind(str, Enum):
    """A pótlék-típusok kódolása (a wage_code.code-okhoz illeszkedik)."""
    SUNDAY = "0501"          # Vasárnapi pótlék (50%)
    HOLIDAY = "0502"         # Munkaszüneti nap (100%)
    NIGHT = "0503"           # Éjszakai (15%)
    SHIFT = "0504"           # Műszakpótlék (30%)
    STANDBY = "0505"         # Készenléti (20%)
    OVERTIME_WEEKDAY = "0510"  # Hétköznapi túlóra (50%)
    OVERTIME_SUNDAY = "0511"   # Vasárnapi túlóra (150%)
    OVERTIME_HOLIDAY = "0512"  # Munkaszüneti napi túlóra (200%)
    OVERTIME_NIGHT = "0513"    # Éjszakai túlóra (65%)


# Pótlék-arányok (a havi alapbér %-ában az adott órára vetítve)
PREMIUM_RATES: dict[PremiumKind, Decimal] = {
    PremiumKind.SUNDAY: Decimal("0.50"),
    PremiumKind.HOLIDAY: Decimal("1.00"),
    PremiumKind.NIGHT: Decimal("0.15"),
    PremiumKind.SHIFT: Decimal("0.30"),
    PremiumKind.STANDBY: Decimal("0.20"),
    PremiumKind.OVERTIME_WEEKDAY: Decimal("0.50"),
    PremiumKind.OVERTIME_SUNDAY: Decimal("1.50"),
    PremiumKind.OVERTIME_HOLIDAY: Decimal("2.00"),
    PremiumKind.OVERTIME_NIGHT: Decimal("0.65"),
}


# Magyar munkaszüneti napok 2026 (a kormány által közzétett munkaszüneti napok)
HUNGARIAN_HOLIDAYS_2026: set[date] = {
    date(2026, 1, 1),    # Újév
    date(2026, 3, 15),   # 1848-as forradalom
    date(2026, 4, 3),    # Nagypéntek
    date(2026, 4, 5),    # Húsvét vasárnap
    date(2026, 4, 6),    # Húsvéthétfő
    date(2026, 5, 1),    # Munka ünnepe
    date(2026, 5, 24),   # Pünkösd vasárnap
    date(2026, 5, 25),   # Pünkösdhétfő
    date(2026, 8, 20),   # Államalapítás
    date(2026, 10, 23),  # 1956-os forradalom
    date(2026, 11, 1),   # Mindenszentek
    date(2026, 12, 25),  # Karácsony
    date(2026, 12, 26),  # Karácsony 2. napja
}

NIGHT_SHIFT_START = time(22, 0)
NIGHT_SHIFT_END = time(6, 0)


@dataclass
class HourClassification:
    """Egy óra osztályozása."""
    hour_count: Decimal
    is_sunday: bool
    is_holiday: bool
    is_night: bool
    is_overtime: bool


@dataclass
class WagePremium:
    """Egy konkrét pótlék-tétel."""
    kind: PremiumKind
    hours: Decimal
    base_hourly_rate: Decimal     # Az alapbér / órás vetülete
    rate_pct: Decimal             # Pótlék %
    amount: Decimal


def _is_night_hour(start: datetime) -> bool:
    """Egy adott órát éjszakai-ra besorol."""
    h = start.time()
    return h >= NIGHT_SHIFT_START or h < NIGHT_SHIFT_END


def classify_work_hours(
    start: datetime,
    end: datetime,
    daily_standard_hours: Decimal,
) -> list[HourClassification]:
    """Egy munkavégzés-időszakot óránként osztályoz.

    Visszaad egy listát: minden óra annyi tétellel mint amennyi órát
    a munkavállaló végzett.
    """
    if end <= start:
        return []

    hours: list[HourClassification] = []
    cursor = start
    daily_acc = Decimal("0")

    while cursor < end:
        next_hour = cursor + timedelta(hours=1)
        if next_hour > end:
            duration = Decimal(str((end - cursor).total_seconds() / 3600))
            cursor_end = end
        else:
            duration = Decimal("1")
            cursor_end = next_hour

        is_overtime = daily_acc >= daily_standard_hours

        hours.append(HourClassification(
            hour_count=duration,
            is_sunday=cursor.weekday() == 6,  # 6 = vasárnap
            is_holiday=cursor.date() in HUNGARIAN_HOLIDAYS_2026,
            is_night=_is_night_hour(cursor),
            is_overtime=is_overtime,
        ))

        daily_acc += duration
        cursor = cursor_end

    return hours


def calculate_premiums(
    hours: list[HourClassification],
    monthly_base_wage: Decimal,
    monthly_standard_hours: Decimal = Decimal("174"),
) -> list[WagePremium]:
    """Egy munkanap óráiból kiszámolja a járó pótlékokat.

    Magyar gyakorlat: a pótlékokat összeadjuk (nem szorzandó!), és a
    legmagasabb kombinációt alkalmazzuk.
    """
    if monthly_base_wage <= 0:
        return []

    base_hourly = monthly_base_wage / monthly_standard_hours

    # Aggregátorok pótlék-típusonként
    sunday_h = Decimal("0")
    holiday_h = Decimal("0")
    night_h = Decimal("0")
    overtime_weekday_h = Decimal("0")
    overtime_sunday_h = Decimal("0")
    overtime_holiday_h = Decimal("0")
    overtime_night_h = Decimal("0")

    for h in hours:
        if h.is_overtime:
            if h.is_holiday:
                overtime_holiday_h += h.hour_count
            elif h.is_sunday:
                overtime_sunday_h += h.hour_count
            elif h.is_night:
                overtime_night_h += h.hour_count
            else:
                overtime_weekday_h += h.hour_count
        else:
            if h.is_holiday:
                holiday_h += h.hour_count
            if h.is_sunday and not h.is_holiday:
                sunday_h += h.hour_count
            if h.is_night:
                night_h += h.hour_count

    premiums: list[WagePremium] = []

    def _add_if(kind: PremiumKind, hh: Decimal):
        if hh > 0:
            rate = PREMIUM_RATES[kind]
            amount = (base_hourly * rate * hh).quantize(Decimal("1"))
            premiums.append(WagePremium(
                kind=kind, hours=hh,
                base_hourly_rate=base_hourly.quantize(Decimal("0.01")),
                rate_pct=rate, amount=amount,
            ))

    _add_if(PremiumKind.SUNDAY, sunday_h)
    _add_if(PremiumKind.HOLIDAY, holiday_h)
    _add_if(PremiumKind.NIGHT, night_h)
    _add_if(PremiumKind.OVERTIME_WEEKDAY, overtime_weekday_h)
    _add_if(PremiumKind.OVERTIME_SUNDAY, overtime_sunday_h)
    _add_if(PremiumKind.OVERTIME_HOLIDAY, overtime_holiday_h)
    _add_if(PremiumKind.OVERTIME_NIGHT, overtime_night_h)

    return premiums


def total_premium_amount(premiums: list[WagePremium]) -> Decimal:
    """A pótlékok összege."""
    return sum((p.amount for p in premiums), Decimal("0"))

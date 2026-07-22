"""Fizetett távollét díjazása — távolléti díj (Mt. 148-149. §, 126. §).

A munkáltató által fizetett távollétek (szabadság, betegszabadság) díja a
*távolléti díj* alapján számolódik:

  - Mt. 148-149. §: havi alapbérnél az egy órára járó távolléti díj a havi
    alapbért osztva 174 órával (általános teljes — 40 óra/hét — munkaidő esetén;
    ettől eltérő/rész-munkaidőnél a 174 óra időarányos részével). A napi
    távolléti díj az óradíj × a napi munkaóra-szám (heti óra / 5).
    Teljes munkaidőnél ez = havi alapbér / 174 × 8.
  - Mt. 116-118. §: a szabadság díja a (100%-os) távolléti díj.
  - Mt. 126. §: a betegszabadság (naptári évenként max. 15 munkanap, a munkáltató
    fizeti) díja a távolléti díj 70%-a.

A táppénzt (a 15 nap betegszabadság után) a TB folyósítja — NEM a munkáltató
fizeti, ezért a munkáltatói fizetett-távollétbe NEM számít bele (ahogy a GYED,
GYES, fizetés nélküli szabadság sem).

Források:
  - https://ado.hu/munkaugyek/a-tavolleti-dij-szamitasa/
  - https://ado.hu/munkaugyek/tavolleti-dij-es-munkaber-az-uj-mt-szerint/
  - Mt. (2012. évi I. tv.) 126. §, 148-149. §
"""
from __future__ import annotations

from decimal import Decimal

# Mt. 136. § szerinti osztószám teljes (40 óra/hét) munkaidőnél: a 12 hónap
# munkanapjainak átlagából adódó 174 óra.
STANDARD_MONTHLY_HOURS = Decimal("174")
FULL_WEEKLY_HOURS = Decimal("40")

# absence_kind → a MUNKÁLTATÓ által fizetett távolléti díj aránya.
# Ami nincs a táblában (sick_pay/táppénz, gyed, gyes, unpaid_leave, military_service
# stb.) → nem munkáltatói fizetett távollét, ezért nem számoljuk.
PAID_ABSENCE_RATE: dict[str, Decimal] = {
    "vacation": Decimal("1.00"),         # éves szabadság — 100%
    "extra_vacation": Decimal("1.00"),   # pótszabadság — 100%
    "sick_leave_paid": Decimal("0.70"),  # betegszabadság (Mt. 126. §) — 70%
}


def tavolleti_dij_daily(monthly_base_wage: Decimal, weekly_hours: Decimal) -> Decimal:
    """Napi (100%-os) távolléti díj havi alapbérből (Mt. 148-149. §).

    óradíj = havi alapbér / (174 × heti_óra/40)
    napi   = óradíj × (heti_óra / 5)

    Teljes (40 órás) munkaidőnél ez = havi alapbér / 174 × 8.
    """
    weekly = weekly_hours if weekly_hours and weekly_hours > 0 else FULL_WEEKLY_HOURS
    divisor = STANDARD_MONTHLY_HOURS * (weekly / FULL_WEEKLY_HOURS)
    hourly = monthly_base_wage / divisor
    daily_hours = weekly / Decimal("5")
    return hourly * daily_hours


def paid_absence_amount(absence_days_by_kind: dict[str, int],
                        monthly_base_wage: Decimal,
                        weekly_hours: Decimal) -> tuple[Decimal, int]:
    """A munkáltató által fizetett távollét össz-összege (Ft, kerekítve) és a
    fizetett napok száma.

    `absence_days_by_kind`: {absence_kind: munkanapok száma}.
    Csak a PAID_ABSENCE_RATE-ben szereplő kindek számítanak; a többi (táppénz,
    GYED, fizetés nélküli) kimarad.
    Visszaad: (összeg, fizetett_napok).
    """
    daily = tavolleti_dij_daily(monthly_base_wage, weekly_hours)
    total = Decimal("0")
    paid_days = 0
    for kind, days in absence_days_by_kind.items():
        rate = PAID_ABSENCE_RATE.get(kind)
        if rate is None:
            continue
        total += daily * rate * Decimal(int(days))
        paid_days += int(days)
    return total.quantize(Decimal("1")), paid_days


def unpaid_shortfall_days(absence_days_by_kind: dict[str, int]) -> Decimal:
    """A bruttóból (időarányosítással) kieső munkanap-ekvivalens a nem teljesen
    fizetett távollétek miatt.

    A magyar konvenció: a havi alapbér a teljes hónapra szól, és a worked_days /
    workdays_in_month aránnyal időarányosítjuk. A nem (teljesen) fizetett
    távollét-napokkal csökkenteni kell a worked_days-t:

      hiány = Σ (1 − munkáltatói_fizetési_arány) × napok

    - szabadság/pótszabadság (100%) → 0 (a teljes bér jár, nem csökkent)
    - betegszabadság (70%) → 0.3 × napok
    - fizetés nélküli / táppénz / GYED / GYES / stb. (0%) → a teljes nap

    Ezzel a motor időarányosítása adja a helyes nettót, külön jövedelem-injektálás
    nélkül.
    """
    total = Decimal("0")
    for kind, days in absence_days_by_kind.items():
        rate = PAID_ABSENCE_RATE.get(kind, Decimal("0"))
        total += (Decimal("1") - rate) * Decimal(int(days))
    return total

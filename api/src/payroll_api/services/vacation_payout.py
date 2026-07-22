"""Szabadságmegváltás kilépéskor (Mt. 125. §).

A munkaviszony megszűnésekor a ki nem vett, időarányos szabadságot a munkáltató
köteles pénzben megváltani:

    megváltás = maradék (időarányos) szabadságnap × napi távolléti díj

A napi távolléti díj az `absence_pay.tavolleti_dij_daily` szerint (Mt. 148-149. §:
havi alapbér / 174 × napi munkaóra), így a megváltás konzisztens a fizetett
távollét díjazásával. A megváltás a kilépés havi pay-runjában nem rendszeres
jövedelemként adózik (SZJA + tb-járulék + szocho), mint a munkabér.

A maradék napokat a hívó (DB-réteg) az időarányos jogosultságból
(`vacation_entitlement.calculate_pro_rated_entitlement`) és a már kivett
szabadságból képzi; ez a modul a pénzbeli megváltást számolja (pure).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .absence_pay import tavolleti_dij_daily


@dataclass
class VacationPayout:
    """A szabadságmegváltás eredménye."""
    remaining_days: Decimal   # a megváltott (maradék) napok (>= 0)
    daily_rate: Decimal       # napi távolléti díj (Ft, kerekítve)
    amount: Decimal           # a megváltás összege (Ft, kerekítve)


def calculate_vacation_payout(
    remaining_days: Decimal,
    monthly_base_wage: Decimal,
    weekly_hours: Decimal,
) -> VacationPayout:
    """A ki nem vett szabadság pénzbeli megváltása (Mt. 125. §).

    megváltás = max(0, maradék nap) × napi távolléti díj.

    Negatív (túlvett) egyenlegnél a megváltás 0 — a túlvett szabadság
    visszakövetelése külön jogi eljárás, ezt itt nem kezeljük.
    """
    days = remaining_days if remaining_days > Decimal("0") else Decimal("0")
    daily = tavolleti_dij_daily(monthly_base_wage, weekly_hours)
    amount = (daily * days).quantize(Decimal("1"))
    return VacationPayout(
        remaining_days=days,
        daily_rate=daily.quantize(Decimal("1")),
        amount=amount,
    )

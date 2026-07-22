"""Végkielégítés-számítás Mt. 77 § alapján.

A jogszabály alapján:

    Mt. 77. § (3) bekezdés — alap-végkielégítés a munkaviszony tartama alapján:
        3 év <= service < 5:  1 havi távolléti díj
        5 év <= service < 10: 2 havi
        10 év <= service < 15: 3 havi
        15 év <= service < 20: 4 havi
        20 év <= service < 25: 5 havi
        25 év <=:              6 havi

    Mt. 77. § (4) bekezdés — bónusz az öregségi nyugdíjkorhatár előtt 5 évvel:
        3 <= service < 10:  +1 havi
        10 <= service < 20: +2 havi
        20 <= service:      +3 havi

    Mt. 77. § (5) bekezdés — NEM jár, ha:
        - a munkavállaló nyugdíjasnak minősül
        - a felmondás alapja a munkavállaló munkaviszonnyal kapcsolatos
          magatartása (Mt. 78 § felmondás), vagy
        - a felmondás a munkavállaló képességeivel összefüggő ok (kivéve egészségi)

Adózási rendelkezések (Szja tv. szerint):
    A végkielégítés ADÓKÖTELES jövedelem (Szja-alapba tartozik).
    Ugyanúgy jár utána TBJ + szocho, mint a normál bér után.

Az "átlagkereset" definíciója Mt. 148-154 §-en alapul (távolléti díj). A
számítási logika önálló modul, ezt MOST NEM IMPLEMENTÁLJUK — a hívónak kell
átadnia.

Pure-funkcionális — DB-érintés nélkül.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class SeveranceInput:
    """Végkielégítés-számítás bemenete."""
    # A munkaviszony eltöltött évei (csonkítva — 3.9 év = 3 év)
    years_of_service: int
    # Havi távolléti díj (a Mt. 148-154 § szerint külön számolt érték).
    # A hívónak kell összerakni; ide csak a végeredmény jön.
    monthly_average_wage: Decimal
    # Az öregségi nyugdíjkorhatárig hátralévő évek. Ha 5 vagy kevesebb,
    # az Mt. 77 § (4) bek. szerinti emelkedés jár.
    # Ha None, akkor nem alkalmazunk bónuszt.
    years_until_retirement: int | None = None
    # Igaz, ha a felmondás a munkavállaló viselkedése vagy képessége
    # miatti, vagy a munkavállaló nyugdíjasnak minősül (Mt. 77 § (5)).
    # Ekkor NEM jár végkielégítés.
    excluded_by_77_5: bool = False


@dataclass
class SeveranceResult:
    """Végkielégítés-számítás eredménye."""
    base_months: int = 0
    bonus_months: int = 0
    total_months: int = 0
    total_amount: Decimal = Decimal("0")
    explanation: list[str] = field(default_factory=list)


def calculate_severance_pay(inp: SeveranceInput) -> SeveranceResult:
    """Mt. 77 § alapján kiszámolja a végkielégítést.

    Pure function — semmilyen DB-érintés. A hívónak kell előzetesen
    eldöntenie, hogy a felmondás-ok kizáró-e (Mt. 77 § (5)).
    """
    result = SeveranceResult()

    if inp.excluded_by_77_5:
        result.explanation.append(
            "Mt. 77 § (5) szerinti kizáró ok — nem jár végkielégítés."
        )
        return result

    if inp.years_of_service < 3:
        result.explanation.append(
            f"Munkaviszony tartama ({inp.years_of_service} év) < 3 év — "
            "Mt. 77 § (3) szerint nem jár végkielégítés."
        )
        return result

    # Mt. 77 § (3) bek. — alap-mértékek
    if inp.years_of_service < 5:
        result.base_months = 1
    elif inp.years_of_service < 10:
        result.base_months = 2
    elif inp.years_of_service < 15:
        result.base_months = 3
    elif inp.years_of_service < 20:
        result.base_months = 4
    elif inp.years_of_service < 25:
        result.base_months = 5
    else:  # 25+
        result.base_months = 6

    result.explanation.append(
        f"Mt. 77 § (3): {inp.years_of_service} év munkaviszony → "
        f"{result.base_months} havi alap-végkielégítés."
    )

    # Mt. 77 § (4) bek. — 55+ év feletti bónusz
    if inp.years_until_retirement is not None and inp.years_until_retirement <= 5:
        if 3 <= inp.years_of_service < 10:
            result.bonus_months = 1
        elif 10 <= inp.years_of_service < 20:
            result.bonus_months = 2
        else:  # 20+
            result.bonus_months = 3
        result.explanation.append(
            f"Mt. 77 § (4): nyugdíjkorhatár előtt {inp.years_until_retirement} évvel → "
            f"+{result.bonus_months} havi bónusz."
        )

    result.total_months = result.base_months + result.bonus_months
    result.total_amount = (
        inp.monthly_average_wage * Decimal(result.total_months)
    ).quantize(Decimal("1"))

    result.explanation.append(
        f"Összesen: {result.total_months} havi × {inp.monthly_average_wage} Ft "
        f"= {result.total_amount} Ft (adóköteles, Szja + TBJ + szocho).",
    )

    return result

"""Munkába járás térítés + mobilitási célú lakhatási támogatás.

Pure-funkcionális számolók a hatályos 2026-os szabályok szerint:

  - **Munkába járás** (39/2010. Korm. rend.):
      * Saját autóval: kötelező min. 18 Ft/km; max 30 Ft/km adómentes.
      * Közösségi közlekedés bérlete: min. 86% kötelező, max 100% adómentes.

  - **Mobilitási célú lakhatási támogatás** (Szja tv. 1. sz. mell. 9.7 pont):
      * Sávos adómentes plafon a min.bér %-ában:
          1-24. hó: 40 %
         25-48. hó: 25 %
         49-60. hó: 15 %
      * Feltételek: határozatlan idejű, heti 36+ órás munkaviszony, ÉS
        állandó lakóhely-munkavégzés-távolság ≥ 60 km, VAGY tömegközlekedéses
        oda+vissza-idő ≥ 3 óra/nap. **A jogosultság-ellenőrzést a hívó végzi.**
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from .payroll_engine import TaxConstantKind, TaxConstants


def Q0(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


@dataclass
class CommuteCarReimbursement:
    """Saját autós munkába járás-térítés eredménye."""
    daily_km: Decimal
    days_worked: int
    rate_per_km: Decimal
    mandatory_min_amount: Decimal
    max_exempt_amount: Decimal
    actual_amount: Decimal
    exempt_portion: Decimal
    taxable_overflow: Decimal
    warnings: list[str] = field(default_factory=list)


def calculate_commute_car_reimbursement(
    daily_km: Decimal,
    days_worked: int,
    rate_per_km: Decimal,
    tc: TaxConstants,
) -> CommuteCarReimbursement:
    """Saját autóval munkába járás térítés-számoló.

    A `rate_per_km` a megállapodás szerinti Ft/km. A modul ellenőrzi:
      - ≥ 18 Ft/km (kötelező-minimum, 39/2010 Korm. rend.)
      - ≤ 30 Ft/km (adómentes-maximum)
      - Az ezt meghaladó rész munkabérként adózik (taxable_overflow)
    """
    min_huf = tc.get(TaxConstantKind.COMMUTE_KM_MIN_MANDATORY_HUF)
    max_huf = tc.get(TaxConstantKind.COMMUTE_KM_MAX_EXEMPT_HUF)

    daily_km_total_per_day = daily_km * Decimal(2)  # oda + vissza
    total_km = daily_km_total_per_day * Decimal(days_worked)

    actual = Q0(total_km * rate_per_km)
    mandatory_min = Q0(total_km * min_huf)
    max_exempt = Q0(total_km * max_huf)

    warnings: list[str] = []
    if rate_per_km < min_huf:
        warnings.append(
            f"⚠ A megadott térítés {rate_per_km} Ft/km kevesebb a kötelező "
            f"minimumnál ({min_huf} Ft/km, 39/2010. Korm. rend.)."
        )

    if actual <= max_exempt:
        exempt = actual
        taxable = Decimal("0")
    else:
        exempt = max_exempt
        taxable = actual - max_exempt
        warnings.append(
            f"A térítés meghaladja a max. adómentes szintet ({max_huf} Ft/km × "
            f"{total_km:.0f} km = {max_exempt:.0f} Ft). A {taxable:.0f} Ft "
            f"többletre munkabérként adózás."
        )

    return CommuteCarReimbursement(
        daily_km=daily_km,
        days_worked=days_worked,
        rate_per_km=rate_per_km,
        mandatory_min_amount=mandatory_min,
        max_exempt_amount=max_exempt,
        actual_amount=actual,
        exempt_portion=exempt,
        taxable_overflow=taxable,
        warnings=warnings,
    )


@dataclass
class CommutePassReimbursement:
    """Bérlet/jegy munkába járás-térítés eredménye."""
    monthly_pass_price: Decimal
    reimbursement_pct: Decimal       # 0.86 = 86%, 1.00 = 100%
    actual_amount: Decimal
    mandatory_min_amount: Decimal    # 86%
    max_exempt_amount: Decimal       # 100%
    exempt_portion: Decimal
    taxable_overflow: Decimal
    warnings: list[str] = field(default_factory=list)


def calculate_commute_pass_reimbursement(
    monthly_pass_price: Decimal,
    reimbursement_pct: Decimal = Decimal("1.00"),
) -> CommutePassReimbursement:
    """Bérlet/jegy térítés-számoló. Default 100 %-os térítés (adómentes).

    Az adómentes-tartomány 86-100 % között van; az ezt meghaladó rész
    munkabérként adózik. (A 100 % feletti rész jellemzően nem fordul elő,
    de az engine kezeli, ha a hívó atyaként ezt beadja.)
    """
    mandatory_min = Q0(monthly_pass_price * Decimal("0.86"))
    max_exempt = monthly_pass_price  # 100%
    actual = Q0(monthly_pass_price * reimbursement_pct)

    warnings: list[str] = []
    if reimbursement_pct < Decimal("0.86"):
        warnings.append(
            f"⚠ A bérlet-térítés {reimbursement_pct * 100:.0f}% kevesebb a "
            f"kötelező 86%-nál (39/2010. Korm. rend.)."
        )

    if actual <= max_exempt:
        exempt = actual
        taxable = Decimal("0")
    else:
        exempt = max_exempt
        taxable = actual - max_exempt

    return CommutePassReimbursement(
        monthly_pass_price=monthly_pass_price,
        reimbursement_pct=reimbursement_pct,
        actual_amount=actual,
        mandatory_min_amount=mandatory_min,
        max_exempt_amount=max_exempt,
        exempt_portion=exempt,
        taxable_overflow=taxable,
        warnings=warnings,
    )


@dataclass
class MobilityHousingResult:
    """Mobilitási célú lakhatási támogatás eredménye."""
    months_in_employment: int
    monthly_support_amount: Decimal
    applicable_pct: Decimal
    monthly_exempt_cap: Decimal
    exempt_portion: Decimal
    taxable_overflow: Decimal
    warnings: list[str] = field(default_factory=list)


def calculate_mobility_housing_support(
    months_in_employment: int,
    monthly_support_amount: Decimal,
    tc: TaxConstants,
) -> MobilityHousingResult:
    """Mobilitási célú lakhatási támogatás adómentes-cap-számoló.

    Bemenet: hányadik hónapban a foglalkoztatás (1, 2, …, 60+), és a havi
    bruttó támogatás-összege.

    Sávos adómentes plafon a min.bér %-ában:
        1-24.  hó: 40 %
        25-48. hó: 25 %
        49-60. hó: 15 %
        60. hó után: 0 %

    A `wage_income`-ba a `taxable_overflow` kerül; a `tax_exempt` rész a
    `non_taxable_payment`-csoportba (0703 wage_code-on át).
    """
    min_wage = tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS)

    if months_in_employment < 1:
        applicable_pct = Decimal("0")
    elif months_in_employment <= 24:
        applicable_pct = tc.get(TaxConstantKind.MOBILITY_HOUSING_FIRST_24MO_PCT)
    elif months_in_employment <= 48:
        applicable_pct = tc.get(TaxConstantKind.MOBILITY_HOUSING_SECOND_24MO_PCT)
    elif months_in_employment <= 60:
        applicable_pct = tc.get(TaxConstantKind.MOBILITY_HOUSING_FOLLOWUP_12MO_PCT)
    else:
        applicable_pct = Decimal("0")

    monthly_exempt_cap = Q0(min_wage * applicable_pct)

    warnings: list[str] = []
    if applicable_pct == 0:
        if months_in_employment > 60:
            warnings.append(
                f"60. hó után már nem jár az adómentes mobilitási támogatás "
                f"({months_in_employment}. hónap). A teljes összeg adóköteles."
            )

    if monthly_support_amount <= monthly_exempt_cap:
        exempt = monthly_support_amount
        taxable = Decimal("0")
    else:
        exempt = monthly_exempt_cap
        taxable = monthly_support_amount - monthly_exempt_cap
        warnings.append(
            f"A havi támogatás ({monthly_support_amount:.0f} Ft) meghaladja az "
            f"adómentes cap-et ({monthly_exempt_cap:.0f} Ft, min.bér × "
            f"{applicable_pct * 100:.0f}%). A {taxable:.0f} Ft többlet munkabérként adózik."
        )

    return MobilityHousingResult(
        months_in_employment=months_in_employment,
        monthly_support_amount=monthly_support_amount,
        applicable_pct=applicable_pct,
        monthly_exempt_cap=monthly_exempt_cap,
        exempt_portion=exempt,
        taxable_overflow=taxable,
        warnings=warnings,
    )

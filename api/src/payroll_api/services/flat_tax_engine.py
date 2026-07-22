"""Átalányadós egyéni vállalkozó (átalányadó) bérszámfejtő motor.

A 2026.01.01-től hatályos szabály (Szja 50-57/B § + Tbj.):

  - Az adóalap = bevétel − költséghányad. A költséghányad tevékenység-típus
    szerint differenciált:
        * 40 % költséghányad: általános eset (Szja 53. § (1))
        * 80 % költséghányad: meghatározott tevékenységek (Szja 53. § (2))
        * 90 % költséghányad: kiskereskedelmi tevékenység (Szja 53. § (3))

  - **Adómentes plafon (Szja 53. § (5))**: az éves átalányban megállapított
    jövedelem **éves minimálbér FELÉIG** adómentes (SZJA-ra).
    2026: min.bér 322 800 × 12 / 2 = **1 936 800 Ft / év**.

  - **Járulékfizetés**: a járulékalap (Tbj. szerint) MINIMUM a min.bér × 112.5 %,
    akkor is, ha a tényleges átalányos jövedelem ennél kevesebb (főfoglalkozású
    EV-ként). Mellékállásnál a tényleges. Lásd a `payroll_engine.py`
    `is_self_employed_primary` ágat.

A jelen modul az ÉVES átalányadó-számítás kerete. A havi szintű
SZJA-előleg-számolást a `payroll_engine.calculate_pay_run()` végzi
(a hívó küldje át a `cost_share_pct`-t és a flat-tax-specifikus
input-mezőket).

Pure-funkcionális — DB-érintés nélkül.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum


class FlatTaxCostShare(int, Enum):
    """A három választható költséghányad-mérték (Szja 53. §)."""
    GENERAL_40 = 40              # 40 %, általános
    SPECIFIED_ACTIVITIES_80 = 80 # 80 %, Szja 53. § (2)
    RETAIL_90 = 90               # 90 %, kiskereskedelem


@dataclass
class FlatTaxInput:
    """Éves átalányadós EV-számítás bemenete."""
    period_year: int
    # Az évi halmozott bruttó bevétel (a hónapok összes pénzügyi bevétele).
    annual_gross_revenue: Decimal
    # A választott költséghányad-mérték (a vállalkozó nyilatkozata szerint).
    cost_share: FlatTaxCostShare = FlatTaxCostShare.GENERAL_40
    # Az éves minimálbér / 2 — a SZJA-mentes plafon (Szja 53. § (5)).
    # 2026: 322 800 × 12 / 2 = 1 936 800 Ft. A hívó adja át.
    annual_tax_exempt_cap: Decimal = Decimal("0")


@dataclass
class FlatTaxResult:
    """Éves átalányadós számítás eredménye."""
    deductible_cost_amount: Decimal = Decimal("0")
    annual_tax_base: Decimal = Decimal("0")       # bevétel - költséghányad
    tax_exempt_amount: Decimal = Decimal("0")     # mennyi a mentes részből kihasználva
    annual_taxable_amount: Decimal = Decimal("0") # a cap felett, 15 % SZJA-köteles
    annual_szja: Decimal = Decimal("0")            # 15 % × taxable
    warnings: list[str] = field(default_factory=list)


def Q0(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def calculate_flat_tax_annual(inp: FlatTaxInput) -> FlatTaxResult:
    """Éves átalányadós SZJA-számolás. Pure function.

    A számítás:
        1. deductible = bevétel × cost_share / 100
        2. adóalap = bevétel - deductible
        3. ha adóalap < éves cap → adómentes
           különben: taxable = adóalap - cap, SZJA = taxable × 15 %
    """
    result = FlatTaxResult()

    if inp.annual_gross_revenue <= 0:
        result.warnings.append("Nincs éves bevétel — nincs SZJA-számolás.")
        return result

    if inp.annual_tax_exempt_cap <= 0:
        raise ValueError(
            "FlatTaxInput.annual_tax_exempt_cap kötelező — általában éves "
            "minimálbér / 2. 2026: 1 936 800 Ft."
        )

    cost_share_pct = Decimal(inp.cost_share.value)
    result.deductible_cost_amount = Q0(
        inp.annual_gross_revenue * cost_share_pct / Decimal("100")
    )
    result.annual_tax_base = Q0(
        inp.annual_gross_revenue - result.deductible_cost_amount
    )

    if result.annual_tax_base <= inp.annual_tax_exempt_cap:
        # Teljes adómentes
        result.tax_exempt_amount = result.annual_tax_base
        result.annual_taxable_amount = Decimal("0")
        result.annual_szja = Decimal("0")
        result.warnings.append(
            f"Az átalányos jövedelem ({result.annual_tax_base} Ft) az éves "
            f"adómentes plafon ({inp.annual_tax_exempt_cap} Ft) alatt — SZJA 0."
        )
    else:
        result.tax_exempt_amount = inp.annual_tax_exempt_cap
        result.annual_taxable_amount = result.annual_tax_base - inp.annual_tax_exempt_cap
        result.annual_szja = Q0(result.annual_taxable_amount * Decimal("0.15"))
        result.warnings.append(
            f"Az átalányos jövedelem meghaladja a plafont — adóköteles rész: "
            f"{result.annual_taxable_amount} Ft, SZJA: {result.annual_szja} Ft."
        )

    return result

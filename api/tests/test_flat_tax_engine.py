"""Átalányadós EV (Szja 50-57/B §) engine tesztek."""
from decimal import Decimal

import pytest

from payroll_api.services.flat_tax_engine import (
    FlatTaxCostShare,
    FlatTaxInput,
    calculate_flat_tax_annual,
)

# 2026: éves min.bér / 2 = 322 800 × 12 / 2 = 1 936 800 Ft
EXEMPT_CAP_2026 = Decimal("1936800")


def test_under_cap_no_tax_general_40():
    """Általános 40 % költséghányad, 3 M Ft bevétel → 1.8 M adóalap, cap alatt → 0 SZJA."""
    inp = FlatTaxInput(
        period_year=2026,
        annual_gross_revenue=Decimal("3000000"),
        cost_share=FlatTaxCostShare.GENERAL_40,
        annual_tax_exempt_cap=EXEMPT_CAP_2026,
    )
    result = calculate_flat_tax_annual(inp)
    # 3 000 000 × 0.4 = 1 200 000 költség, 1 800 000 adóalap (< 1 936 800 cap)
    assert result.deductible_cost_amount == Decimal("1200000")
    assert result.annual_tax_base == Decimal("1800000")
    assert result.annual_szja == Decimal("0")


def test_over_cap_pays_15_pct_general_40():
    """5 M Ft bevétel × (1-0.4) = 3 M Ft adóalap. Felül cap: 3 M - 1.9368 M = 1.0632 M
    × 15 % = 159 480 Ft SZJA."""
    inp = FlatTaxInput(
        period_year=2026,
        annual_gross_revenue=Decimal("5000000"),
        cost_share=FlatTaxCostShare.GENERAL_40,
        annual_tax_exempt_cap=EXEMPT_CAP_2026,
    )
    result = calculate_flat_tax_annual(inp)
    assert result.annual_tax_base == Decimal("3000000")
    assert result.annual_taxable_amount == Decimal("1063200")
    assert result.annual_szja == Decimal("159480")


def test_specified_activities_80_pct():
    """80 % költséghányad: 10 M Ft × (1-0.8) = 2 M Ft adóalap. Cap-pal 63 200 Ft SZJA-köteles."""
    inp = FlatTaxInput(
        period_year=2026,
        annual_gross_revenue=Decimal("10000000"),
        cost_share=FlatTaxCostShare.SPECIFIED_ACTIVITIES_80,
        annual_tax_exempt_cap=EXEMPT_CAP_2026,
    )
    result = calculate_flat_tax_annual(inp)
    assert result.annual_tax_base == Decimal("2000000")
    assert result.annual_taxable_amount == Decimal("63200")
    assert result.annual_szja == Decimal("9480")


def test_retail_90_pct():
    """Kiskereskedelmi 90 % költséghányad: 20 M Ft × 0.1 = 2 M Ft adóalap."""
    inp = FlatTaxInput(
        period_year=2026,
        annual_gross_revenue=Decimal("20000000"),
        cost_share=FlatTaxCostShare.RETAIL_90,
        annual_tax_exempt_cap=EXEMPT_CAP_2026,
    )
    result = calculate_flat_tax_annual(inp)
    assert result.deductible_cost_amount == Decimal("18000000")
    assert result.annual_tax_base == Decimal("2000000")
    # 2 000 000 - 1 936 800 = 63 200 → SZJA 9 480
    assert result.annual_szja == Decimal("9480")


def test_zero_revenue_returns_zero_with_warning():
    inp = FlatTaxInput(
        period_year=2026,
        annual_gross_revenue=Decimal("0"),
        annual_tax_exempt_cap=EXEMPT_CAP_2026,
    )
    result = calculate_flat_tax_annual(inp)
    assert result.annual_szja == Decimal("0")
    assert any("nincs éves bevétel" in w.lower() for w in result.warnings)


def test_missing_cap_raises():
    inp = FlatTaxInput(
        period_year=2026,
        annual_gross_revenue=Decimal("1000000"),
        # cap default = 0
    )
    with pytest.raises(ValueError, match="annual_tax_exempt_cap"):
        calculate_flat_tax_annual(inp)

"""Munkába járás + mobilitási lakhatási támogatás kalkulátor tesztek."""
from datetime import date
from decimal import Decimal

import pytest

from payroll_api.services.commute_housing_service import (
    calculate_commute_car_reimbursement,
    calculate_commute_pass_reimbursement,
    calculate_mobility_housing_support,
)
from payroll_api.services.payroll_engine import TaxConstantKind, TaxConstants


@pytest.fixture
def tc_2026() -> TaxConstants:
    return TaxConstants(
        valid_for=date(2026, 1, 1),
        values={
            TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("322800"),
            TaxConstantKind.COMMUTE_KM_MIN_MANDATORY_HUF: Decimal("18"),
            TaxConstantKind.COMMUTE_KM_MAX_EXEMPT_HUF: Decimal("30"),
            TaxConstantKind.MOBILITY_HOUSING_FIRST_24MO_PCT: Decimal("0.40"),
            TaxConstantKind.MOBILITY_HOUSING_SECOND_24MO_PCT: Decimal("0.25"),
            TaxConstantKind.MOBILITY_HOUSING_FOLLOWUP_12MO_PCT: Decimal("0.15"),
        },
    )


# ─── Saját autó térítés ─────────────────────────────────────────


def test_car_reimbursement_25_huf_below_max_full_exempt(tc_2026):
    """25 Ft/km × (10 km oda + 10 km vissza) × 20 nap = 10 000 Ft, mind adómentes."""
    r = calculate_commute_car_reimbursement(
        daily_km=Decimal("10"),
        days_worked=20,
        rate_per_km=Decimal("25"),
        tc=tc_2026,
    )
    # total_km = 10 × 2 × 20 = 400 km; 400 × 25 = 10 000 Ft
    assert r.actual_amount == Decimal("10000")
    assert r.exempt_portion == Decimal("10000")
    assert r.taxable_overflow == Decimal("0")


def test_car_reimbursement_above_30_huf_excess_taxable(tc_2026):
    """50 Ft/km — efölött a max 30 Ft/km adómentes. A különbség adóköteles."""
    r = calculate_commute_car_reimbursement(
        daily_km=Decimal("10"),
        days_worked=20,
        rate_per_km=Decimal("50"),
        tc=tc_2026,
    )
    # actual = 400 × 50 = 20 000; max_exempt = 400 × 30 = 12 000; over = 8 000
    assert r.actual_amount == Decimal("20000")
    assert r.exempt_portion == Decimal("12000")
    assert r.taxable_overflow == Decimal("8000")
    assert any("meghaladja" in w for w in r.warnings)


def test_car_reimbursement_below_18_warns_mandatory_min(tc_2026):
    """15 Ft/km < 18 Ft/km kötelező-min. → warning."""
    r = calculate_commute_car_reimbursement(
        daily_km=Decimal("10"),
        days_worked=20,
        rate_per_km=Decimal("15"),
        tc=tc_2026,
    )
    assert any("minimumnál" in w for w in r.warnings)


# ─── Bérlet/jegy térítés ──────────────────────────────────────


def test_pass_reimbursement_100pct_fully_exempt():
    """100% bérlet-térítés a teljes ár adómentes."""
    r = calculate_commute_pass_reimbursement(
        monthly_pass_price=Decimal("12000"),
        reimbursement_pct=Decimal("1.00"),
    )
    assert r.exempt_portion == Decimal("12000")
    assert r.taxable_overflow == Decimal("0")


def test_pass_reimbursement_86pct_minimum_no_warning():
    """86% pontosan a kötelező-minimum — nincs warning."""
    r = calculate_commute_pass_reimbursement(
        monthly_pass_price=Decimal("10000"),
        reimbursement_pct=Decimal("0.86"),
    )
    assert r.actual_amount == Decimal("8600")
    assert r.exempt_portion == Decimal("8600")
    assert len([w for w in r.warnings if "86%" in w]) == 0


def test_pass_reimbursement_below_86pct_warns():
    """50% térítés < 86% kötelező → warning."""
    r = calculate_commute_pass_reimbursement(
        monthly_pass_price=Decimal("10000"),
        reimbursement_pct=Decimal("0.50"),
    )
    assert any("86%" in w for w in r.warnings)


# ─── Mobilitási lakhatási támogatás ──────────────────────────


def test_mobility_first_24mo_40pct(tc_2026):
    """1-24. hó: min.bér 40% = 129 120 Ft adómentes cap."""
    r = calculate_mobility_housing_support(
        months_in_employment=10,
        monthly_support_amount=Decimal("100000"),
        tc=tc_2026,
    )
    assert r.applicable_pct == Decimal("0.40")
    assert r.monthly_exempt_cap == Decimal("129120")
    assert r.exempt_portion == Decimal("100000")
    assert r.taxable_overflow == Decimal("0")


def test_mobility_first_24mo_above_cap(tc_2026):
    """A 200 000 Ft havi támogatás > 129 120 Ft cap. A többlet adóköteles."""
    r = calculate_mobility_housing_support(
        months_in_employment=12,
        monthly_support_amount=Decimal("200000"),
        tc=tc_2026,
    )
    assert r.exempt_portion == Decimal("129120")
    assert r.taxable_overflow == Decimal("70880")


def test_mobility_second_24mo_25pct(tc_2026):
    """25-48. hó: 25% × 322 800 = 80 700 Ft cap."""
    r = calculate_mobility_housing_support(
        months_in_employment=30,
        monthly_support_amount=Decimal("100000"),
        tc=tc_2026,
    )
    assert r.applicable_pct == Decimal("0.25")
    assert r.monthly_exempt_cap == Decimal("80700")
    assert r.exempt_portion == Decimal("80700")
    assert r.taxable_overflow == Decimal("19300")


def test_mobility_followup_12mo_15pct(tc_2026):
    """49-60. hó: 15% × 322 800 = 48 420 Ft cap."""
    r = calculate_mobility_housing_support(
        months_in_employment=50,
        monthly_support_amount=Decimal("60000"),
        tc=tc_2026,
    )
    assert r.applicable_pct == Decimal("0.15")
    assert r.monthly_exempt_cap == Decimal("48420")
    assert r.taxable_overflow == Decimal("11580")


def test_mobility_after_60mo_no_exemption(tc_2026):
    """61+ hó: már nem jár adómentes — teljes összeg adóköteles."""
    r = calculate_mobility_housing_support(
        months_in_employment=72,
        monthly_support_amount=Decimal("50000"),
        tc=tc_2026,
    )
    assert r.applicable_pct == Decimal("0")
    assert r.monthly_exempt_cap == Decimal("0")
    assert r.exempt_portion == Decimal("0")
    assert r.taxable_overflow == Decimal("50000")
    assert any("nem jár" in w for w in r.warnings)

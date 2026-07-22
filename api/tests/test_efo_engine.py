"""EFO (egyszerűsített foglalkoztatás) engine egységtesztek — pure-function, DB nélkül."""
from datetime import date
from decimal import Decimal

import pytest

from payroll_api.services.efo_engine import (
    EfoInput,
    EfoKind,
    EfoSkillLevel,
    calculate_efo_pay_run,
)
from payroll_api.services.payroll_engine import (
    TaxConstantKind,
    TaxConstants,
)


@pytest.fixture
def tc_2026_efo() -> TaxConstants:
    """2026-os tax constants az EFO-számfejtéshez. A min.bér 322 800 Ft."""
    return TaxConstants(
        valid_for=date(2026, 6, 15),
        values={
            TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("322800"),
            # 5 közteher-arány (decimális, min.bér százaléka)
            TaxConstantKind.EFO_KOZTEHER_MEZOGAZD_1_120_PCT: Decimal("0.0075"),
            TaxConstantKind.EFO_KOZTEHER_MEZOGAZD_121_210_PCT: Decimal("0.01125"),
            TaxConstantKind.EFO_KOZTEHER_TURISZTIKAI_PCT: Decimal("0.0075"),
            TaxConstantKind.EFO_KOZTEHER_ALKALMI_PCT: Decimal("0.015"),
            TaxConstantKind.EFO_KOZTEHER_FILMIPARI_PCT: Decimal("0.03"),
            # Mentesített keretösszeg (napi)
            TaxConstantKind.EFO_DAILY_EXEMPT_CAP_UNSKILLED: Decimal("19305"),
            TaxConstantKind.EFO_DAILY_EXEMPT_CAP_SKILLED: Decimal("22308"),
            # Éves napkorlátok
            TaxConstantKind.EFO_YEARLY_MAX_DAYS_MEZOGAZD: Decimal("210"),
            TaxConstantKind.EFO_YEARLY_MAX_DAYS_TURISZTIKAI: Decimal("120"),
            TaxConstantKind.EFO_YEARLY_MAX_DAYS_ALKALMI: Decimal("120"),
        },
    )


# ============================================================================
# Közteher számolás — 5 munka-típus
# ============================================================================

def test_kozteher_mezogazd_1_120(tc_2026_efo):
    """Mezőgazdasági idénymunka 1-120. nap: 0.75% × 322 800 = 2 421 → kerekítve 2 400 Ft/nap."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.MEZOGAZD_IDENYMUNKA_1_120,
        days_worked=10,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert result.daily_kozteher == Decimal("2400")
    assert result.total_kozteher == Decimal("24000")


def test_kozteher_mezogazd_121_210(tc_2026_efo):
    """Mezőgazdasági idénymunka 121-210. nap: 1.125% × 322 800 = 3 631.5 → 3 600 Ft/nap."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.MEZOGAZD_IDENYMUNKA_121_210,
        days_worked=5,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)
    assert result.daily_kozteher == Decimal("3600")


def test_kozteher_alkalmi(tc_2026_efo):
    """Alkalmi munka: 1.5% × 322 800 = 4 842 → 4 800 Ft/nap."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        days_worked=3,
        daily_gross_wage=Decimal("18000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)
    assert result.daily_kozteher == Decimal("4800")
    assert result.total_kozteher == Decimal("14400")


def test_kozteher_filmipari(tc_2026_efo):
    """Filmipari statiszta: 3% × 322 800 = 9 684 → 9 700 Ft/nap."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.FILMIPARI_STATISZTA,
        days_worked=1,
        daily_gross_wage=Decimal("25000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)
    assert result.daily_kozteher == Decimal("9700")


def test_kozteher_turisztikai(tc_2026_efo):
    """Turisztikai idénymunka: 0.75% × 322 800 = 2 421 → 2 400 Ft/nap."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.TURISZTIKAI_IDENYMUNKA,
        days_worked=20,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)
    assert result.daily_kozteher == Decimal("2400")


# ============================================================================
# Mentesített keretösszeg
# ============================================================================

def test_under_exempt_cap_unskilled_no_tax(tc_2026_efo):
    """Szakképzettséget nem igénylő, napi 15 000 Ft bér < 19 305 Ft cap → SZJA 0."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        skill_level=EfoSkillLevel.UNSKILLED,
        days_worked=10,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert result.total_gross_wage == Decimal("150000")
    assert result.daily_exempt_cap == Decimal("19305")
    assert result.total_exempt_cap == Decimal("193050")
    # Bér < keret → 0 over-cap
    assert result.over_cap_taxable_amount == Decimal("0")
    # Net payable = bruttó (semmi levonás EFO-ban)
    assert result.net_payable == Decimal("150000")


def test_over_exempt_cap_emits_warning(tc_2026_efo):
    """Napi 25 000 Ft bér × 10 nap = 250 000 Ft. Cap (unskilled) = 19 305 × 10 = 193 050.
    Túllépés: 56 950 Ft — warning, de a munkáltató NEM von SZJA-t."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        skill_level=EfoSkillLevel.UNSKILLED,
        days_worked=10,
        daily_gross_wage=Decimal("25000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert result.over_cap_taxable_amount == Decimal("56950")
    assert any("meghaladja" in w for w in result.warnings)
    # Net payable még mindig bruttó — a munkáltató nem von, a dolgozónak kell utólag bevallani
    assert result.net_payable == Decimal("250000")


def test_skilled_uses_higher_exempt_cap(tc_2026_efo):
    """Szakképzettséget igénylő → 22 308 Ft napi cap (nem 19 305)."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        skill_level=EfoSkillLevel.SKILLED,
        days_worked=5,
        daily_gross_wage=Decimal("21000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert result.daily_exempt_cap == Decimal("22308")
    # 21 000 < 22 308 → no over-cap
    assert result.over_cap_taxable_amount == Decimal("0")


# ============================================================================
# Éves napkorlát
# ============================================================================

def test_yearly_limit_warning_when_exceeded(tc_2026_efo):
    """Alkalmi munka: 120 nap éves limit. 100 nap volt eddig + 25 most → 125 > 120 → warning."""
    inp = EfoInput(
        period_year=2026, period_month=11,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        days_worked=25,
        days_used_ytd_before=100,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert any("napkorlát" in w and "túllépve" in w for w in result.warnings)


def test_yearly_limit_warning_when_close(tc_2026_efo):
    """Mezőgazd. 210 nap limit. 195 volt + 5 most = 200 > 90% → warning, de még nem túllépés."""
    inp = EfoInput(
        period_year=2026, period_month=10,
        efo_kind=EfoKind.MEZOGAZD_IDENYMUNKA_121_210,
        days_worked=5,
        days_used_ytd_before=195,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert any("napkorlát közelít" in w for w in result.warnings)
    # NEM túllépés-warning
    assert not any("túllépve" in w for w in result.warnings)


def test_yearly_limit_ok_under_threshold(tc_2026_efo):
    """Bőven a limit alatt → nincs warning."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        days_worked=10,
        days_used_ytd_before=20,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    # 30 nap a 120-ból (25 %) → nincs warning
    napkorlat_warnings = [w for w in result.warnings if "napkorlát" in w]
    assert len(napkorlat_warnings) == 0


# ============================================================================
# Nyugellátás-alap (becslés)
# ============================================================================

def test_pension_base_estimation_filmipari(tc_2026_efo):
    """Filmipari (3% közteher): becsült nyugellátás-alap ~ 8.4% min.bér × napok.
    322 800 × 0.084 = 27 115 / nap, kerekítve 27 115 × 5 = 135 576 Ft."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.FILMIPARI_STATISZTA,
        days_worked=5,
        daily_gross_wage=Decimal("25000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    # Heurisztika: pension_pct = 3% × 2.8 = 8.4%
    # daily pension base = 322 800 × 0.084 = 27 115.2 → 27 115 Ft (Q0 kerekít)
    # total = 27 115 × 5 = 135 575 Ft
    assert result.pension_accrual_base_estimated == Decimal("135575")


# ============================================================================
# Edge cases
# ============================================================================

def test_zero_days_returns_zero_with_warning(tc_2026_efo):
    """0 nap → 0 közteher, 0 bér, warning."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        days_worked=0,
        daily_gross_wage=Decimal("15000"),
        minimum_wage_monthly=Decimal("322800"),
    )
    result = calculate_efo_pay_run(inp, tc_2026_efo)

    assert result.total_kozteher == Decimal("0")
    assert result.total_gross_wage == Decimal("0")
    assert any("nap" in w.lower() for w in result.warnings)


def test_missing_min_wage_raises(tc_2026_efo):
    """Ha minimum_wage_monthly hiányzik → ValueError (sanity check)."""
    inp = EfoInput(
        period_year=2026, period_month=6,
        efo_kind=EfoKind.ALKALMI_MUNKA,
        days_worked=5,
        daily_gross_wage=Decimal("15000"),
        # minimum_wage_monthly default = 0
    )
    with pytest.raises(ValueError, match="minimum_wage_monthly"):
        calculate_efo_pay_run(inp, tc_2026_efo)

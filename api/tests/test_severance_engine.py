"""Végkielégítés-számítás (Mt. 77 §) tesztek."""
from decimal import Decimal

from payroll_api.services.severance_engine import (
    SeveranceInput,
    calculate_severance_pay,
)


# ============================================================================
# Mt. 77 § (3) alap-mértékek
# ============================================================================

def test_under_3_years_no_severance():
    """2 év munkaviszony — nincs végkielégítés."""
    inp = SeveranceInput(
        years_of_service=2,
        monthly_average_wage=Decimal("400000"),
    )
    result = calculate_severance_pay(inp)
    assert result.total_months == 0
    assert result.total_amount == Decimal("0")
    assert "< 3 év" in result.explanation[0]


def test_3_years_one_month():
    """3 év pontosan → 1 havi."""
    inp = SeveranceInput(
        years_of_service=3,
        monthly_average_wage=Decimal("400000"),
    )
    result = calculate_severance_pay(inp)
    assert result.base_months == 1
    assert result.total_amount == Decimal("400000")


def test_5_years_two_months():
    """5 év → 2 havi."""
    inp = SeveranceInput(years_of_service=5, monthly_average_wage=Decimal("500000"))
    result = calculate_severance_pay(inp)
    assert result.base_months == 2
    assert result.total_amount == Decimal("1000000")


def test_10_years_three_months():
    """10 év → 3 havi."""
    inp = SeveranceInput(years_of_service=10, monthly_average_wage=Decimal("500000"))
    result = calculate_severance_pay(inp)
    assert result.base_months == 3


def test_15_years_four_months():
    inp = SeveranceInput(years_of_service=15, monthly_average_wage=Decimal("500000"))
    result = calculate_severance_pay(inp)
    assert result.base_months == 4


def test_20_years_five_months():
    inp = SeveranceInput(years_of_service=20, monthly_average_wage=Decimal("500000"))
    result = calculate_severance_pay(inp)
    assert result.base_months == 5


def test_25_plus_years_six_months():
    """25 év és afölött → 6 havi."""
    inp = SeveranceInput(years_of_service=30, monthly_average_wage=Decimal("500000"))
    result = calculate_severance_pay(inp)
    assert result.base_months == 6
    assert result.total_amount == Decimal("3000000")


# ============================================================================
# Mt. 77 § (4) — 55+ év bónusz
# ============================================================================

def test_bonus_3_5_years_pre_retirement():
    """4 év munkaviszony + 3 év hátra nyugdíjig → 1 alap + 1 bónusz = 2 havi."""
    inp = SeveranceInput(
        years_of_service=4,
        monthly_average_wage=Decimal("500000"),
        years_until_retirement=3,
    )
    result = calculate_severance_pay(inp)
    assert result.base_months == 1
    assert result.bonus_months == 1
    assert result.total_months == 2
    assert result.total_amount == Decimal("1000000")


def test_bonus_10_15_years_pre_retirement():
    """12 év munkaviszony + 5 év hátra nyugdíjig → 3 alap + 2 bónusz = 5 havi."""
    inp = SeveranceInput(
        years_of_service=12,
        monthly_average_wage=Decimal("600000"),
        years_until_retirement=5,
    )
    result = calculate_severance_pay(inp)
    assert result.base_months == 3
    assert result.bonus_months == 2
    assert result.total_months == 5


def test_bonus_20_plus_years_pre_retirement():
    """22 év munkaviszony + 4 év hátra nyugdíjig → 5 alap + 3 bónusz = 8 havi."""
    inp = SeveranceInput(
        years_of_service=22,
        monthly_average_wage=Decimal("700000"),
        years_until_retirement=4,
    )
    result = calculate_severance_pay(inp)
    assert result.base_months == 5
    assert result.bonus_months == 3
    assert result.total_months == 8
    assert result.total_amount == Decimal("5600000")


def test_no_bonus_outside_5_year_window():
    """8 év munkaviszony + 10 év hátra nyugdíjig (nem védett kor) → csak alap, nincs bónusz."""
    inp = SeveranceInput(
        years_of_service=8,
        monthly_average_wage=Decimal("500000"),
        years_until_retirement=10,
    )
    result = calculate_severance_pay(inp)
    assert result.base_months == 2
    assert result.bonus_months == 0


# ============================================================================
# Mt. 77 § (5) — kizáró okok
# ============================================================================

def test_excluded_by_77_5():
    """Felmondás a munkavállaló viselkedése miatt — nem jár, függetlenül a munkaviszonytól."""
    inp = SeveranceInput(
        years_of_service=20,
        monthly_average_wage=Decimal("500000"),
        excluded_by_77_5=True,
    )
    result = calculate_severance_pay(inp)
    assert result.total_months == 0
    assert result.total_amount == Decimal("0")
    assert any("kizáró ok" in line for line in result.explanation)


# ============================================================================
# Explanation szöveg formátuma
# ============================================================================

def test_explanation_contains_law_section():
    """Az indoklás explicit hivatkozzon az Mt. 77 §-ra."""
    inp = SeveranceInput(years_of_service=10, monthly_average_wage=Decimal("400000"))
    result = calculate_severance_pay(inp)
    explanation_text = " ".join(result.explanation)
    assert "Mt. 77 §" in explanation_text

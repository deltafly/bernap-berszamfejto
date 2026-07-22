"""Payroll engine egységtesztek — pure-function logic, DB nélkül."""
from datetime import date
from decimal import Decimal

import pytest

from payroll_api.services.payroll_engine import (
    FamilyAllowance,
    IncomeItem,
    PayRunInput,
    PersonalCredits,
    TaxConstantKind,
    TaxConstants,
    WageCode,
    WageCodeGroup,
    calculate_pay_run,
)


@pytest.fixture
def tc_2025() -> TaxConstants:
    return TaxConstants(
        valid_for=date(2025, 6, 15),
        values={
            TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("290800"),
            TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS: Decimal("348800"),
            TaxConstantKind.TAX_ADVANCE_RATE_PERCENT: Decimal("15"),
            TaxConstantKind.PENSION_CONTRIBUTION_RATE_PERCENT: Decimal("10"),
            TaxConstantKind.HEALTH_INSURANCE_IN_KIND_RATE_PERCENT: Decimal("4"),
            TaxConstantKind.HEALTH_INSURANCE_CASH_RATE_PERCENT: Decimal("3"),
            TaxConstantKind.LABOR_MARKET_CONTRIBUTION_RATE_PERCENT: Decimal("1.5"),
            TaxConstantKind.SZOCHO_RATE_PERCENT: Decimal("13"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_1: Decimal("66670"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_2: Decimal("133330"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_3PLUS: Decimal("220000"),
            TaxConstantKind.NEWLYWED_TAX_CREDIT_MONTHLY: Decimal("33335"),
            # Személyi kedvezmény (súlyos fogyatékos) — Szja 29/E §.
            # A 2025-ös hatályos érték: min.bér (290 800 Ft) 1/3-a, ~96 900 Ft.
            # A v1.0 fixture-ben 13 520 volt, ami HIBÁS — az az SZJA-megtakarítás
            # érték (13 520 ≈ 89 000 × 15%), nem az adóalap-csökkentés. Most
            # a hatályos adóalap-csökkentés-érték kerül ide.
            TaxConstantKind.SEVERELY_DISABLED_TAX_CREDIT_MONTHLY: Decimal("96900"),
            # 2025-ös cap-ek (sql/002_seed_tax_constants.sql szerint)
            TaxConstantKind.YOUNG_UNDER_25_TAX_EXEMPT_CAP_MONTHLY: Decimal("656785"),
            TaxConstantKind.YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY: Decimal("656785"),
            # cap == 0 sentinel = NÉTAK teljes mentesség
            TaxConstantKind.MOTHER_OF_FOUR_TAX_CREDIT_CAP_MONTHLY: Decimal("0"),
            # 2 + 3 gyermekes anyák kedv. (2025. évi XIV-XV. tv.). 2026 SQL-ben
            # 715 765 Ft cap szerepel; a 2025-ös fixture-ben placeholderként
            # ugyanezt használjuk (a 2 gyerm. kedvezmény ténylegesen csak
            # 2026-tól kezdődik).
            TaxConstantKind.MOTHER_OF_TWO_TAX_CREDIT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.MOTHER_OF_THREE_TAX_CREDIT_CAP_MONTHLY: Decimal("715765"),
            # 2026: éves szocho-cap = 24 × havi min.bér = 34 356 720 Ft
            # (a 2025-ös fixture-be is beemelve, mert a teszt 2026-ra is alkalmazható)
            TaxConstantKind.MOTHERLY_YEARLY_SZOCHO_CAP: Decimal("34356720"),
            TaxConstantKind.ROUNDING_UNIT: Decimal("5"),
            TaxConstantKind.STANDARD_MONTHLY_WORKHOURS: Decimal("174"),
        },
    )


@pytest.fixture
def monthly_salary_code() -> WageCode:
    return WageCode(
        code="0100",
        name="Havi bér",
        group=WageCodeGroup.REGULAR_INCOME,
        applies_szocho=True,
        applies_pension_contribution=True,
        applies_health_insurance_in_kind=True,
        applies_health_insurance_cash=True,
        applies_labor_market_contribution=True,
    )


def test_simple_monthly_salary_no_dependents(tc_2025, monthly_salary_code):
    """450 000 Ft havi bér, nincs kedvezmény → standard 18.5% TBJ + 15% SZJA."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("450000"))],
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.wage_income == Decimal("450000.00")
    assert result.consolidated_tax_base == Decimal("450000.00")
    # SZJA 15% × 450 000 = 67 500
    assert result.withheld_tax_advance == Decimal("67500.00")
    # Egyéni járulékok: 10% + 4% + 3% + 1.5% = 18.5% × 450 000 = 83 250
    total_personal_contrib = (
        result.pension_contribution
        + result.health_insurance_in_kind
        + result.health_insurance_cash
        + result.labor_market_contribution
    )
    assert total_personal_contrib == Decimal("83250.00")
    # Cég: 13% szocho
    assert result.szocho == Decimal("58500.00")


def test_family_allowance_two_children(tc_2025, monthly_salary_code):
    """450 000 Ft + 2 gyermek családi kedvezmény (133 330 × 2 = 266 660 Ft adóalap-csökkentés)."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("450000"))],
        family_allowance=FamilyAllowance(eligible_count=2),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.family_allowance_used == Decimal("266660.00")
    # SZJA-alap 450 000 - 266 660 = 183 340. SZJA = 183 340 × 15% = 27 501
    assert result.withheld_tax_advance == Decimal("27501.00")


def test_family_contribution_credit_when_tax_base_insufficient(tc_2025, monthly_salary_code):
    """200 000 Ft + 3 gyermek (3 × 220 000 = 660 000 Ft kedv.) → SZJA-ból semmi nem fér be,
    a maradék családi járulékkedvezményként a járulékokból visszanyerhető.
    """
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("200000"))],
        family_allowance=FamilyAllowance(eligible_count=3),
    )
    result = calculate_pay_run(inp, tc_2025)

    # Adóalap (200 000) < családi kedvezmény (660 000) → SZJA 0
    assert result.withheld_tax_advance == Decimal("0.00")
    # A különbözet járulékkedvezményként érvényesíthető (a használt családi kedv. erejéig)
    assert result.family_contribution_credit_used > 0


def test_family_contribution_credit_covers_full_185_including_labor_market(
    tc_2025, monthly_salary_code
):
    """A családi járulékkedvezmény a TELJES 18,5% TB-járulékra jár (2020.07.01 óta),
    a munkaerőpiaci 1,5%-ot is beleértve.

    200 000 Ft bér + 3 gyermek: a járulékkedvezmény (460 000 × 15% = 69 000 Ft)
    bőven meghaladja a teljes egyéni járulékot (18,5% × 200 000 = 37 000 Ft), így
    MIND a négy részösszetevő (a munkaerőpiaci is) 0-ra csökken. Korábban a
    munkaerőpiaci 1,5% (3 000 Ft) kimaradt a vízesésből → a nettó 3 000 Ft-tal
    kevesebb volt.
    """
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("200000"))],
        family_allowance=FamilyAllowance(eligible_count=3),
    )
    result = calculate_pay_run(inp, tc_2025)

    # A munkaerőpiaci járulék is teljesen lekreditálódik (NEM marad 3 000 Ft)
    assert result.labor_market_contribution == Decimal("0.00")
    assert result.pension_contribution == Decimal("0.00")
    assert result.health_insurance_in_kind == Decimal("0.00")
    assert result.health_insurance_cash == Decimal("0.00")
    # Egységes TB-járulék = 0, és a teljes bruttó kifizetendő (nincs SZJA sem)
    assert result.social_security_contribution == Decimal("0.00")
    assert result.net_payable == Decimal("200000")


def test_pro_rating_partial_month(tc_2025, monthly_salary_code):
    """Csonka hónap: 21 munkanapból 10-et dolgozott → bruttó arányosítva."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("450000"))],
        workdays_in_month=21,
        worked_days=10,
    )
    result = calculate_pay_run(inp, tc_2025)

    expected_pro_rated = Decimal("450000") * Decimal("10") / Decimal("21")
    # 2 tizedesre kerekítve: 214 285.71
    assert abs(result.wage_income - expected_pro_rated) < Decimal("0.01")
    assert any("Részmunkaidős" in w for w in result.warnings)


def test_rounding_to_5_huf(tc_2025, monthly_salary_code):
    """A nettó kifizetendő 5 Ft-ra kerekítve, a kerekítési különbség külön mező."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("450000"))],
    )
    result = calculate_pay_run(inp, tc_2025)

    # net_payable osztható 5-tel
    assert result.net_payable % Decimal("5") == 0
    # rounding különbsége |x| < 5
    assert abs(result.rounding_5_10) < Decimal("5")


def test_severely_disabled_credit_applied_first(tc_2025, monthly_salary_code):
    """Személyi kedvezmény (súlyos fogyatékos, Szja 29/E §) — adóalap-csökkentő.

    2025-ben min.bér 1/3-a = ~96 900 Ft. A bér (200 000 Ft) > kedvezmény,
    így az egész 96 900 Ft levonódik az adóalapból.
    """
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("200000"))],
        personal_credits=PersonalCredits(severely_disabled=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.severely_disabled_credit == Decimal("96900")
    # SZJA-alap 200 000 - 96 900 = 103 100, SZJA = 15 465
    assert result.withheld_tax_advance == Decimal("15465.00")


# ============================================================================
# Block A — Engine-szintű kedvezmény-feldolgozás (v1.0.1 Phase 13.1-bővítés)
# ============================================================================

def test_young_under_25_credit_full_exemption_under_cap(tc_2025, monthly_salary_code):
    """25 év alatti fiatal, 300 000 Ft bér (< 656 785 Ft cap) → teljes SZJA-mentesség."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("300000"))],
        personal_credits=PersonalCredits(young_under_25=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.young_under_25_credit == Decimal("300000.00")
    # Az egész adóalap kedvezményezett → SZJA = 0
    assert result.withheld_tax_advance == Decimal("0.00")
    # Járulékok normálisan fizetendők (azokat a kedvezmény nem érinti)
    assert result.pension_contribution == Decimal("30000.00")


def test_young_under_25_credit_capped_above_threshold(tc_2025, monthly_salary_code):
    """25 év alatti fiatal, 800 000 Ft bér → a cap-ig (656 785) mentes, a többire SZJA."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("800000"))],
        personal_credits=PersonalCredits(young_under_25=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.young_under_25_credit == Decimal("656785.00")
    # Maradék adóalap: 800 000 - 656 785 = 143 215, SZJA = 21 482.25
    assert result.withheld_tax_advance == Decimal("21482.25")


def test_young_mother_under_30_credit_capped(tc_2025, monthly_salary_code):
    """30 év alatti anya, 500 000 Ft bér (< cap) → teljes SZJA-mentesség."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("500000"))],
        personal_credits=PersonalCredits(young_mother_under_30=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.young_mother_under_30_credit == Decimal("500000.00")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_mother_of_four_netak_full_exemption(tc_2025, monthly_salary_code):
    """NÉTAK (4+ gyermekes anya): cap=0 sentinel → teljes adóalap-mentesség akármilyen bérre."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("2000000"))],
        personal_credits=PersonalCredits(mother_of_four=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.mother_of_four_credit == Decimal("2000000.00")
    # Az NÉTAK NEM cap-os → még 2 millió Ft-ra sem fizet SZJA-t
    assert result.withheld_tax_advance == Decimal("0.00")


def test_young_mother_under_30_with_zero_cap_means_full_exemption(tc_2025, monthly_salary_code):
    """A `cap == 0` sentinel a 30 év alatti anyák kedvezményénél is teljes mentességet
    jelent (nem 0 forint mentességet). Ez fontos a 2026-os jogszabály-értelmezés
    miatt: ha a bérszakértő igazolja, hogy 2026-tól nincs cap, egy SQL UPDATE-tel
    aktiválható kód-változás nélkül."""
    # Felülírjuk a tax constants-ot: cap=0 a 30-alatti-anyákra
    tc_no_cap = TaxConstants(
        valid_for=tc_2025.valid_for,
        values={**tc_2025.values, TaxConstantKind.YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY: Decimal("0")},
    )
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("1500000"))],
        personal_credits=PersonalCredits(young_mother_under_30=True),
    )
    result = calculate_pay_run(inp, tc_no_cap)

    # Cap=0 esetén a teljes 1.5 M Ft adóalap mentes
    assert result.young_mother_under_30_credit == Decimal("1500000.00")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_young_under_25_with_zero_cap_means_full_exemption(tc_2025, monthly_salary_code):
    """Ugyanaz a sentinel a 25 év alatti fiatalokra is — defenzív rugalmasság."""
    tc_no_cap = TaxConstants(
        valid_for=tc_2025.valid_for,
        values={**tc_2025.values, TaxConstantKind.YOUNG_UNDER_25_TAX_EXEMPT_CAP_MONTHLY: Decimal("0")},
    )
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("1200000"))],
        personal_credits=PersonalCredits(young_under_25=True),
    )
    result = calculate_pay_run(inp, tc_no_cap)

    assert result.young_under_25_credit == Decimal("1200000.00")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_mother_of_two_credit_applied(tc_2025, monthly_salary_code):
    """2 gyermekes anya, 2026 — 40 év alatt jogosult (a hívó ellenőrzi az
    életkor-feltételt). 500 000 Ft bér < 715 765 Ft cap → SZJA 0."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("500000"))],
        personal_credits=PersonalCredits(mother_of_two=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.mother_of_two_credit == Decimal("500000.00")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_mother_of_three_credit_applied(tc_2025, monthly_salary_code):
    """3 gyermekes anya. 600 000 Ft bér < 715 765 Ft cap → SZJA 0."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("600000"))],
        personal_credits=PersonalCredits(mother_of_three=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.mother_of_three_credit == Decimal("600000.00")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_mother_of_three_takes_precedence_over_mother_of_two(tc_2025, monthly_salary_code):
    """3 gyermekes anya kedvezménye a 2 gyermekes előtt — a NAV-sorrend szerint
    a több gyermekes anyák kedvezménye prioritást élvez."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("400000"))],
        # Ha valaki egyszerre lenne 2 ÉS 3 gyermekes (elvileg lehetetlen, de
        # védő-háló): a 3 gyerm. veszi fel először.
        personal_credits=PersonalCredits(mother_of_three=True, mother_of_two=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.mother_of_three_credit == Decimal("400000.00")
    assert result.mother_of_two_credit == Decimal("0")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_young_mother_under_30_takes_precedence_over_netak(tc_2025, monthly_salary_code):
    """Egy 28 éves 4 gyermekes anya esetén a 30-alatti-anyák kedvezménye veszi fel
    először az adóalapot (NAV 2026-os sorrendje szerint az első), a NÉTAK utána
    a maradékot kapja meg (ha van).

    2025-ös cap-pel (656 785 Ft) a 30-alatti felemészti a 400 000 Ft-os adóalapot,
    a NÉTAK 0 Ft-ot kap. Mindkét módon 0 SZJA — de a kedvezmény-attribúció
    a 30-alatti-anyák címke alá kerül, ami a 2608M-en pontos."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("400000"))],
        personal_credits=PersonalCredits(
            mother_of_four=True,
            young_mother_under_30=True,
        ),
    )
    result = calculate_pay_run(inp, tc_2025)

    # 30-alatti-anyák veszi fel a teljes 400 000 Ft adóalapot
    assert result.young_mother_under_30_credit == Decimal("400000.00")
    # NÉTAK már semmit nem tud felvenni (remaining_tax_base = 0)
    assert result.mother_of_four_credit == Decimal("0")
    # SZJA = 0 mindenképp (mindkét kedvezmény full exemption)
    assert result.withheld_tax_advance == Decimal("0.00")


# ============================================================================
# Block B — Nyugdíjas járulék-mentesítés
# ============================================================================

def test_pensioner_pays_only_szja(tc_2025, monthly_salary_code):
    """Saját jogú nyugdíjas (`nyugdijas_alkalmazott`): csak SZJA-t fizet, nincs
    egyéni járulék (10% nyugdíj + 4% + 3% + 1.5% labor market) és nincs szocho sem."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("300000"))],
        employment_kind="nyugdijas_alkalmazott",
    )
    result = calculate_pay_run(inp, tc_2025)

    # SZJA: normál 15% × 300 000 = 45 000
    assert result.withheld_tax_advance == Decimal("45000.00")

    # Minden járulék 0
    assert result.pension_contribution == Decimal("0")
    assert result.health_insurance_in_kind == Decimal("0")
    assert result.health_insurance_cash == Decimal("0")
    assert result.labor_market_contribution == Decimal("0")
    assert result.szocho == Decimal("0")


def test_non_pensioner_default_still_pays_full_contributions(tc_2025, monthly_salary_code):
    """Regresszió-védelem: alapértelmezett (foglalkozas_fo) dolgozó továbbra is fizet
    minden járulékot. Az `employment_kind` default-értéke nem boríthatja a meglévő
    számfejtést."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("300000"))],
        # nem adunk meg employment_kind-et → default "foglalkozas_fo"
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.pension_contribution == Decimal("30000.00")
    assert result.szocho == Decimal("39000.00")


def test_szja_credits_do_not_reduce_contribution_base(tc_2025, monthly_salary_code):
    """REGRESSZIÓ: a magyar adójog szerint a SZJA-mentesítő kedvezmények
    (NÉTAK, 30 év alatti anyák, 25 év alatti fiatalok) **kizárólag az SZJA-alapot**
    csökkentik. A nyugdíjjárulék (10%), egészségbiztosítási járulék (7%),
    munkaerő-piaci járulék (1.5%) és szocho (13%) **továbbra is a bruttó bérre**
    számítódik. Egyetlen kivétel: a családi kedvezmény "túlcsorgása", ami
    családi járulékkedvezményként vehető vissza (Tbj. 31/A §).

    Ez a teszt biztosítja, hogy egy 30 év alatti anya esetén — aki cap=0 sentinel
    mellett TELJES SZJA-mentességet kap — a járulékai továbbra is normálisan
    számolódnak."""
    # 30 év alatti anya, cap=0 (2026-os szabály), havi 800 000 Ft brutto
    tc_2026_uncapped = TaxConstants(
        valid_for=tc_2025.valid_for,
        values={**tc_2025.values, TaxConstantKind.YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY: Decimal("0")},
    )
    inp = PayRunInput(
        period_year=2026, period_month=3,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("800000"))],
        personal_credits=PersonalCredits(young_mother_under_30=True),
    )
    result = calculate_pay_run(inp, tc_2026_uncapped)

    # SZJA = 0 (a kedvezmény az egész adóalapot mentesíti)
    assert result.young_mother_under_30_credit == Decimal("800000.00")
    assert result.withheld_tax_advance == Decimal("0.00")

    # Járulékok ELLENBEN változatlanul a 800 000 Ft bruttóra számolódnak:
    # 10% nyugdíj = 80 000, 4% eb. termb. = 32 000, 3% eb. pénzb. = 24 000, 1.5% munkaerőp. = 12 000
    assert result.pension_contribution == Decimal("80000.00")
    assert result.health_insurance_in_kind == Decimal("32000.00")
    assert result.health_insurance_cash == Decimal("24000.00")
    assert result.labor_market_contribution == Decimal("12000.00")
    # Összes egyéni járulék: 18.5% × 800 000 = 148 000 Ft
    total_personal = (
        result.pension_contribution + result.health_insurance_in_kind
        + result.health_insurance_cash + result.labor_market_contribution
    )
    assert total_personal == Decimal("148000.00")
    # Munkáltatói szocho: 13% × 800 000 = 104 000 Ft
    assert result.szocho == Decimal("104000.00")


def test_commission_with_10_percent_cost_share(tc_2025, monthly_salary_code):
    """Megbízási jogviszony 10 % átalány költséghányad-elszámolással:
    az SZJA-alap a bruttó 90 %-ára csökken (Szja 17. § (3) b)."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("500000"))],
        employment_kind="megbizas",
        cost_share_pct=Decimal("10"),
    )
    result = calculate_pay_run(inp, tc_2025)

    # consolidated_tax_base = 500 000 × 0.9 = 450 000
    assert result.consolidated_tax_base == Decimal("450000.00")
    # SZJA: 15 % × 450 000 = 67 500
    assert result.withheld_tax_advance == Decimal("67500.00")
    # Sanity: warning a számolás-módról
    assert any("Megbízási költséghányad" in w for w in result.warnings)


def test_commission_without_cost_share_default(tc_2025, monthly_salary_code):
    """Megbízási jogviszony cost_share_pct nélkül → minden a teljes adóalapra."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("500000"))],
        employment_kind="megbizas",
        # cost_share_pct default = 0 → nincs átalány
    )
    result = calculate_pay_run(inp, tc_2025)
    assert result.consolidated_tax_base == Decimal("500000.00")
    assert result.withheld_tax_advance == Decimal("75000.00")


def test_cost_share_only_applies_to_megbizas(tc_2025, monthly_salary_code):
    """A cost_share_pct csak megbízási jogviszonyban érvényesül.
    Normál főállásnál figyelmen kívül hagyjuk (védő-háló)."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("500000"))],
        employment_kind="foglalkozas_fo",  # NEM megbízás
        cost_share_pct=Decimal("10"),       # mégis adunk át — figyelmen kívül
    )
    result = calculate_pay_run(inp, tc_2025)
    # Az SZJA-alap NEM csökken (mert nem megbízás)
    assert result.consolidated_tax_base == Decimal("500000.00")


def test_motherly_szocho_exempt_when_below_yearly_cap(tc_2025, monthly_salary_code):
    """2 gyerm. anya, havi 800 000 Ft bér, év eleji állapot → szocho = 0
    (a 34.4 M Ft éves cap-on belül)."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("800000"))],
        personal_credits=PersonalCredits(mother_of_two=True),
        motherly_szocho_cap_used_ytd=Decimal("0"),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.szocho == Decimal("0")
    assert result.motherly_szocho_cap_used_this_month == Decimal("800000")


def test_motherly_szocho_exempt_partial_when_approaching_cap(tc_2025, monthly_salary_code):
    """3 gyerm. anya, havi 5 M Ft bér, már 32 M Ft halmozott az évben.
    Hátralévő cap: 34.356720 M - 32 M = 2.356720 M. Mentes 2.356720 M-ra,
    a maradék 2.643280 M szocho-köteles (13%)."""
    inp = PayRunInput(
        period_year=2026, period_month=8,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("5000000"))],
        personal_credits=PersonalCredits(mother_of_three=True),
        motherly_szocho_cap_used_ytd=Decimal("32000000"),
    )
    result = calculate_pay_run(inp, tc_2025)

    # remaining_cap = 34 356 720 - 32 000 000 = 2 356 720
    # exempt_this_month = min(5 000 000, 2 356 720) = 2 356 720
    # taxable_szocho = 5 000 000 - 2 356 720 = 2 643 280
    # szocho = 2 643 280 × 0.13 = 343 626.4
    assert result.motherly_szocho_cap_used_this_month == Decimal("2356720")
    assert result.szocho == Decimal("343626.40")
    # Warning megjelenik
    assert any("Anyák éves szocho-cap" in w for w in result.warnings)


def test_motherly_szocho_full_payment_when_cap_already_exhausted(tc_2025, monthly_salary_code):
    """Anya, akinek már 34.5 M Ft halmozott — a cap teljesen kimerült.
    A tárgyhavi 800 000 Ft bérre 13% szocho fizetendő."""
    inp = PayRunInput(
        period_year=2026, period_month=11,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("800000"))],
        personal_credits=PersonalCredits(mother_of_two=True),
        motherly_szocho_cap_used_ytd=Decimal("34500000"),  # > cap
    )
    result = calculate_pay_run(inp, tc_2025)

    # remaining_cap = 0, így az egész 800 000 Ft szocho-köteles
    assert result.motherly_szocho_cap_used_this_month == Decimal("0")
    assert result.szocho == Decimal("104000.00")  # 800 000 × 0.13


def test_non_mother_employee_szocho_unaffected_by_cap(tc_2025, monthly_salary_code):
    """Aki nem érintett az anyák kedvezményével, a 34.4 M Ft cap NEM
    érvényesül — minden hónapban 13% szocho a teljes bruttóra."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("800000"))],
        # nincs anyák-kedvezmény flag — még akkor sem, ha cap_used_ytd > 0
        motherly_szocho_cap_used_ytd=Decimal("0"),
    )
    result = calculate_pay_run(inp, tc_2025)

    assert result.szocho == Decimal("104000.00")
    # A motherly_szocho_cap_used_this_month maradjon 0
    assert result.motherly_szocho_cap_used_this_month == Decimal("0")


def test_base_wage_validation_warns_below_minimum(tc_2025, monthly_salary_code):
    """Bértábla-figyelmeztetés: ha a beadott alapbér < min.bér, warning."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("200000"))],
        expected_base_wage_for_validation=Decimal("200000"),  # < 290 800 min.bér
    )
    result = calculate_pay_run(inp, tc_2025)
    assert any("Bértábla" in w and "minimálbér" in w for w in result.warnings)


def test_base_wage_validation_skilled_uses_guaranteed_minimum(tc_2025, monthly_salary_code):
    """Skilled jogviszonynál a garantált bm. a viszonyítási alap."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("320000"))],
        expected_base_wage_for_validation=Decimal("320000"),  # < 348 800 gar.bm.
        requires_skilled_minimum=True,
    )
    result = calculate_pay_run(inp, tc_2025)
    assert any("garantált bérminimum" in w for w in result.warnings)


def test_base_wage_validation_no_warning_when_above_minimum(tc_2025, monthly_salary_code):
    """Min.bér felett nincs warning."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("400000"))],
        expected_base_wage_for_validation=Decimal("400000"),
    )
    result = calculate_pay_run(inp, tc_2025)
    assert not any("Bértábla" in w for w in result.warnings)


def test_csed_gyed_ofd_full_exemption(tc_2025, monthly_salary_code):
    """2025. évi XVI. tv. — CSED / GYED / ÖFD ellátás teljes Szja-mentessége.
    400 000 Ft GYED + 100 000 Ft munkabér: csak a munkabér adóköteles."""
    inp = PayRunInput(
        period_year=2025, period_month=8,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("500000"))],
        # A GYED ténylegesen 400 000 Ft volt (a TB-kifizetőhely érvényesíti).
        csed_gyed_ofd_amount=Decimal("400000"),
    )
    result = calculate_pay_run(inp, tc_2025)

    # consolidated_tax_base = 500 000, ellátás-credit = 400 000, maradék: 100 000
    assert result.csed_gyed_ofd_credit == Decimal("400000.00")
    # SZJA = 15% × 100 000 = 15 000
    assert result.withheld_tax_advance == Decimal("15000.00")


def test_csed_gyed_capped_by_tax_base(tc_2025, monthly_salary_code):
    """Ha a havi ellátás-összeg meghaladja a havi consolidated_tax_base-t
    (pl. átfedés többi jövedelemmel), a kedvezmény csak a maradék adóalapra
    érvényesül — nem mehet negatívba."""
    inp = PayRunInput(
        period_year=2025, period_month=8,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("300000"))],
        # GYED 400 000 — meghaladja a 300 000 Ft munkabért
        csed_gyed_ofd_amount=Decimal("400000"),
    )
    result = calculate_pay_run(inp, tc_2025)

    # A kedvezmény csak az adóalapig terjed (300 000), nincs negatív
    assert result.csed_gyed_ofd_credit == Decimal("300000.00")
    assert result.withheld_tax_advance == Decimal("0.00")


def test_primary_self_employed_minimum_contribution_base(tc_2025, monthly_salary_code):
    """Főfoglalkozású EV: ha a kivett jövedelem 100 000 Ft (< min.bér 112.5%-a =
    290 800 × 1.125 = 327 150 Ft), a járulékalap felülírva a 327 150 Ft-ra.
    Tbj. 6. § + 31. §."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("100000"))],
        employment_kind="egyeni_vallalkozo",
        is_self_employed_primary=True,
    )
    result = calculate_pay_run(inp, tc_2025)

    # Járulékalap: 290 800 × 1.125 = 327 150
    # Nyugdíj: 10 % × 327 150 = 32 715
    assert result.pension_contribution == Decimal("32715.00")
    # Szocho: 13 % × 327 150 = 42 530 (kerekítve 42 529.50)
    assert result.szocho == Decimal("42529.50")
    assert any("Tbj. 6" in w for w in result.warnings)


def test_primary_self_employed_skilled_uses_guaranteed_minimum(tc_2025, monthly_salary_code):
    """Középfokú végzettséget igénylő EV: a járulékalap min. a garantált bm. × 112.5 %.
    348 800 × 1.125 = 392 400 Ft."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("100000"))],
        employment_kind="egyeni_vallalkozo",
        is_self_employed_primary=True,
        requires_skilled_minimum=True,
    )
    result = calculate_pay_run(inp, tc_2025)

    # Garantált bm.: 348 800 × 1.125 = 392 400
    assert result.pension_contribution == Decimal("39240.00")
    assert result.szocho == Decimal("51012.00")


def test_secondary_self_employed_pays_only_on_actual_income(tc_2025, monthly_salary_code):
    """Mellékállású EV: csak a tényleges kivét után fizet — a min.bér × 112.5 %
    felülírás NEM alkalmazódik."""
    inp = PayRunInput(
        period_year=2025, period_month=6,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("100000"))],
        employment_kind="egyeni_vallalkozo",
        is_self_employed_primary=False,  # mellékállású
    )
    result = calculate_pay_run(inp, tc_2025)

    # Járulékalap: 100 000 Ft tényleges
    assert result.pension_contribution == Decimal("10000.00")
    assert result.szocho == Decimal("13000.00")


def test_primary_self_employed_2026_drops_112_5_multiplier(tc_2025, monthly_salary_code):
    """2026.01.01-től megszűnt a 112,5 %-os szorzó: a főfoglalkozású EV minimum
    járulék- és szocho-alapja a min.bér 100 %-a (nem 112,5 %-a).

    A fixture min.bére 290 800 Ft. 2026-ban a minimum alap = 290 800 (nem 327 150),
    így nyugdíjjárulék = 29 080, szocho = 37 804.
    """
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("100000"))],
        employment_kind="egyeni_vallalkozo",
        is_self_employed_primary=True,
    )
    result = calculate_pay_run(inp, tc_2025)

    # 100 % min.bér: 290 800 (NEM 327 150 = ×1.125)
    assert result.pension_contribution == Decimal("29080.00")     # 10 % × 290 800
    assert result.szocho == Decimal("37804.00")                   # 13 % × 290 800
    assert any("100 %" in w for w in result.warnings)


def test_long_term_commission_floor_at_30pct_min_wage(tc_2025, monthly_salary_code):
    """Tartós megbízás (2026): a járulékalap minimuma a minimálbér 30 %-a.
    20 000 Ft díj < 290 800 × 30 % = 87 240 Ft → a 87 240 után megy a járulék."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("20000"))],
        employment_kind="tartos_megbizas",
    )
    result = calculate_pay_run(inp, tc_2025)

    # Floor: 290 800 × 30 % = 87 240 → tb-járulék ÉS szocho ezen az alapon
    assert result.pension_contribution == Decimal("8724.00")      # 10 % × 87 240
    assert result.szocho == Decimal("11341.20")                   # 13 % × 87 240
    assert any("Tartós megbízás" in w for w in result.warnings)
    # SZJA viszont a tényleges 20 000 Ft adóalapon: 15 % × 20 000 = 3 000
    assert result.withheld_tax_advance == Decimal("3000.00")


def test_long_term_commission_above_floor_uses_actual(tc_2025, monthly_salary_code):
    """Tartós megbízás: ha a díj a 30 %-os minimum FÖLÖTT van, a tényleges díj az alap."""
    inp = PayRunInput(
        period_year=2026, period_month=1,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("200000"))],
        employment_kind="tartos_megbizas",
    )
    result = calculate_pay_run(inp, tc_2025)

    # 200 000 > 87 240 floor → a tényleges 200 000 az alap
    assert result.pension_contribution == Decimal("20000.00")     # 10 % × 200 000
    assert result.szocho == Decimal("26000.00")                   # 13 % × 200 000
    assert not any("Tartós megbízás" in w for w in result.warnings)


def test_netak_credit_does_not_reduce_individual_contribution_base(tc_2025, monthly_salary_code):
    """NÉTAK (4+ gyerm. anya): SZJA-mentes ÉS szocho-mentes (2026-os anyák
    éves szocho-cap szabály alatt), DE az egyéni járulékok (nyugdíj 10%,
    eb. 7%, labor market 1.5%) továbbra is a teljes bruttóra számolódnak —
    azoktól nem ment fel az anyák kedvezménye."""
    inp = PayRunInput(
        period_year=2026, period_month=3,
        incomes=[IncomeItem(wage_code=monthly_salary_code, original_amount=Decimal("600000"))],
        personal_credits=PersonalCredits(mother_of_four=True),
    )
    result = calculate_pay_run(inp, tc_2025)

    # SZJA = 0 (NÉTAK teljes mentesség)
    assert result.mother_of_four_credit == Decimal("600000.00")
    assert result.withheld_tax_advance == Decimal("0.00")

    # Egyéni járulékok teljes bruttóra számolódnak — az anyák kedv. nem érinti
    assert result.pension_contribution == Decimal("60000.00")           # 10%
    assert result.health_insurance_in_kind == Decimal("24000.00")        # 4%
    assert result.health_insurance_cash == Decimal("18000.00")           # 3%
    assert result.labor_market_contribution == Decimal("9000.00")        # 1.5%

    # Szocho = 0 a 2026-os új anyák éves szocho-cap miatt
    # (34.4 M Ft cap-en belül, év eleji állapot)
    assert result.szocho == Decimal("0.00")
    assert result.motherly_szocho_cap_used_this_month == Decimal("600000.00")

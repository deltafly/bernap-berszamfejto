"""Adat-vezérelt bérszámfejtési regressziós esetek (multi-engine).

Minden `tests/cases/*.json` egy reprezentatív eset. A `engine` mező dönti el,
melyik motor fut:

  - "pay_run"  → calculate_pay_run         (normál munkaviszony)
  - "efo"      → calculate_efo_pay_run     (egyszerűsített foglalkoztatás)
  - "flat_tax" → calculate_flat_tax_annual (átalányadós EV, éves)

Új audit-eset hozzáadása = 1 JSON-fájl, 0 Python-sor. A motorok
tiszta-funkcionálisak, ezért DB nélkül futnak.

Üres `expected` → a teszt nem bukik: futtat, alap-épséget ellenőriz, és
kiírja a SZÁMOLT golden-jelölteket (befagyasztáshoz / bérszakértői
jóváhagyáshoz). Kitöltött `expected` → pontos egyezést követel.

A golden-értékek engine-számoltak (karakterizáció); a jogszabályi
helyességet bérszakértő igazolja — ez a RELEASE_CHECKLIST #1 blokkoló.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from payroll_api.services.efo_engine import (
    EfoInput,
    EfoKind,
    EfoSkillLevel,
    calculate_efo_pay_run,
)
from payroll_api.services.flat_tax_engine import (
    FlatTaxCostShare,
    FlatTaxInput,
    calculate_flat_tax_annual,
)
from payroll_api.services.payroll_engine import (
    DeductionItem,
    FamilyAllowance,
    IncomeItem,
    PayRunInput,
    PersonalCredits,
    Regularity,
    TaxConstantKind,
    TaxConstants,
    WageCode,
    WageCodeGroup,
    calculate_pay_run,
)

CASES_DIR = Path(__file__).parent / "cases"

PAY_RUN_FIELDS = (
    "wage_income", "consolidated_income", "consolidated_tax_base",
    "family_allowance_used", "family_contribution_credit_used",
    "young_under_25_credit", "severely_disabled_credit", "newlywed_credit",
    "total_deductions", "withheld_tax_advance",
    "pension_contribution", "health_insurance_in_kind", "health_insurance_cash",
    "labor_market_contribution", "szocho", "net_payable",
)
EFO_FIELDS = (
    "total_kozteher", "total_gross_wage", "total_exempt_cap",
    "over_cap_taxable_amount", "net_payable",
)
FLAT_TAX_FIELDS = (
    "deductible_cost_amount", "annual_tax_base", "tax_exempt_amount",
    "annual_taxable_amount", "annual_szja",
)

_RATE_BLOCK = {
    TaxConstantKind.TAX_ADVANCE_RATE_PERCENT: Decimal("15"),
    TaxConstantKind.PENSION_CONTRIBUTION_RATE_PERCENT: Decimal("10"),
    TaxConstantKind.HEALTH_INSURANCE_IN_KIND_RATE_PERCENT: Decimal("4"),
    TaxConstantKind.HEALTH_INSURANCE_CASH_RATE_PERCENT: Decimal("3"),
    TaxConstantKind.LABOR_MARKET_CONTRIBUTION_RATE_PERCENT: Decimal("1.5"),
    TaxConstantKind.SZOCHO_RATE_PERCENT: Decimal("13"),
    TaxConstantKind.NEWLYWED_TAX_CREDIT_MONTHLY: Decimal("33335"),
    TaxConstantKind.ROUNDING_UNIT: Decimal("5"),
    TaxConstantKind.STANDARD_MONTHLY_WORKHOURS: Decimal("174"),
}


def _tax_constants(year: int) -> TaxConstants:
    """Évfordulós konstans-szett a hatályos SQL-seed szerint."""
    if year == 2025:
        return TaxConstants(valid_for=date(2025, 6, 15), values={
            **_RATE_BLOCK,
            TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("290800"),
            TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS: Decimal("348800"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_1: Decimal("66670"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_2: Decimal("133330"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_3PLUS: Decimal("220000"),
            TaxConstantKind.SEVERELY_DISABLED_TAX_CREDIT_MONTHLY: Decimal("96900"),
            TaxConstantKind.YOUNG_UNDER_25_TAX_EXEMPT_CAP_MONTHLY: Decimal("656785"),
            TaxConstantKind.YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY: Decimal("656785"),
            TaxConstantKind.MOTHER_OF_FOUR_TAX_CREDIT_CAP_MONTHLY: Decimal("0"),
            TaxConstantKind.MOTHER_OF_TWO_TAX_CREDIT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.MOTHER_OF_THREE_TAX_CREDIT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.MOTHERLY_YEARLY_SZOCHO_CAP: Decimal("34356720"),
        })
    if year == 2026:
        return TaxConstants(valid_for=date(2026, 6, 15), values={
            **_RATE_BLOCK,
            TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("322800"),
            TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS: Decimal("373200"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_1: Decimal("66670"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_2: Decimal("133330"),
            TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_3PLUS: Decimal("220000"),
            TaxConstantKind.SEVERELY_DISABLED_TAX_CREDIT_MONTHLY: Decimal("107600"),
            TaxConstantKind.YOUNG_UNDER_25_TAX_EXEMPT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.MOTHER_OF_FOUR_TAX_CREDIT_CAP_MONTHLY: Decimal("0"),
            TaxConstantKind.MOTHER_OF_TWO_TAX_CREDIT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.MOTHER_OF_THREE_TAX_CREDIT_CAP_MONTHLY: Decimal("715765"),
            TaxConstantKind.MOTHERLY_YEARLY_SZOCHO_CAP: Decimal("34356720"),
            TaxConstantKind.EFO_KOZTEHER_MEZOGAZD_1_120_PCT: Decimal("0.0075"),
            TaxConstantKind.EFO_KOZTEHER_MEZOGAZD_121_210_PCT: Decimal("0.01125"),
            TaxConstantKind.EFO_KOZTEHER_TURISZTIKAI_PCT: Decimal("0.0075"),
            TaxConstantKind.EFO_KOZTEHER_ALKALMI_PCT: Decimal("0.015"),
            TaxConstantKind.EFO_KOZTEHER_FILMIPARI_PCT: Decimal("0.03"),
            TaxConstantKind.EFO_DAILY_EXEMPT_CAP_UNSKILLED: Decimal("19305"),
            TaxConstantKind.EFO_DAILY_EXEMPT_CAP_SKILLED: Decimal("22308"),
            TaxConstantKind.EFO_YEARLY_MAX_DAYS_MEZOGAZD: Decimal("210"),
            TaxConstantKind.EFO_YEARLY_MAX_DAYS_TURISZTIKAI: Decimal("120"),
            TaxConstantKind.EFO_YEARLY_MAX_DAYS_ALKALMI: Decimal("120"),
        })
    raise ValueError(f"Nincs konstans-szett a(z) {year} évre")


def _wage_code(code: str, name: str, non_regular: bool) -> WageCode:
    return WageCode(
        code=code, name=name,
        group=WageCodeGroup.NON_REGULAR_INCOME if non_regular else WageCodeGroup.REGULAR_INCOME,
        regularity=Regularity.NON_REGULAR if non_regular else Regularity.REGULAR,
        is_pro_rated=False,
        applies_szocho=True, applies_pension_contribution=True,
        applies_health_insurance_in_kind=True, applies_health_insurance_cash=True,
        applies_labor_market_contribution=True,
    )


def _run_pay_run(case: dict, m: dict):
    tc = _tax_constants(case["tax_constants_year"])
    incomes = [
        IncomeItem(_wage_code(i["code"], i["name"], i.get("non_regular", False)),
                   Decimal(str(i["amount"])))
        for i in m["incomes"]
    ]
    fa = m.get("family_allowance_eligible_count", 0)
    pc = m.get("personal_credits", {})
    deductions = [
        DeductionItem(
            wage_code=WageCode(
                code=d["code"], name=d["name"], group=WageCodeGroup.DEDUCTION,
            ),
            fixed_amount=Decimal(str(d["fixed_amount"])),
            priority=d.get("priority", 100),
        )
        for d in m.get("deductions", [])
    ]
    inp = PayRunInput(
        period_year=m["period_year"], period_month=m["period_month"],
        incomes=incomes,
        deductions=deductions,
        family_allowance=FamilyAllowance(eligible_count=fa) if fa else None,
        personal_credits=PersonalCredits(**pc),
        workdays_in_month=m["workdays_in_month"], worked_days=m["worked_days"],
        employment_kind=m.get("employment_kind", "foglalkozas_fo"),
        cost_share_pct=Decimal(str(m.get("cost_share_pct", 0))),
    )
    res = calculate_pay_run(inp, tc)
    gross = sum((Decimal(str(i["amount"])) for i in m["incomes"]), Decimal("0"))
    assert res.wage_income + res.non_regular_income == gross, "bruttó-összeg eltér"
    assert 0 <= res.net_payable <= gross
    assert res.net_payable % tc.get(TaxConstantKind.ROUNDING_UNIT) == 0
    return {f: str(getattr(res, f)) for f in PAY_RUN_FIELDS}, res.warnings


def _run_efo(case: dict, m: dict):
    tc = _tax_constants(case["tax_constants_year"])
    inp = EfoInput(
        period_year=m["period_year"], period_month=m["period_month"],
        efo_kind=EfoKind(m["efo_kind"]),
        skill_level=EfoSkillLevel(m.get("skill_level", "unskilled")),
        days_worked=m["days_worked"],
        daily_gross_wage=Decimal(str(m["daily_gross_wage"])),
        days_used_ytd_before=m.get("days_used_ytd_before", 0),
        minimum_wage_monthly=tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS),
    )
    res = calculate_efo_pay_run(inp, tc)
    assert res.total_gross_wage == Decimal(str(m["daily_gross_wage"])) * m["days_worked"]
    assert res.net_payable >= 0
    return {f: str(getattr(res, f)) for f in EFO_FIELDS}, res.warnings


def _run_flat_tax(case: dict, m: dict):
    inp = FlatTaxInput(
        period_year=m["period_year"],
        annual_gross_revenue=Decimal(str(m["annual_gross_revenue"])),
        cost_share=FlatTaxCostShare(m.get("cost_share", 40)),
        annual_tax_exempt_cap=Decimal(str(m["annual_tax_exempt_cap"])),
    )
    res = calculate_flat_tax_annual(inp)
    assert res.annual_szja >= 0
    return {f: str(getattr(res, f)) for f in FLAT_TAX_FIELDS}, res.warnings


_DISPATCH = {"pay_run": _run_pay_run, "efo": _run_efo, "flat_tax": _run_flat_tax}


def _load_cases():
    out = []
    for f in sorted(CASES_DIR.glob("*.json")):
        case = json.loads(f.read_text(encoding="utf-8"))
        engine = case.get("engine", "pay_run")
        for m in case["months"]:
            out.append((case["case_id"], engine, m.get("period_month", 0), case, m))
    return out


_CASES = _load_cases()


@pytest.mark.parametrize(
    ("case_id", "engine", "month", "case", "m"),
    _CASES,
    ids=[f"{c}-{e}-{mo:02d}" for c, e, mo, *_ in _CASES],
)
def test_regression_case(case_id, engine, month, case, m):
    computed, warnings = _DISPATCH[engine](case, m)

    expected = m.get("expected") or {}
    if not expected:
        print(f"\n[{case_id} {engine} {month:02d}] SZÁMOLT golden-jelöltek:")
        print(json.dumps(computed, ensure_ascii=False, indent=2))
        if warnings:
            print("  warnings:", warnings)
        pytest.skip(f"{case_id} {month:02d}: expected üres — golden bevárásra vár")

    for fld, exp in expected.items():
        assert computed[fld] == str(exp), (
            f"{case_id} {engine} {month:02d} · {fld}: várt {exp}, kapott {computed[fld]}"
        )

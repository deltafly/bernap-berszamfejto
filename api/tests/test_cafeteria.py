"""Cafeteria service tesztek — Szja tv. 70-71. §, 2026-os szabályok.

A 4 adózási kategória:
  - tax_free       (0%)         pl. óvodai-bölcsődei, sportbérlet
  - fringe_benefit (28%)        pl. SZÉP-kártya, otthontámogatás
  - specified      (~33%)       pl. csekély értékű ajándék (×1.18)
  - wage_income    (összevont)  pl. pénzbeli prémium
"""
import pytest
from decimal import Decimal

from payroll_api.services.cafeteria import (
    TaxCategory,
    TAX_RATES_2026,
    LIMITS_2026,
    CATALOG_2026,
    calculate_cafeteria_taxes,
)


# ─── Adózási kulcsok 2026 ───────────────────────────────────

class TestTaxRates2026:
    def test_tax_free_zero_percent(self):
        rates = TAX_RATES_2026[TaxCategory.TAX_FREE]
        assert rates["szja_rate"] == Decimal("0")
        assert rates["szocho_rate"] == Decimal("0")
        assert rates["multiplier"] == Decimal("1.00")

    def test_fringe_benefit_28_percent(self):
        """SZÉP-kártya: 15% SZJA + 13% SZHO = 28% effektív"""
        rates = TAX_RATES_2026[TaxCategory.FRINGE_BENEFIT]
        assert rates["szja_rate"] == Decimal("0.15")
        assert rates["szocho_rate"] == Decimal("0.13")
        assert rates["multiplier"] == Decimal("1.00")

    def test_specified_18_multiplier(self):
        """Csekély értékű ajándék: bruttó × 1.18 az adóalap"""
        rates = TAX_RATES_2026[TaxCategory.SPECIFIED]
        assert rates["szja_rate"] == Decimal("0.15")
        assert rates["szocho_rate"] == Decimal("0.13")
        assert rates["multiplier"] == Decimal("1.18")

    def test_wage_income_normal(self):
        """Munkajövedelem: standard adóterhek"""
        rates = TAX_RATES_2026[TaxCategory.WAGE_INCOME]
        assert rates["szja_rate"] == Decimal("0.15")


# ─── Keretösszegek 2026 ──────────────────────────────────────

class TestLimits2026:
    def test_szep_kartya_yearly(self):
        """SZÉP-kártya 450 000 Ft/év"""
        assert LIMITS_2026["SZEP_KARTYA_YEARLY"] == Decimal("450000")

    def test_otthontam_35_alatt_yearly(self):
        """Otthontámogatás 35 alatti: 1,8M Ft/év"""
        assert LIMITS_2026["OTTHONTAM_YEARLY"] == Decimal("1800000")

    def test_otthontam_monthly(self):
        """Havonta 150e Ft"""
        assert LIMITS_2026["OTTHONTAM_MONTHLY"] == Decimal("150000")

    def test_csekely_erteku_minimum_wage_10pct(self):
        """Csekély értékű: minimálbér 10%-a"""
        # 322 800 × 0.10 = 32 280
        assert LIMITS_2026["CSEKELY_ERTEKU_AJANDEK_YEARLY"] == Decimal("32280.0")


# ─── 2026-os katalógus ──────────────────────────────────────

class TestCatalog2026:
    def test_six_elements(self):
        """A 2026-os alap-katalógusban 6 elem van"""
        assert len(CATALOG_2026) == 6

    def test_szep_kartya_in_catalog(self):
        codes = [el["code"] for el in CATALOG_2026]
        assert "SZEP_KARTYA" in codes

    def test_otthontam_in_catalog(self):
        codes = [el["code"] for el in CATALOG_2026]
        assert "OTTHONTAM_35_ALATT" in codes

    def test_szep_is_fringe_benefit(self):
        """SZÉP-kártya béren kívüli juttatás (28%)"""
        szep = next(el for el in CATALOG_2026 if el["code"] == "SZEP_KARTYA")
        assert szep["tax_category"] == TaxCategory.FRINGE_BENEFIT

    def test_csekely_is_specified(self):
        """Csekély értékű ajándék: egyes meghatározott juttatás"""
        ajandek = next(el for el in CATALOG_2026 if el["code"] == "CSEKELY_ERTEKU_AJANDEK")
        assert ajandek["tax_category"] == TaxCategory.SPECIFIED


# ─── Adóterhek-kalkulátor ──────────────────────────────────

class TestCalculateCafeteriaTaxes:
    def test_szep_kartya_50e(self):
        """SZÉP-kártya 50 000 Ft.

        SZJA: 50000 × 0.15 = 7 500
        SZHO: 50000 × 0.13 = 6 500
        Munkáltatói össz-költség: 50 000 + 7 500 + 6 500 = 64 000
        """
        result = calculate_cafeteria_taxes(
            gross_amount=Decimal("50000"),
            tax_category=TaxCategory.FRINGE_BENEFIT,
        )
        assert result.szja_amount == Decimal("7500")
        assert result.szocho_amount == Decimal("6500")
        assert result.total_employer_cost == Decimal("64000")
        assert result.employee_net == Decimal("50000")  # a dolgozó a bruttót kapja

    def test_csekely_ajandek_30e(self):
        """Csekély értékű ajándék 30 000 Ft.

        Adóalap = 30 000 × 1.18 = 35 400
        SZJA: 35 400 × 0.15 = 5 310
        SZHO: 35 400 × 0.13 = 4 602
        Munkáltatói össz-költség: 30 000 + 5 310 + 4 602 = 39 912
        """
        result = calculate_cafeteria_taxes(
            gross_amount=Decimal("30000"),
            tax_category=TaxCategory.SPECIFIED,
        )
        assert result.tax_base == Decimal("35400")
        assert result.szja_amount == Decimal("5310")
        assert result.szocho_amount == Decimal("4602")
        assert result.total_employer_cost == Decimal("39912")

    def test_sportberlet_tax_free(self):
        """Sportbérlet 25 000 Ft adómentes.

        Munkáltatói költség = bruttó (0 közteher)
        """
        result = calculate_cafeteria_taxes(
            gross_amount=Decimal("25000"),
            tax_category=TaxCategory.TAX_FREE,
        )
        assert result.szja_amount == Decimal("0")
        assert result.szocho_amount == Decimal("0")
        assert result.total_employer_cost == Decimal("25000")

    def test_employer_cost_higher_for_specified(self):
        """A 'specified' kategória mindig drágább mint a 'fringe_benefit' ugyanazon bruttón."""
        gross = Decimal("100000")
        fringe = calculate_cafeteria_taxes(gross, TaxCategory.FRINGE_BENEFIT)
        specified = calculate_cafeteria_taxes(gross, TaxCategory.SPECIFIED)

        # specified > fringe_benefit
        assert specified.total_employer_cost > fringe.total_employer_cost
        # Konkrétan: fringe = 128 000, specified ≈ 133 040
        assert fringe.total_employer_cost == Decimal("128000")
        assert specified.total_employer_cost == Decimal("133040")

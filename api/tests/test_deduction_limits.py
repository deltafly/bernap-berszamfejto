"""Mt. 161. § levonási limit tesztek.

A munkabérből levonásnak (gyermektartás, letiltás, bérelőleg) szigorú felső
határa van:
  - Gyermektartás: max 50% nettó
  - Bírósági letiltás: max 33% nettó
  - Bérelőleg-visszafizetés: max 33% nettó
  - Egyéb (önkéntes): max 33% nettó
  - Összes együtt: 50% (gyermektartással 66%)
"""
import pytest
from decimal import Decimal

from payroll_api.services.deduction_limits import (
    DeductionItem,
    LIMITS,
    DEDUCTION_CATEGORY,
    check_deduction_limits,
    truncate_deductions_to_limit,
)


# ─── Konstansok ─────────────────────────────────────────────

class TestLimits:
    def test_child_support_50_percent(self):
        assert LIMITS["child_support"] == Decimal("0.50")

    def test_court_seizure_33_percent(self):
        assert LIMITS["court_seizure"] == Decimal("0.33")

    def test_wage_advance_33_percent(self):
        assert LIMITS["wage_advance"] == Decimal("0.33")

    def test_voluntary_33_percent(self):
        assert LIMITS["voluntary"] == Decimal("0.33")

    def test_total_50_percent(self):
        """Levonás-összes max 50% nettó (gyermektartás nélkül)"""
        assert LIMITS["_total"] == Decimal("0.50")

    def test_total_with_child_support_66_percent(self):
        """Gyermektartás + más együtt: 66%"""
        assert LIMITS["_total_with_child_support"] == Decimal("0.66")


# ─── Kategória-mapping ─────────────────────────────────────

class TestCategoryMapping:
    def test_0900_is_child_support(self):
        assert DEDUCTION_CATEGORY["0900"] == "child_support"

    def test_0909_is_court_seizure(self):
        assert DEDUCTION_CATEGORY["0909"] == "court_seizure"

    def test_0957_is_wage_advance(self):
        """0957 = bérelőleg-visszafizetés"""
        assert DEDUCTION_CATEGORY["0957"] == "wage_advance"

    def test_0901_is_voluntary(self):
        """0901 = érdekképviseleti tagdíj — önkéntes"""
        assert DEDUCTION_CATEGORY["0901"] == "voluntary"


# ─── check_deduction_limits ─────────────────────────────────

class TestCheckDeductionLimits:
    def test_no_deductions_allowed(self):
        """Ha nincs levonás, mindig OK"""
        result = check_deduction_limits(
            net_payable=Decimal("250000"),
            deductions=[],
        )
        assert result.allowed is True
        assert result.requested_total == Decimal("0")
        assert len(result.warnings) == 0

    def test_small_voluntary_deduction_allowed(self):
        """5000 Ft önkéntes levonás 250e Ft nettóra: belefér 33%-os limitbe"""
        result = check_deduction_limits(
            net_payable=Decimal("250000"),
            deductions=[
                DeductionItem(code="0901", amount=Decimal("5000"), priority=80),
            ],
        )
        assert result.allowed is True
        assert result.requested_total == Decimal("5000")

    def test_voluntary_exceeds_33_percent(self):
        """100 000 Ft önkéntes levonás 250e nettóra (40%) → meghaladja"""
        result = check_deduction_limits(
            net_payable=Decimal("250000"),
            deductions=[
                DeductionItem(code="0901", amount=Decimal("100000"), priority=80),
            ],
        )
        assert result.allowed is False
        assert len(result.warnings) > 0
        # Konkrétan a kategória és össz-limit is megsérül
        assert any("33%" in w or "50%" in w for w in result.warnings)

    def test_child_support_50_percent_within_limit(self):
        """120 000 Ft gyermektartás 250e nettóra (48%): belefér"""
        result = check_deduction_limits(
            net_payable=Decimal("250000"),
            deductions=[
                DeductionItem(code="0900", amount=Decimal("120000"), priority=10),
            ],
        )
        assert result.allowed is True
        assert result.has_child_support is True

    def test_child_support_over_50_percent(self):
        """150 000 Ft gyermektartás 250e nettóra (60%): nem fér bele"""
        result = check_deduction_limits(
            net_payable=Decimal("250000"),
            deductions=[
                DeductionItem(code="0900", amount=Decimal("150000"), priority=10),
            ],
        )
        assert result.allowed is False

    def test_combined_with_child_support_66_percent(self):
        """Gyermektartás 50% + bérelőleg 16% = 66%, épp belefér"""
        result = check_deduction_limits(
            net_payable=Decimal("300000"),
            deductions=[
                # 150 000 Ft gyermektartás (50%)
                DeductionItem(code="0900", amount=Decimal("150000"), priority=10),
                # 48 000 Ft bérelőleg (16%)
                DeductionItem(code="0957", amount=Decimal("48000"), priority=50),
            ],
        )
        # Total 198 000 Ft, ami 66% (300 000 × 0.66 = 198 000)
        # Az allowed_total 198 000, a requested_total ≤ 198 000
        assert result.has_child_support is True
        assert result.requested_total == Decimal("198000")
        assert result.allowed_total == Decimal("198000")

    def test_combined_exceeds_66_percent_with_child_support(self):
        """Gyermektartás 50% + bérelőleg 33% = 83%, túl sok"""
        result = check_deduction_limits(
            net_payable=Decimal("300000"),
            deductions=[
                DeductionItem(code="0900", amount=Decimal("150000"), priority=10),
                DeductionItem(code="0957", amount=Decimal("100000"), priority=50),
            ],
        )
        assert result.allowed is False
        assert result.truncation_amount > 0


# ─── truncate_deductions_to_limit ──────────────────────────

class TestTruncateDeductions:
    def test_no_truncation_when_within_limit(self):
        """Ha minden bele fér, semmit nem csonkolunk"""
        deductions = [
            DeductionItem(code="0901", amount=Decimal("5000"), priority=80),
        ]
        result_deductions, _ = truncate_deductions_to_limit(
            net_payable=Decimal("250000"),
            deductions=deductions,
        )
        assert len(result_deductions) == 1
        assert result_deductions[0].amount == Decimal("5000")

    def test_truncate_voluntary_when_over_limit(self):
        """100 000 Ft önkéntes 250e nettóra: csonkolja 82 500-ra (33%)"""
        deductions = [
            DeductionItem(code="0901", amount=Decimal("100000"), priority=80),
        ]
        result_deductions, check = truncate_deductions_to_limit(
            net_payable=Decimal("250000"),
            deductions=deductions,
        )
        # Csonkolva: 250000 × 0.33 = 82 500
        # Az össz-limit is 50% = 125 000, de a 33%-os kategória limit szigorúbb
        assert result_deductions[0].amount == Decimal("82500")

    def test_priority_order_preserves_higher_priority(self):
        """Csonkolásnál a magasabb prioritású megmarad, alacsonyabb csorbul"""
        deductions = [
            # Gyermektartás (prio 10): 150 000
            DeductionItem(code="0900", amount=Decimal("150000"), priority=10),
            # Önkéntes (prio 80): 100 000  
            DeductionItem(code="0901", amount=Decimal("100000"), priority=80),
        ]
        # Net 300 000, max együtt 198 000 (66% gyermektartással)
        # Gyermektartás 150 000 marad, önkéntes csonkul: 198 000 - 150 000 = 48 000
        result_deductions, check = truncate_deductions_to_limit(
            net_payable=Decimal("300000"),
            deductions=deductions,
        )

        ds_by_code = {d.code: d.amount for d in result_deductions}
        assert ds_by_code.get("0900") == Decimal("150000"), \
            "Gyermektartás teljes mértékben megmarad"
        # Önkéntes csonkítva
        assert ds_by_code.get("0901", Decimal("0")) < Decimal("100000")


# ─── Vht. új-szabály (2025. évi XVI. tv. 6-7. §, 2025.07.01-től) ────────────


class TestVhtNewRule2025:
    """A 2025. évi XVI. törvény szerinti Vht.-módosítás tesztjei.

    Két új paraméter:
      - family_allowance_credit_amount: a családi kedv. mentes a letiltás-alapból
      - vht_min_net_exempt: dinamikus min. nettó, ami a végrehajtás után marad
    """

    def test_family_allowance_exempted_from_levy_base(self):
        """Net 300 000 Ft, családi kedv. 100 000 Ft, letiltás (court_seizure) 100 000:
        a letiltás-alap = 300 000 - 100 000 = 200 000, max 33% = 66 000 Ft."""
        deductions = [
            DeductionItem(code="0909", amount=Decimal("100000"), priority=20),
        ]
        truncated, _ = truncate_deductions_to_limit(
            net_payable=Decimal("300000"),
            deductions=deductions,
            family_allowance_credit_amount=Decimal("100000"),
        )
        # Csonkolva 100 000 → 66 000 (200 000 × 33%)
        assert truncated[0].amount == Decimal("66000")

    def test_family_allowance_changes_levy_base_pre_truncation_check(self):
        """A pre-truncation check_deduction_limits jelzi, hogy 100 000 nem fér
        a 66 000 Ft-os keretbe (családi kedv. levonva)."""
        deductions = [
            DeductionItem(code="0909", amount=Decimal("100000"), priority=20),
        ]
        check = check_deduction_limits(
            net_payable=Decimal("300000"),
            deductions=deductions,
            family_allowance_credit_amount=Decimal("100000"),
        )
        # 100 000 igényelt levonás > 66 000 keret (33% × 200 000 levonási alap)
        assert not check.allowed
        assert check.requested_total == Decimal("100000")
        # Az össz-keret 50% × 200 000 = 100 000, és a kategória-limit 33% × 200 000 = 66 000.
        # A figyelmeztetésnek tartalmaznia kell egy kategória-szintű meghaladást.
        assert len(check.warnings) > 0

    def test_vht_min_net_exempt_protects_minimum_take_home(self):
        """Net 150 000 Ft, gyermektartás 80 000 Ft, Vht. min-exempt 116 029 Ft:
        a gyermektartás max-imun 150 000 - 116 029 = 33 971 Ft.
        Bár a Mt. 161. § 50% szerint elvileg 75 000-ig terjedne."""
        deductions = [
            DeductionItem(code="0900", amount=Decimal("80000"), priority=10),
        ]
        truncated, check = truncate_deductions_to_limit(
            net_payable=Decimal("150000"),
            deductions=deductions,
            vht_min_net_exempt=Decimal("116029"),
        )
        # A levonás csonkolva: max 33 971 Ft mehet (150 000 - 116 029)
        assert truncated[0].amount == Decimal("33971")
        # A munkavállalónak marad: 150 000 - 33 971 = 116 029 Ft
        assert (Decimal("150000") - truncated[0].amount) == Decimal("116029")

    def test_vht_exempt_only_applies_to_execution_deductions(self):
        """A Vht. min-exempt CSAK a végrehajtási levonásokra (gyermektartás,
        bírósági letiltás) érvényesül. Önkéntes (tagdíj) NEM korlátozott."""
        deductions = [
            # Önkéntes tagdíj — nem-végrehajtás
            DeductionItem(code="0901", amount=Decimal("40000"), priority=80),
        ]
        truncated, _ = truncate_deductions_to_limit(
            net_payable=Decimal("150000"),
            deductions=deductions,
            vht_min_net_exempt=Decimal("116029"),  # SZÁNDÉKOSAN ad át — figyelmen kívül
        )
        # Az önkéntes 40 000 belefér a 33%-os limitbe (150 000 × 0.33 = 49 500),
        # és a Vht. min-exempt nem érvényesül (mert nincs végrehajtás-tartalmú levonás).
        assert truncated[0].amount == Decimal("40000")

    def test_combined_xvi_tv_full_path(self):
        """Net 300 000 Ft, családi kedv. 80 000, gyermektartás 150 000, Vht. min-exempt
        116 029. Letiltás-alap = 220 000, gyermektartás max 50% = 110 000;
        de Vht. min-exempt további szigorítás: net - 116 029 = 183 971 → minimum.
        A kettő közül a kisebb határoz: 110 000 Ft."""
        deductions = [
            DeductionItem(code="0900", amount=Decimal("150000"), priority=10),
        ]
        truncated, _ = truncate_deductions_to_limit(
            net_payable=Decimal("300000"),
            deductions=deductions,
            family_allowance_credit_amount=Decimal("80000"),
            vht_min_net_exempt=Decimal("116029"),
        )
        # 220 000 × 0.50 = 110 000 (kategória-szabály a 33-50%-os)
        assert truncated[0].amount == Decimal("110000")

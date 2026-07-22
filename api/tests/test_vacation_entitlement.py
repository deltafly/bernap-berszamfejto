"""Szabadság-jogosultság tesztek — Mt. 116-120. §

Alap: 20 nap mindenkinek.
+ életkor (25-45+ év között 1-10 nap)
+ gyermek (1-2 gy = 2 nap, 2 gy = 4, 3+ gy = 7 nap)
+ egyedülálló szülő (+1)
+ fiatal munkavállaló <18 (+5)
+ fogyatékos (+5)
"""
import pytest
from datetime import date

from payroll_api.services.vacation_entitlement import (
    calculate_entitlement,
    calculate_pro_rated_entitlement,
    AGE_EXTRA_DAYS,
    CHILD_EXTRA_DAYS,
    CHILD_AGE_LIMIT,
    _age_at,
    _age_extra,
    _child_extra,
)


# ─── Életkor-számítás ─────────────────────────────────────

class TestAgeAt:
    def test_birth_in_january_year_after(self):
        """1990-01-15 születésű 2026-01-01-én 35"""
        assert _age_at(date(1990, 1, 15), date(2026, 1, 1)) == 35

    def test_birth_in_december_not_yet(self):
        """1990-12-15 születésű 2026-01-01-én még csak 35"""
        assert _age_at(date(1990, 12, 15), date(2026, 1, 1)) == 35

    def test_birthday_today(self):
        """A születésnap napján: már +1 év"""
        assert _age_at(date(1990, 1, 1), date(2026, 1, 1)) == 36


# ─── Életkor-pótszabadság ─────────────────────────────────

class TestAgeExtra:
    def test_under_25_zero(self):
        assert _age_extra(24) == 0

    def test_25_one_day(self):
        assert _age_extra(25) == 1

    def test_30_two_days(self):
        """30 év: 28-tól 2 nap"""
        assert _age_extra(30) == 2

    def test_45_max_10(self):
        """45+ év: max 10 nap"""
        assert _age_extra(45) == 10
        assert _age_extra(60) == 10  # marad 10


# ─── Gyermek-pótszabadság ─────────────────────────────────

class TestChildExtra:
    def test_no_children(self):
        assert _child_extra(0) == 0

    def test_one_child_two_days(self):
        assert _child_extra(1) == 2

    def test_two_children_four_days(self):
        assert _child_extra(2) == 4

    def test_three_children_seven_days(self):
        assert _child_extra(3) == 7

    def test_five_children_capped_at_seven(self):
        """5 gyermek is ugyanannyi mint 3"""
        assert _child_extra(5) == 7


# ─── calculate_entitlement: teljes éves jogosultság ───────

class TestCalculateEntitlement:
    def test_basic_30_year_old_no_children(self):
        """30 éves, gyermektelen: 20 + 2 = 22 nap"""
        result = calculate_entitlement(
            birth_date=date(1995, 6, 15),  # 30 lesz 2026-ban
            tax_year=2026,
        )
        assert result.base_days == 20
        assert result.age_extra_days == 2
        assert result.total_days == 22

    def test_40_year_old_two_children_under_16(self):
        """Tinódi: 40 év (1985-12 → 2026-01-01-én 40)
        + 2 gyermek (mindkettő 16 alatti)
        = 20 + 7 (40 év) + 4 (2 gy) = 31 nap"""
        result = calculate_entitlement(
            birth_date=date(1985, 12, 15),  # 40 év a tárgyév jan 1-én
            tax_year=2026,
            children=[date(2015, 5, 1), date(2018, 8, 10)],  # 10 és 7 év
        )
        assert result.age_extra_days == 7  # 39-től 7 nap (40 → 7)
        assert result.child_extra_days == 4
        assert result.total_days == 31

    def test_45_year_old_three_children(self):
        """45 év + 3 gyermek = 20 + 10 + 7 = 37 nap"""
        result = calculate_entitlement(
            birth_date=date(1980, 12, 31),  # 2026.01.01-én épp 45
            tax_year=2026,
            children=[date(2010, 1, 1), date(2012, 1, 1), date(2015, 1, 1)],
        )
        assert result.age_extra_days == 10
        assert result.child_extra_days == 7
        assert result.total_days == 37

    def test_child_over_16_not_counted(self):
        """16 évnél idősebb gyermek nem számít a pótszabadságba"""
        result = calculate_entitlement(
            birth_date=date(1985, 6, 15),  # 40 év
            tax_year=2026,
            children=[date(2008, 1, 1)],  # 18 évesen, már nem számít
        )
        assert result.child_extra_days == 0

    def test_single_parent_one_child(self):
        """Egyedülálló szülő, 1 gyermek (≤16): +1 extra"""
        result = calculate_entitlement(
            birth_date=date(1985, 6, 15),
            tax_year=2026,
            children=[date(2018, 1, 1)],
            is_single_parent=True,
        )
        assert result.child_extra_days == 2  # 1 gyermek
        assert result.single_parent_extra_days == 1
        # Total: 20 + 7 (40 év) + 2 (1 gy) + 1 (egyedülálló) = 30
        assert result.total_days == 30

    def test_disabled_worker_plus_five(self):
        """Fogyatékos munkavállaló + 5 nap"""
        result = calculate_entitlement(
            birth_date=date(1985, 6, 15),
            tax_year=2026,
            is_disabled=True,
        )
        assert result.disability_extra_days == 5
        # 20 + 7 (40 év) + 5 = 32
        assert result.total_days == 32

    def test_young_worker_under_18(self):
        """18 év alatti munkavállaló + 5"""
        result = calculate_entitlement(
            birth_date=date(2010, 6, 15),  # 16 év a tárgyév 01.01-én
            tax_year=2026,
        )
        assert result.young_worker_extra_days == 5
        # 20 + 0 (16 < 25) + 5 (fiatal) = 25
        assert result.total_days == 25


# ─── Időarányos szabadság (kilépő) ─────────────────────────

class TestProRatedEntitlement:
    def test_full_year_employment(self):
        """Egész évben dolgozott: teljes 22 nap"""
        full, pro_rated = calculate_pro_rated_entitlement(
            birth_date=date(1995, 6, 15),
            tax_year=2026,
            employment_start=date(2020, 1, 1),
            employment_end=None,  # nem lépett ki
        )
        assert full.total_days == 22
        assert pro_rated == 22

    def test_april_15_exit(self):
        """Sukán 2026.04.15-én kilépett.

        Ha 31 napot kapna (40 év, 2 gy), akkor időarányosan:
          jan-feb-mar-apr.15 = 31+28+31+15 = 105 nap
          Az év 365 napjából.
          31 × (105 / 365) = 8.92 → 9 nap (felfelé kerekít a Mt.)
        """
        full, pro_rated = calculate_pro_rated_entitlement(
            birth_date=date(1985, 12, 15),
            tax_year=2026,
            employment_start=date(2020, 1, 1),
            employment_end=date(2026, 4, 15),
            children=[date(2015, 5, 1), date(2018, 8, 10)],
        )
        assert full.total_days == 31
        # Időarányos: (105 / 365) × 31 = 8.92 → kerekít 9-re
        # Az implementáció: ceil
        assert 8 <= pro_rated <= 9, f"Pro-rated várt 8-9, kapott {pro_rated}"

    def test_mid_year_start(self):
        """2026.07.01-én lépett be — fél év szabadság"""
        full, pro_rated = calculate_pro_rated_entitlement(
            birth_date=date(1995, 6, 15),
            tax_year=2026,
            employment_start=date(2026, 7, 1),
            employment_end=None,
        )
        assert full.total_days == 22  # ha végig dolgozna
        # 184 nap / 365 × 22 = 11.09 → 11 vagy 12
        assert 11 <= pro_rated <= 12

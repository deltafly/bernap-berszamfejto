"""Bérpótlékok valódi tesztjei — Mt. 140-145. §

A `wage_premiums` modul tényleges API-jával:
  - classify_work_hours(start, end, daily_standard_hours) → list[HourClassification]
  - calculate_premiums(classifications, base_hourly_rate) → list[WagePremium]
  - total_premium_amount(premiums) → Decimal
"""
import pytest
from decimal import Decimal
from datetime import date, datetime, time

from payroll_api.services.wage_premiums import (
    PremiumKind,
    PREMIUM_RATES,
    classify_work_hours,
    calculate_premiums,
    total_premium_amount,
    _is_night_hour,
    HUNGARIAN_HOLIDAYS_2026,
)


# ─── Egységárak ─────────────────────────────────────────────────────

class TestPremiumRates:
    def test_sunday_50_percent(self):
        assert PREMIUM_RATES[PremiumKind.SUNDAY] == Decimal("0.50")

    def test_holiday_100_percent(self):
        assert PREMIUM_RATES[PremiumKind.HOLIDAY] == Decimal("1.00")

    def test_night_15_percent(self):
        assert PREMIUM_RATES[PremiumKind.NIGHT] == Decimal("0.15")

    def test_overtime_weekday_50_percent(self):
        assert PREMIUM_RATES[PremiumKind.OVERTIME_WEEKDAY] == Decimal("0.50")

    def test_overtime_holiday_200_percent(self):
        """Túlóra ünnepnapon: 100% + 100% = 200%"""
        assert PREMIUM_RATES[PremiumKind.OVERTIME_HOLIDAY] == Decimal("2.00")


# ─── Éjszakai óra (22:00-06:00) ─────────────────────────────────────

class TestNightHours:
    def test_2200_is_night(self):
        assert _is_night_hour(datetime(2026, 1, 1, 22, 0)) is True

    def test_0200_is_night(self):
        assert _is_night_hour(datetime(2026, 1, 1, 2, 0)) is True

    def test_0530_is_night(self):
        assert _is_night_hour(datetime(2026, 1, 1, 5, 30)) is True

    def test_0600_is_NOT_night(self):
        assert _is_night_hour(datetime(2026, 1, 1, 6, 0)) is False

    def test_2130_is_NOT_night(self):
        assert _is_night_hour(datetime(2026, 1, 1, 21, 30)) is False


# ─── Magyar 2026-os ünnepnapok ──────────────────────────────────────

class TestHungarianHolidays2026:
    def test_easter_monday_in_set(self):
        assert date(2026, 4, 6) in HUNGARIAN_HOLIDAYS_2026

    def test_christmas_in_set(self):
        assert date(2026, 12, 25) in HUNGARIAN_HOLIDAYS_2026
        assert date(2026, 12, 26) in HUNGARIAN_HOLIDAYS_2026

    def test_august_20_in_set(self):
        assert date(2026, 8, 20) in HUNGARIAN_HOLIDAYS_2026

    def test_total_count(self):
        """13 ünnepnap 2026-ban"""
        assert len(HUNGARIAN_HOLIDAYS_2026) == 13

    def test_normal_workday_NOT_in_set(self):
        assert date(2026, 5, 11) not in HUNGARIAN_HOLIDAYS_2026


# ─── classify_work_hours ─────────────────────────

class TestClassifyWorkHours:
    def test_normal_weekday_no_premium(self):
        """2026-04-13 hétfő, 8-16 óra"""
        start = datetime(2026, 4, 13, 8, 0)
        end = datetime(2026, 4, 13, 16, 0)
        result = classify_work_hours(start, end, Decimal("8"))

        assert len(result) == 8
        for hr in result:
            assert hr.is_sunday is False
            assert hr.is_holiday is False
            assert hr.is_night is False

    def test_sunday_classified(self):
        """Vasárnapi munka"""
        start = datetime(2026, 4, 12, 10, 0)  # vasárnap
        end = datetime(2026, 4, 12, 14, 0)
        result = classify_work_hours(start, end, Decimal("8"))

        assert all(hr.is_sunday for hr in result)

    def test_easter_monday_holiday(self):
        """2026.04.06 húsvét hétfő"""
        start = datetime(2026, 4, 6, 8, 0)
        end = datetime(2026, 4, 6, 16, 0)
        result = classify_work_hours(start, end, Decimal("8"))

        assert all(hr.is_holiday for hr in result)
        assert not any(hr.is_sunday for hr in result)

    def test_night_shift_classified(self):
        """22:00-06:00 éjszakai műszak"""
        start = datetime(2026, 4, 13, 22, 0)
        end = datetime(2026, 4, 14, 6, 0)
        result = classify_work_hours(start, end, Decimal("8"))

        assert all(hr.is_night for hr in result)

    def test_overtime_after_8_hours(self):
        """8 óra után túlóra"""
        start = datetime(2026, 4, 13, 8, 0)
        end = datetime(2026, 4, 13, 18, 0)  # 10 óra
        result = classify_work_hours(start, end, Decimal("8"))

        assert len(result) == 10
        assert all(not hr.is_overtime for hr in result[:8])
        assert all(hr.is_overtime for hr in result[8:])


# ─── calculate_premiums ─────────────────────────
# FONTOS: A `calculate_premiums(hours, monthly_base_wage)` HAVI alapbért vár!
# Az órabért belül számolja: monthly_base_wage / 174 (alapértelmezett munkaórák).

class TestCalculatePremiums:
    def test_sunday_8_hours_50_percent(self):
        """Vasárnap 8 óra, 435 000 Ft havi alapbérrel.

        órabér = 435000 / 174 = 2500 Ft/óra
        pótlék = 8 × 2500 × 0.50 = 10 000 Ft
        """
        start = datetime(2026, 4, 12, 8, 0)
        end = datetime(2026, 4, 12, 16, 0)
        classifications = classify_work_hours(start, end, Decimal("8"))
        # 435000 Ft havi → 2500 Ft/óra
        premiums = calculate_premiums(classifications, Decimal("435000"))
        total = total_premium_amount(premiums)
        assert total == Decimal("10000"), f"Várt 10000, kapott {total}"

    def test_easter_monday_holiday_premium(self):
        """Húsvét hétfő 8 óra, havi 435 000 Ft.

        órabér = 2500, pótlék = 8 × 2500 × 1.0 = 20 000
        """
        start = datetime(2026, 4, 6, 8, 0)
        end = datetime(2026, 4, 6, 16, 0)
        classifications = classify_work_hours(start, end, Decimal("8"))
        premiums = calculate_premiums(classifications, Decimal("435000"))
        total = total_premium_amount(premiums)
        assert total == Decimal("20000"), f"Várt 20000, kapott {total}"

    def test_normal_weekday_no_premium(self):
        """Hétköznap 8 óra: 0 Ft pótlék"""
        start = datetime(2026, 4, 13, 8, 0)
        end = datetime(2026, 4, 13, 16, 0)
        classifications = classify_work_hours(start, end, Decimal("8"))
        premiums = calculate_premiums(classifications, Decimal("435000"))
        total = total_premium_amount(premiums)
        assert total == Decimal("0")

    def test_night_shift_15_percent(self):
        """Éjszakai 8 óra, havi 348 000 Ft.

        órabér = 2000, pótlék = 8 × 2000 × 0.15 = 2400
        """
        start = datetime(2026, 4, 13, 22, 0)
        end = datetime(2026, 4, 14, 6, 0)
        classifications = classify_work_hours(start, end, Decimal("8"))
        premiums = calculate_premiums(classifications, Decimal("348000"))
        total = total_premium_amount(premiums)
        assert total == Decimal("2400"), f"Várt 2400, kapott {total}"

"""Betegszabadság / táppénz kalkulátor (Mt. 126 + Eb. tv. 46 §) tesztek."""
from datetime import date
from decimal import Decimal

from payroll_api.services.sick_pay_engine import (
    SickPayInput,
    SickPayKind,
    calculate_sick_pay,
)


def test_short_sickness_all_employer_paid():
    """5 napos betegség, eddig 0 nap használva → 5 nap mind munkáltatói 70%."""
    inp = SickPayInput(
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 5),
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=1000,
        days_already_used_in_year=0,
    )
    r = calculate_sick_pay(inp)
    assert r.total_days == 5
    assert r.employer_days == 5
    assert r.neak_days == 0
    # 5 × 10 000 × 0.70 = 35 000
    assert r.employer_total_amount == Decimal("35000")


def test_15_days_transition_to_neak_on_day_16():
    """20 napos betegség, eddig 0 használt → 15 nap munkáltatói + 5 nap NEAK."""
    inp = SickPayInput(
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 20),
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=1000,
        days_already_used_in_year=0,
    )
    r = calculate_sick_pay(inp)
    assert r.total_days == 20
    assert r.employer_days == 15
    assert r.neak_days == 5
    # Munkáltatói: 15 × 10000 × 0.70 = 105 000
    assert r.employer_total_amount == Decimal("105000")
    # NEAK: 5 × 10000 × 0.60 = 30 000 (730+ nap biztosítás → 60%)
    assert r.neak_total_amount == Decimal("30000")
    # A 16. napi entry NEAK
    day_16 = r.daily_breakdown[15]
    assert day_16.kind == SickPayKind.NEAK_PAID_60
    assert day_16.is_employer_paid is False


def test_under_730_insurance_neak_50pct():
    """20 napos, <730 nap biztosítás → 16+ napra NEAK 50%-ot fizet."""
    inp = SickPayInput(
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 20),
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=400,   # < 730
        days_already_used_in_year=0,
    )
    r = calculate_sick_pay(inp)
    # NEAK: 5 × 10000 × 0.50 = 25 000
    assert r.neak_total_amount == Decimal("25000")
    day_16 = r.daily_breakdown[15]
    assert day_16.kind == SickPayKind.NEAK_PAID_50_SHORT_INSURANCE


def test_hospital_always_50pct():
    """Kórházi/fekvőbeteg-státuszban a NEAK 50%-ot fizet (akkor is, ha 730+ nap)."""
    inp = SickPayInput(
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 25),
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=1500,  # 730+
        is_hospital=True,
        days_already_used_in_year=0,
    )
    r = calculate_sick_pay(inp)
    # 10 NEAK-nap × 10000 × 0.50 = 50 000
    assert r.neak_total_amount == Decimal("50000")
    day_16 = r.daily_breakdown[15]
    assert day_16.kind == SickPayKind.NEAK_PAID_50_HOSPITAL


def test_yearly_limit_already_exhausted():
    """Az éves 15 napos keret kimerült → minden nap NEAK."""
    inp = SickPayInput(
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 10),
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=1000,
        days_already_used_in_year=15,  # már elhasználva
    )
    r = calculate_sick_pay(inp)
    assert r.employer_days == 0
    assert r.neak_days == 10
    assert any("kimerült" in w for w in r.warnings)


def test_partial_yearly_limit_remaining():
    """Éves keretből még 3 nap van vissza → az első 3 nap munkáltatói, a többi NEAK."""
    inp = SickPayInput(
        start_date=date(2026, 10, 1),
        end_date=date(2026, 10, 10),    # 10 nap
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=1000,
        days_already_used_in_year=12,    # 15 - 12 = 3 nap maradt
    )
    r = calculate_sick_pay(inp)
    assert r.employer_days == 3
    assert r.neak_days == 7


def test_neak_warning_on_t1041_obligation():
    """16+ nap esetén a warning jelzi a T1041-es bejelentés-kötelezettséget."""
    inp = SickPayInput(
        start_date=date(2026, 5, 1),
        end_date=date(2026, 6, 1),
        daily_average_wage=Decimal("10000"),
        continuous_insurance_days=1000,
    )
    r = calculate_sick_pay(inp)
    assert any("T1041" in w for w in r.warnings)


def test_invalid_date_range_returns_warning():
    inp = SickPayInput(
        start_date=date(2026, 5, 10),
        end_date=date(2026, 5, 5),
        daily_average_wage=Decimal("10000"),
    )
    r = calculate_sick_pay(inp)
    assert r.total_days == 0
    assert any("end_date" in w for w in r.warnings)

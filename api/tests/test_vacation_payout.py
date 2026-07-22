"""Szabadságmegváltás (Mt. 125. §) — pure unit tesztek, DB nélkül."""
from decimal import Decimal

from payroll_api.services.vacation_payout import calculate_vacation_payout


def test_basic_payout_full_time():
    """5 nap maradék, 348 000 Ft havi alapbér, 40 óra/hét.
    Napi távolléti díj = 348 000 / 174 × 8 = 16 000 Ft → 5 × 16 000 = 80 000 Ft."""
    r = calculate_vacation_payout(Decimal("5"), Decimal("348000"), Decimal("40"))
    assert r.daily_rate == Decimal("16000")
    assert r.amount == Decimal("80000")
    assert r.remaining_days == Decimal("5")


def test_negative_balance_no_payout():
    """Túlvett szabadság (negatív egyenleg) → nincs megváltás (0)."""
    r = calculate_vacation_payout(Decimal("-3"), Decimal("348000"), Decimal("40"))
    assert r.remaining_days == Decimal("0")
    assert r.amount == Decimal("0")


def test_part_time_pro_rated_daily_rate():
    """Részmunkaidő (20 óra/hét): a napi távolléti díj az időarányos osztóval.
    174 000 / (174×0.5) × (20/5) = 2000 × 4 = 8 000 Ft/nap → 3 nap = 24 000 Ft."""
    r = calculate_vacation_payout(Decimal("3"), Decimal("174000"), Decimal("20"))
    assert r.daily_rate == Decimal("8000")
    assert r.amount == Decimal("24000")


def test_fractional_remaining_days():
    """Tört nap is megváltható (a jogosultság-számítás kerekíthet, de a pure
    függvény Decimal napot is kezel): 2.5 nap × 16 000 = 40 000 Ft."""
    r = calculate_vacation_payout(Decimal("2.5"), Decimal("348000"), Decimal("40"))
    assert r.amount == Decimal("40000")


def test_zero_remaining_is_zero():
    r = calculate_vacation_payout(Decimal("0"), Decimal("348000"), Decimal("40"))
    assert r.amount == Decimal("0")

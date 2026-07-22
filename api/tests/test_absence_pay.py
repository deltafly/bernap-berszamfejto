"""Távolléti díj / fizetett távollét díjazás — Mt. 148-149. §, 126. §."""
from decimal import Decimal

from payroll_api.services.absence_pay import (
    tavolleti_dij_daily,
    paid_absence_amount,
    unpaid_shortfall_days,
)


class TestTavolletiDijDaily:
    def test_full_time_monthly(self):
        """40 órás teljes munkaidő: havi alapbér / 174 × 8."""
        daily = tavolleti_dij_daily(Decimal("520000"), Decimal("40"))
        assert daily == Decimal("520000") / Decimal("174") * Decimal("8")

    def test_part_time_same_daily_fraction(self):
        """Rész-munkaidőnél az osztószám és a napi óra arányosan változik —
        a napi díj a (rész-munkaidős) havi alapbér / 21.75-tel egyenlő."""
        full = tavolleti_dij_daily(Decimal("520000"), Decimal("40"))
        # fele annyi óra + fele annyi bér → ugyanaz a napi-díj/bér arány
        half = tavolleti_dij_daily(Decimal("260000"), Decimal("20"))
        assert half == full / Decimal("2")

    def test_missing_weekly_hours_defaults_40(self):
        assert (tavolleti_dij_daily(Decimal("400000"), Decimal("0"))
                == tavolleti_dij_daily(Decimal("400000"), Decimal("40")))


class TestPaidAbsenceAmount:
    def test_vacation_full_rate(self):
        """5 nap szabadság = 5 × napi (100%) távolléti díj, kerekítve."""
        amount, days = paid_absence_amount(
            {"vacation": 5}, Decimal("520000"), Decimal("40"))
        expected = (Decimal("520000") / Decimal("174") * Decimal("8")
                    * Decimal("5")).quantize(Decimal("1"))
        assert amount == expected
        assert days == 5

    def test_sick_leave_70_percent(self):
        """Betegszabadság a távolléti díj 70%-a (Mt. 126. §)."""
        amount, days = paid_absence_amount(
            {"sick_leave_paid": 10}, Decimal("520000"), Decimal("40"))
        daily = Decimal("520000") / Decimal("174") * Decimal("8")
        expected = (daily * Decimal("0.70") * Decimal("10")).quantize(Decimal("1"))
        assert amount == expected
        assert days == 10

    def test_tappenz_excluded(self):
        """A táppénzt a TB fizeti → nem munkáltatói fizetett távollét."""
        amount, days = paid_absence_amount(
            {"sick_pay": 5, "gyes": 3, "unpaid_leave": 2},
            Decimal("520000"), Decimal("40"))
        assert amount == Decimal("0")
        assert days == 0

    def test_mixed_kinds(self):
        """Szabadság (100%) + betegszabadság (70%) + kizárt táppénz."""
        amount, days = paid_absence_amount(
            {"vacation": 4, "sick_leave_paid": 2, "sick_pay": 5},
            Decimal("520000"), Decimal("40"))
        daily = Decimal("520000") / Decimal("174") * Decimal("8")
        expected = (daily * Decimal("4") + daily * Decimal("0.70") * Decimal("2")
                    ).quantize(Decimal("1"))
        assert amount == expected
        assert days == 6  # csak a fizetett kindek (4 + 2)

    def test_empty(self):
        amount, days = paid_absence_amount({}, Decimal("520000"), Decimal("40"))
        assert amount == Decimal("0")
        assert days == 0


class TestUnpaidShortfallDays:
    def test_vacation_no_shortfall(self):
        """Szabadság 100% → nem csökkenti a worked_days-t."""
        assert unpaid_shortfall_days({"vacation": 5}) == Decimal("0")
        assert unpaid_shortfall_days({"extra_vacation": 3}) == Decimal("0")

    def test_sick_leave_30_percent_shortfall(self):
        """Betegszabadság 70% → 0.3 × napok hiány."""
        assert unpaid_shortfall_days({"sick_leave_paid": 10}) == Decimal("3.0")

    def test_unpaid_full_shortfall(self):
        """Fizetés nélküli / táppénz / GYED (0%) → teljes nap hiány."""
        assert unpaid_shortfall_days(
            {"unpaid_leave": 2, "sick_pay": 3, "gyes": 1}) == Decimal("6")

    def test_mixed(self):
        """4 szabadság (0) + 2 betegszab (0.6) + 3 fizetés nélküli (3) = 3.6."""
        assert unpaid_shortfall_days(
            {"vacation": 4, "sick_leave_paid": 2, "unpaid_leave": 3}) == Decimal("3.6")

    def test_empty(self):
        assert unpaid_shortfall_days({}) == Decimal("0")

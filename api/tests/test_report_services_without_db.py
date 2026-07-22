"""DB-service modulok unit-tesztjei fake AsyncSessionnel."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from payroll_api.services.consolidation.assembly import CompanyKPI, ConsolidationReport
from payroll_api.services.consolidation.generator import generate_consolidation_pdf, render_consolidation_html
from payroll_api.services.pay_run_service import _workdays_in_month
from payroll_api.services.payslips.deduction_register import DeductionGroup, DeductionLine, DeductionRegister
from payroll_api.services.payslips.generator import (
    generate_bank_transfer_pdf,
    generate_cash_payout_pdf,
    generate_deduction_register_pdf,
    generate_nav_payment_pdf,
    generate_payroll_register_pdf,
    generate_settled_employees_pdf,
    render_bank_transfer_html,
    render_cash_payout_html,
    render_deduction_register_html,
    render_nav_payment_html,
    render_payroll_register_html,
    render_settled_employees_html,
)
from payroll_api.services.payslips.ledger_feed import LedgerEntry, LedgerFeed, export_ledger_csv_rlb, export_ledger_xlsx
from payroll_api.services.payslips.nav_payment import NAV_SZHO, NAV_SZJA, NAV_TBJ, NavPaymentLine, NavPaymentSummary, nav_deadline
from payroll_api.services.payslips.payout_lists import BankTransferList, CashPayoutList, PayoutLine, export_bank_transfer_csv
from payroll_api.services.payslips.payroll_register import PayrollRegister, RegisterRow, RegisterTotals
from payroll_api.services.payslips.settled_employees import SettledEmployeeRow, SettledEmployeesList


@pytest.mark.parametrize(
    ("year", "month", "expected"),
    [(2026, 1, 22), (2026, 2, 20), (2026, 3, 22), (2026, 5, 21), (2026, 12, 23)],
)
def test_workdays_in_month_weekdays_only(year: int, month: int, expected: int):
    assert _workdays_in_month(year, month) == expected


@pytest.mark.parametrize(
    ("year", "month", "expected"),
    [(2026, 1, date(2026, 2, 12)), (2026, 11, date(2026, 12, 12)), (2026, 12, date(2027, 1, 12))],
)
def test_nav_deadline_month_rollover(year: int, month: int, expected: date):
    assert nav_deadline(year, month) == expected


def sample_nav_summary() -> NavPaymentSummary:
    return NavPaymentSummary(
        company_name="Egri Csillag Kft.",
        company_tax_number="12345678-1-10",
        period_year=2026,
        period_month=2,
        deadline=date(2026, 3, 12),
        headcount=2,
        lines=[
            NavPaymentLine(NAV_SZJA, Decimal("1000000"), Decimal("15"), Decimal("150000")),
            NavPaymentLine(NAV_TBJ, Decimal("1000000"), Decimal("18.5"), Decimal("185000")),
            NavPaymentLine(NAV_SZHO, Decimal("1000000"), Decimal("13"), Decimal("130000")),
        ],
        total_amount=Decimal("465000"),
        employee_burden=Decimal("335000"),
        employer_burden=Decimal("130000"),
    )


def test_nav_payment_summary_label_and_totals():
    summary = sample_nav_summary()
    assert summary.label_hu == "2026. február"
    assert summary.total_amount == Decimal("465000")
    assert [line.item.code for line in summary.lines] == ["290", "188", "258"]


def test_nav_payment_html_and_pdf():
    summary = sample_nav_summary()
    html = render_nav_payment_html(summary)
    assert "NAV" in html.upper()
    assert "Egri Csillag Kft." in html
    assert generate_nav_payment_pdf(summary).startswith(b"%PDF-1.")


def sample_bank_transfer() -> BankTransferList:
    return BankTransferList(
        company_name="Egri Csillag Kft.",
        company_tax_number="12345678-1-10",
        company_bank_account="11700000-22222222",
        period_year=2026,
        period_month=2,
        payment_date=date(2026, 3, 10),
        lines=[
            PayoutLine("E-001", "Bornemissza Gergely", Decimal("352500"), "11700000-00000000", "2026.02 bér"),
            PayoutLine("E-002", "Cecey Éva", Decimal("332500"), "11700000-11111111", "2026.02 bér"),
        ],
        total_amount=Decimal("685000"),
    )


def sample_cash_payout() -> CashPayoutList:
    return CashPayoutList(
        company_name="Egri Csillag Kft.",
        company_tax_number="12345678-1-10",
        period_year=2026,
        period_month=2,
        payment_date=date(2026, 3, 10),
        lines=[PayoutLine("E-003", "Tinódi Sebestyén", Decimal("250000"))],
        total_amount=Decimal("250000"),
    )


def test_bank_transfer_csv_hungarian_semicolon_format():
    csv_text = export_bank_transfer_csv(sample_bank_transfer())
    assert csv_text.startswith("Sorszám;Bankszámlaszám;Kedvezményezett neve")
    assert "Bornemissza Gergely" in csv_text
    assert "352500" in csv_text
    assert "\r\n" in csv_text


def test_bank_transfer_html_and_pdf():
    transfer = sample_bank_transfer()
    html = render_bank_transfer_html(transfer)
    assert "Bornemissza Gergely" in html
    assert generate_bank_transfer_pdf(transfer).startswith(b"%PDF-1.")


def test_cash_payout_html_and_pdf():
    payout = sample_cash_payout()
    html = render_cash_payout_html(payout)
    assert "Tinódi Sebestyén" in html
    assert generate_cash_payout_pdf(payout).startswith(b"%PDF-1.")


def sample_payroll_register() -> PayrollRegister:
    rows = [
        RegisterRow(
            personnel_number="E-001",
            full_name="Bornemissza Gergely",
            employment_kind="főállás",
            gross_total=Decimal("500000"),
            family_allowance_used=Decimal("133330"),
            other_credits=Decimal("0"),
            tax_base=Decimal("366670"),
            szja=Decimal("55000"),
            tbj_total=Decimal("92500"),
            other_deductions=Decimal("0"),
            net_payable=Decimal("352500"),
            szocho=Decimal("65000"),
        )
    ]
    return PayrollRegister(
        "Egri Csillag Kft.", "12345678-1-10", 2026, 2, rows,
        RegisterTotals(
            gross_total=Decimal("500000"), family_allowance_used=Decimal("133330"), tax_base=Decimal("366670"),
            szja=Decimal("55000"), tbj_total=Decimal("92500"), net_payable=Decimal("352500"),
            szocho=Decimal("65000"), headcount=1,
        ),
        date(2026, 5, 10),
    )


def test_payroll_register_label_html_pdf():
    register = sample_payroll_register()
    assert register.label_hu == "2026. február"
    assert "Bornemissza Gergely" in render_payroll_register_html(register)
    assert generate_payroll_register_pdf(register).startswith(b"%PDF-1.")


def sample_deduction_register() -> DeductionRegister:
    line = DeductionLine(
        employee_personnel_number="E-001",
        employee_full_name="Bornemissza Gergely",
        deduction_code="LETILT",
        deduction_name="NAV-tartozás letiltás",
        amount=Decimal("50000"),
        target_account="10032000-00000000",
        transfer_note="határozat 123",
        priority=10,
        previous_amount_ytd=Decimal("0"),
    )
    group = DeductionGroup("LETILT", "NAV-tartozás letiltás", "10032000-00000000", 1, Decimal("50000"))
    return DeductionRegister("Egri Csillag Kft.", "12345678-1-10", 2026, 2, date(2026, 5, 10), [line], [group], Decimal("50000"))


def test_deduction_register_html_pdf_and_group_total():
    register = sample_deduction_register()
    assert register.label_hu == "2026. február"
    assert register.groups[0].total_amount == Decimal("50000")
    assert "NAV-tartozás" in render_deduction_register_html(register)
    assert generate_deduction_register_pdf(register).startswith(b"%PDF-1.")


def sample_settled_list() -> SettledEmployeesList:
    rows = [
        SettledEmployeeRow("E-001", "Bornemissza Gergely", "1234567890", "123456789", "főállás", date(2026, 1, 1), "banki", Decimal("500000"), Decimal("366670"), Decimal("55000"), Decimal("352500")),
        SettledEmployeeRow("E-002", "Cecey Éva", "2234567890", "223456789", "főállás", date(2026, 1, 1), "készpénz", Decimal("400000"), Decimal("400000"), Decimal("60000"), Decimal("266000")),
    ]
    return SettledEmployeesList("Egri Csillag Kft.", "12345678-1-10", 2026, 2, date(2026, 5, 10), rows, 2, Decimal("900000"), Decimal("618500"), 1, 1, 0)


def test_settled_employees_label_counts_html_pdf():
    settled = sample_settled_list()
    assert settled.label_hu == "2026. február"
    assert settled.headcount == 2
    assert settled.bank_transfer_count == 1
    assert "Cecey Éva" in render_settled_employees_html(settled)
    assert generate_settled_employees_pdf(settled).startswith(b"%PDF-1.")


def sample_ledger_feed() -> LedgerFeed:
    entries = [
        LedgerEntry("541", "Bérköltség", "471", "Bértartozás", Decimal("500000"), "2026.02 Bornemissza Gergely"),
        LedgerEntry("562", "SZHO", "467", "SZHO-tartozás", Decimal("65000"), "2026.02 SZHO"),
    ]
    return LedgerFeed("Egri Csillag Kft.", "12345678-1-10", 2026, 2, date(2026, 5, 10), entries, Decimal("565000"), Decimal("565000"), 1)


def test_ledger_feed_label_balance_and_csv():
    feed = sample_ledger_feed()
    assert feed.label_hu == "2026. február"
    assert feed.is_balanced is True
    csv_text = export_ledger_csv_rlb(feed)
    assert csv_text.startswith("Sorszám;Dátum;T-számla;K-számla")
    assert "BER-202602" in csv_text
    assert "Bornemissza Gergely" in csv_text


def test_ledger_xlsx_has_zip_header():
    xlsx = export_ledger_xlsx(sample_ledger_feed())
    assert xlsx.startswith(b"PK")
    assert len(xlsx) > 4_000


def test_company_kpi_properties_growth_and_average():
    kpi = CompanyKPI(
        company_id=uuid4(),
        company_name="Egri Csillag Kft.",
        company_tax_number="12345678-1-10",
        employee_count=2,
        total_gross=Decimal("1000000"),
        total_net=Decimal("665000"),
        total_szja=Decimal("150000"),
        total_tbj=Decimal("185000"),
        total_szocho=Decimal("130000"),
        prev_total_gross=Decimal("800000"),
        prev_employee_count=2,
    )
    assert kpi.total_nav_payment == Decimal("465000")
    assert kpi.gross_growth_pct == Decimal("25.0")
    assert kpi.avg_gross_per_employee == Decimal("500000")


def test_company_kpi_zero_employee_average_zero():
    kpi = CompanyKPI(uuid4(), "Üres Kft.", "", 0, Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"))
    assert kpi.avg_gross_per_employee == Decimal("0")
    assert kpi.gross_growth_pct is None


def sample_consolidation_report() -> ConsolidationReport:
    company = CompanyKPI(
        uuid4(), "Egri Csillag Kft.", "12345678-1-10", 2,
        Decimal("1000000"), Decimal("665000"), Decimal("150000"), Decimal("185000"), Decimal("130000"),
    )
    return ConsolidationReport(uuid4(), "Demo Tenant", 2026, 2, date(2026, 5, 10), [company])


def test_consolidation_report_totals_html_pdf():
    report = sample_consolidation_report()
    assert report.label_hu == "2026. február"
    assert report.total_companies == 1
    assert report.total_employees == 2
    assert report.grand_total_gross == Decimal("1000000")
    assert report.grand_total_net == Decimal("665000")
    assert report.grand_total_nav == Decimal("465000")
    html = render_consolidation_html(report)
    assert "Demo Tenant" in html
    assert "Egri Csillag Kft." in html
    assert generate_consolidation_pdf(report).startswith(b"%PDF-1.")

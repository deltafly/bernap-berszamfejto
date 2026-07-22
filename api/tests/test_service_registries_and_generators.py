"""Unit-tesztek a PDF/HTML-generátorokra, dokumentum-regiszterre és pure segédekre."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from payroll_api.services.documents.assembly import (
    CompanyInfo,
    DocumentContext,
    EmployeeInfo,
    EmploymentInfo,
    PayHistoryItem,
    _format_address,
    _hu_month,
    _net_from_calc,
)
from payroll_api.services.documents.generator import (
    _format_money_hu as document_money,
    _format_taj as document_taj,
    generate_document_pdf,
    render_document_html,
)
from payroll_api.services.documents.registry import (
    DOCUMENT_REGISTRY,
    DocumentNotFound,
    lookup_document,
)
from payroll_api.services.payslips.generator import (
    _format_money_hu as payslip_money,
    _format_taj as payslip_taj,
    generate_payslip_pdf,
    render_payslip_html,
)
from payroll_api.services.payslips.model import (
    CreditItem,
    Deduction,
    Employee,
    Employer,
    Payslip,
    Period,
    WageItem,
)
from payroll_api.services.timesheet.generator import (
    _format_hours,
    _format_time,
    generate_timesheet_pdf,
    render_timesheet_html,
)
from payroll_api.services.timesheet.timesheet_assembly import (
    DayCategory,
    TimesheetDay,
    TimesheetEmployee,
    TimesheetReport,
)


def sample_document_context(code: str = "munkaszerzodes") -> DocumentContext:
    extras = {
        "purpose": "banki hitel",
        "requested_amount": Decimal("100000"),
        "requested_amount_in_words": "százezer forint",
        "repayment_schedule": "4 havi részlet",
        "termination_date": date(2026, 5, 31),
        "last_work_day": date(2026, 5, 29),
        "notice_period_days": 30,
        "reason": "munkaszervezési ok",
        "exam_type": "előzetes",
        "trainer_name": "Nagy Péter",
        "training_type": "éves oktatás",
        "training_duration_minutes": 60,
        "additional_topics": "tűzvédelmi alapok",
        "collective_agreement_version": "2026/1",
        "collective_agreement_date": date(2026, 1, 1),
        "absent_days": "2026. május 4-5.",
        "detailed_reasoning": "nem jelent meg",
        "probation_end_date": date(2026, 6, 30),
        "decision": "alkalmas",
        "detailed_evaluation": "megfelelt",
        "supervisor_name": "Kovács Béla",
        "risk_factors": "képernyős munkavégzés",
        "next_training_due": date(2027, 1, 1),
        "start_date": date(2026, 6, 1),
        "end_date": date(2026, 6, 7),
        "entitled_days": 5,
        "used_days": 2,
        "requested_days": 3,
        "leave_type": "szabadság",
        "response_deadline_days": 5,
        "marriage_date": date(2026, 1, 20),
        "spouse_name": "Dobó Kata",
        "spouse_tax_id": "1234567890",
        "age_25_birthday": date(2026, 9, 1),
        "age_in_year": 24,
        "children": [],
        "children_count": 2,
        "benefit_until_date": date(2026, 12, 31),
        "benefit_end_date": date(2026, 12, 31),
        "share_mode": "egyedül",
        "self_share_percent": 100,
        "total_credits": Decimal("133330"),
        "partial_benefit": False,
        "partial_benefit_amount": Decimal("0"),
        "termination_kind": "közös megegyezés",
        "termination_reason": "közös akarat",
        "severance_amount": Decimal("0"),
        "notice_period_paid": True,
        "partial_release": False,
        "release_days": 0,
        "release_start": date(2026, 5, 1),
        "release_end": date(2026, 5, 31),
        "work_description": "adminisztráció",
        "contact_phone": "+3612345678",
        "criteria": "munkakör megfelelés",
        "declaration_reason": "munkakör miatt",
    }
    return DocumentContext(
        document_type=lookup_document(code),
        issue_date=date(2026, 5, 10),
        issue_place="Eger",
        company=CompanyInfo(
            name="Egri Csillag Kft.",
            tax_number="12345678-1-10",
            company_registration_number="10-09-123456",
            address="3300 Eger Vár utca 1.",
            representative_name="Dobó István",
            representative_title="ügyvezető",
            contact_email="hr@example.hu",
            contact_phone="+3612345678",
        ),
        employee=EmployeeInfo(
            full_name="Bornemissza Gergely",
            last_name="Bornemissza",
            first_name="Gergely",
            birth_name="Bornemissza Gergely",
            birth_place="Eger",
            birth_date=date(1990, 1, 2),
            mother_name="Cecey Éva",
            tax_id="1234567890",
            taj="123456789",
            address="3300 Eger Kossuth utca 2.",
            nationality="magyar",
            personnel_number="E-001",
        ),
        employment=EmploymentInfo(
            kind="munkaviszony (főállás)",
            feor_code="2511",
            job_title="bérszámfejtő",
            weekly_hours=Decimal("40"),
            start_date=date(2026, 1, 1),
            end_date=None,
            workplace="3300 Eger Iroda utca 3.",
            agreed_wage=Decimal("500000"),
            income_type="havi bér",
            payment_method="banki átutalás",
            bank_account_number="11700000-00000000",
            is_indefinite=True,
            probation_period_months=3,
        ),
        pay_history=[
            PayHistoryItem(2026, 1, Decimal("500000"), Decimal("332500"), "2026. január"),
            PayHistoryItem(2026, 2, Decimal("520000"), Decimal("345800"), "2026. február"),
        ],
        extras=extras,
    )


def sample_payslip() -> Payslip:
    return Payslip(
        employer=Employer("Egri Csillag Kft.", "3300 Eger Vár utca 1.", "12345678-1-10"),
        employee=Employee(
            full_name="Bornemissza Gergely",
            personnel_number="E-001",
            tax_id="1234567890",
            taj="123456789",
            birth_date=date(1990, 1, 2),
            employment_kind="Munkaviszony (főállás)",
            employment_start=date(2026, 1, 1),
        ),
        period=Period(2026, 2, working_days_in_month=20, actual_working_days=20, actual_hours=Decimal("160")),
        wage_items=[WageItem(code="ALAP", name="Alapbér", amount=Decimal("500000"))],
        credits=[CreditItem("Családi kedvezmény", Decimal("133330"), Decimal("133330"))],
        deductions=[
            Deduction("SZJA", "Személyi jövedelemadó", Decimal("0.15"), Decimal("366670"), Decimal("55000")),
            Deduction("TBJ", "TB-járulék", Decimal("0.185"), Decimal("500000"), Decimal("92500")),
        ],
        other_deductions=[],
        gross_total=Decimal("500000"),
        tax_base=Decimal("366670"),
        contribution_base=Decimal("500000"),
        szja=Decimal("55000"),
        tbj=Decimal("92500"),
        szocho=Decimal("65000"),
        net_payable=Decimal("352500"),
        payment_date=date(2026, 3, 10),
    )


def sample_timesheet_report() -> TimesheetReport:
    emp_id = uuid4()
    days = [
        TimesheetDay(date(2026, 2, 2), "H", DayCategory.WORKED, datetime(2026, 2, 2, 8), datetime(2026, 2, 2, 16, 30), Decimal("8")),
        TimesheetDay(date(2026, 2, 3), "K", DayCategory.VACATION, note="Éves szabadság"),
        TimesheetDay(date(2026, 2, 7), "Szo", DayCategory.REST_DAY),
    ]
    employee = TimesheetEmployee(
        employee_id=emp_id,
        full_name="Bornemissza Gergely",
        personnel_number="E-001",
        job_title="bérszámfejtő",
        weekly_hours=Decimal("40"),
        daily_hours=Decimal("8"),
        days=days,
        days_worked=1,
        days_vacation=1,
        days_rest=1,
        total_worked_hours=Decimal("8"),
    )
    return TimesheetReport(
        company_name="Egri Csillag Kft.",
        company_tax_number="12345678-1-10",
        company_address="3300 Eger Vár utca 1.",
        company_representative="Dobó István (ügyvezető)",
        period_year=2026,
        period_month=2,
        generated_at=date(2026, 5, 10),
        employees=[employee],
    )


@pytest.mark.parametrize("code", list(DOCUMENT_REGISTRY.keys()))
def test_document_registry_lookup_all_codes(code: str):
    info = lookup_document(code)
    assert info.code == code
    assert info.filename_prefix == code.replace("-", "_")
    assert info.label_hu


def test_document_registry_unknown_code_raises():
    with pytest.raises(DocumentNotFound):
        lookup_document("nincs-ilyen-sablon")


@pytest.mark.parametrize("info", list(DOCUMENT_REGISTRY.values()), ids=lambda x: x.code)
def test_document_templates_exist_and_are_not_empty(info):
    path = Path("src/payroll_api/services/documents/templates") / info.template_file
    assert path.exists(), f"Hiányzó HR-template: {info.template_file}"
    text = path.read_text(encoding="utf-8").strip()
    assert len(text) > 200, f"Üres vagy túl rövid HR-template: {info.template_file}"
    assert "{{" in text or "{%" in text


@pytest.mark.parametrize("code", list(DOCUMENT_REGISTRY.keys()))
def test_each_document_template_renders_with_hungarian_data(code: str):
    html = render_document_html(sample_document_context(code))
    assert "Bornemissza Gergely" in html
    assert "Egri Csillag Kft." in html
    assert "2026" in html


def test_generate_one_document_pdf_starts_with_pdf_header():
    pdf = generate_document_pdf(sample_document_context("munkaszerzodes"))
    assert pdf.startswith(b"%PDF-1.")
    assert len(pdf) > 10_000


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("123456789", "123 456 789"), ("123-456-789", "123 456 789"), ("", ""), ("12", "12")],
)
def test_taj_formatters(raw: str, expected: str):
    assert payslip_taj(raw) == expected
    assert document_taj(raw) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(Decimal("1234567"), "1 234 567"), (Decimal("0"), "0"), ("abc", "abc")],
)
def test_money_formatters_hu(value, expected: str):
    assert payslip_money(value) == expected
    assert document_money(value) == expected


def test_payslip_html_contains_core_sections():
    html = render_payslip_html(sample_payslip())
    assert "BÉRLAP" in html.upper()
    assert "Bornemissza Gergely" in html
    assert "Alapbér" in html
    assert "352 500" in html


def test_generate_payslip_pdf_starts_with_pdf_header():
    pdf = generate_payslip_pdf(sample_payslip())
    assert pdf.startswith(b"%PDF-1.")
    assert len(pdf) > 10_000


@pytest.mark.parametrize("month,label", [(1, "2026. január"), (2, "2026. február"), (12, "2026. december")])
def test_hu_month(month: int, label: str):
    assert _hu_month(2026, month) == label


def test_document_context_pay_history_totals_and_average():
    ctx = sample_document_context()
    assert ctx.issue_date_hu == "2026. május 10."
    assert ctx.total_pay_history_gross == Decimal("1020000")
    assert ctx.total_pay_history_net == Decimal("678300")
    assert ctx.avg_monthly_net == Decimal("339150")


def test_document_context_empty_pay_history_average_zero():
    ctx = sample_document_context()
    ctx.pay_history.clear()
    assert ctx.avg_monthly_net == Decimal("0")


def test_document_net_from_calc_with_family_credit():
    net = _net_from_calc(
        Decimal("500000"), Decimal("500000"), Decimal("133330"), Decimal("0"),
        Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
    )
    # SZJA: (500000 - 133330) * 15% = 55 000, TBJ = 92 500
    assert net == Decimal("352500")


@pytest.mark.parametrize(
    ("zip_code", "city", "street", "expected"),
    [
        ("3300", "Eger", "Vár utca 1.", "3300 Eger Vár utca 1."),
        (None, "Eger", None, "Eger"),
        (None, None, None, None),
    ],
)
def test_format_address(zip_code, city, street, expected):
    assert _format_address(zip_code, city, street) == expected


def test_timesheet_report_label_and_html():
    report = sample_timesheet_report()
    assert report.label_hu == "2026. február"
    html = render_timesheet_html(report)
    assert "JELENLÉTI" in html.upper()
    assert "Bornemissza Gergely" in html
    assert "Éves szabadság" in html


def test_generate_timesheet_pdf_starts_with_pdf_header():
    pdf = generate_timesheet_pdf(sample_timesheet_report())
    assert pdf.startswith(b"%PDF-1.")
    assert len(pdf) > 10_000


@pytest.mark.parametrize(
    ("dt", "expected"),
    [(datetime(2026, 2, 2, 8, 5), "08:05"), (None, "—")],
)
def test_format_time(dt, expected):
    assert _format_time(dt) == expected


@pytest.mark.parametrize(
    ("hours", "expected"),
    [(Decimal("8"), "8,00"), (Decimal("7.5"), "7,50"), (Decimal("0"), "—"), (None, "—")],
)
def test_format_hours(hours, expected):
    assert _format_hours(hours) == expected


@pytest.mark.parametrize(
    ("category", "label"),
    [
        (DayCategory.WORKED, "D"),
        (DayCategory.VACATION, "SZ"),
        (DayCategory.SICK_BENEFIT, "T"),
        (DayCategory.UNAUTHORIZED, "IT"),
        (DayCategory.REST_DAY, "PI"),
        (DayCategory.INCOMPLETE, "?"),
    ],
)
def test_day_category_values(category, label):
    assert category.value == label

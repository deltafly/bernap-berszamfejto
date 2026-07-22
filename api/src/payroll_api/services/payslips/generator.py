"""Bérlap PDF generálás.

Stratégia:
  - Jinja2 sablon (HTML+CSS) WeasyPrint render-rel → A/4 PDF
  - A magyar bérlap-konvenciónak megfelelően: cég-fejléc, dolgozó-adatok,
    jövedelem-tételek, kedvezmények, adók/járulékok, nettó-doboz, aláírások
  - Magyar ezres-szeparátor (szóköz), Ft pénznem, magyar dátum-formátum

Használat:
    from payroll_api.services.payslips.generator import generate_payslip_pdf
    pdf_bytes = generate_payslip_pdf(payslip)

A `payslip` egy `model.Payslip` példány. A `pay_run_calculation` snapshot-ból
kibontható egy `from_pay_run_calculation()` factory-vel (Phase 6.1-ben).
"""
from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Final

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from .model import Payslip

TEMPLATE_DIR: Final[Path] = Path(__file__).parent / "templates"


def _format_taj(raw: str) -> str:
    """A 9-jegyű TAJ-szám 'XXX XXX XXX' formára: '123 456 789'."""
    if not raw:
        return ""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) != 9:
        return raw
    return f"{digits[:3]} {digits[3:6]} {digits[6:]}"


def _format_money_hu(value) -> str:
    """Magyar számformázás szóközös ezressel: 1234567 → '1 234 567'."""
    try:
        return f"{value:,.0f}".replace(",", " ")
    except (ValueError, TypeError):
        return str(value)


def _build_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(["html"]),
    )
    env.filters["money"] = _format_money_hu
    return env


def render_payslip_html(payslip: Payslip) -> str:
    """Render-eli a bérlapot HTML-re. Hasznos web-preview vagy PDF előtt."""
    env = _build_env()
    template = env.get_template("berlap.html")

    # A modell-ben a `taj` raw — itt formattáljuk a sablonnak
    employee_view = payslip.employee
    setattr(employee_view, "taj_formatted", _format_taj(payslip.employee.taj))

    return template.render(
        employer=payslip.employer,
        employee=employee_view,
        period=payslip.period,
        wage_items=payslip.wage_items,
        credits=payslip.credits,
        deductions=payslip.deductions,
        other_deductions=payslip.other_deductions,
        gross_total=payslip.gross_total,
        tax_base=payslip.tax_base,
        contribution_base=payslip.contribution_base,
        szja=payslip.szja,
        tbj=payslip.tbj,
        szocho=payslip.szocho,
        net_payable=payslip.net_payable,
        ytd_gross=payslip.ytd_gross,
        ytd_szja=payslip.ytd_szja,
        ytd_tbj=payslip.ytd_tbj,
        payment_date=payslip.payment_date,
        payroll_clerk_name=payslip.payroll_clerk_name,
        notes=payslip.notes,
        generated_at=datetime.now(),
    )


def generate_payslip_pdf(payslip: Payslip) -> bytes:
    """Generál egy A/4 PDF bérlapot bytes-ban."""
    html = render_payslip_html(payslip)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()


def render_payroll_register_html(register) -> str:
    """Bérjegyzéket render-el HTML-re (preview vagy PDF előtt)."""
    env = _build_env()
    template = env.get_template("payroll_register.html")
    return template.render(register=register)


def generate_payroll_register_pdf(register) -> bytes:
    """Bérjegyzék PDF (A/4 fekvő mátrix) bytes-ban."""
    html = render_payroll_register_html(register)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()


def render_bank_transfer_html(transfer_list) -> str:
    env = _build_env()
    template = env.get_template("bank_transfer.html")
    return template.render(transfer=transfer_list)


def generate_bank_transfer_pdf(transfer_list) -> bytes:
    """Banki átutalási lista PDF (A/4) bytes-ban."""
    html = render_bank_transfer_html(transfer_list)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()


def render_cash_payout_html(payout_list) -> str:
    env = _build_env()
    template = env.get_template("cash_payout.html")
    return template.render(payout=payout_list)


def generate_cash_payout_pdf(payout_list) -> bytes:
    """Készpénzes kifizetési jegyzék PDF (A/4 + aláírás-oszlopok) bytes-ban."""
    html = render_cash_payout_html(payout_list)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()


def render_nav_payment_html(summary) -> str:
    env = _build_env()
    template = env.get_template("nav_payment.html")
    return template.render(summary=summary)


def generate_nav_payment_pdf(summary) -> bytes:
    """NAV adó-átutalási bizonylat PDF (A/4) bytes-ban."""
    html = render_nav_payment_html(summary)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()


def render_deduction_register_html(register) -> str:
    env = _build_env()
    template = env.get_template("deduction_register.html")
    return template.render(register=register)


def generate_deduction_register_pdf(register) -> bytes:
    """Levonási jegyzék PDF (A/4) bytes-ban."""
    html = render_deduction_register_html(register)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()


def render_settled_employees_html(employees_list) -> str:
    env = _build_env()
    template = env.get_template("settled_employees.html")
    return template.render(list=employees_list)


def generate_settled_employees_pdf(employees_list) -> bytes:
    """Számfejtett dolgozók listája PDF (A/4) bytes-ban."""
    html = render_settled_employees_html(employees_list)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()

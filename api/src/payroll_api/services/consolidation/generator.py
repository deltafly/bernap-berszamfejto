"""Cégcsoport-konszolidáció PDF/HTML generátor."""
from __future__ import annotations
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from .assembly import ConsolidationReport


TEMPLATE_DIR = Path(__file__).parent / "templates"


def _money(v) -> str:
    try:
        return f"{v:,.0f}".replace(",", " ")
    except (ValueError, TypeError):
        return str(v)


def render_consolidation_html(report: ConsolidationReport) -> str:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(["html"]),
    )
    env.filters["money"] = _money
    return env.get_template("consolidation.html").render(report=report)


def generate_consolidation_pdf(report: ConsolidationReport) -> bytes:
    html = render_consolidation_html(report)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()

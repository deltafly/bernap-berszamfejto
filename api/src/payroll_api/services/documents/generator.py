"""Dokumentum-render: HTML és PDF generálás."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from .assembly import DocumentContext


TEMPLATE_DIR = Path(__file__).parent / "templates"


def _format_money_hu(value) -> str:
    """Magyar számformázás szóközös ezressel."""
    try:
        return f"{value:,.0f}".replace(",", " ")
    except (ValueError, TypeError):
        return str(value)


def _format_taj(raw: str) -> str:
    if not raw:
        return ""
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if len(digits) != 9:
        return raw
    return f"{digits[:3]} {digits[3:6]} {digits[6:]}"


def _build_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(["html"]),
    )
    env.filters["money"] = _format_money_hu
    env.filters["taj_format"] = _format_taj
    return env


def render_document_html(context: DocumentContext) -> str:
    """Egy `DocumentContext`-et HTML-re render-el a hozzá tartozó template-tel."""
    env = _build_env()
    template = env.get_template(context.document_type.template_file)
    return template.render(ctx=context)


def generate_document_pdf(context: DocumentContext) -> bytes:
    """A teljes PDF-et generálja egy `DocumentContext`-ből."""
    html = render_document_html(context)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()

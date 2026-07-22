"""Jelenléti ív PDF/HTML generátor."""
from __future__ import annotations
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from .timesheet_assembly import TimesheetReport


TEMPLATE_DIR = Path(__file__).parent / "templates"


def _format_time(dt) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%H:%M")


def _format_hours(h) -> str:
    if h is None or h == 0:
        return "—"
    return f"{h:.2f}".replace(".", ",")


def _build_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(["html"]),
    )
    env.filters["fmt_time"] = _format_time
    env.filters["fmt_hours"] = _format_hours
    return env


def render_timesheet_html(report: TimesheetReport) -> str:
    env = _build_env()
    tmpl = env.get_template("timesheet.html")
    return tmpl.render(report=report)


def generate_timesheet_pdf(report: TimesheetReport) -> bytes:
    html = render_timesheet_html(report)
    buf = BytesIO()
    HTML(string=html).write_pdf(buf)
    return buf.getvalue()

"""Cégcsoport-szintű havi konszolidáció."""
from .assembly import (
    assemble_consolidation, CompanyKPI, ConsolidationReport,
    ConsolidationNotFound,
)
from .generator import generate_consolidation_pdf, render_consolidation_html

__all__ = [
    "assemble_consolidation", "CompanyKPI", "ConsolidationReport",
    "ConsolidationNotFound",
    "generate_consolidation_pdf", "render_consolidation_html",
]

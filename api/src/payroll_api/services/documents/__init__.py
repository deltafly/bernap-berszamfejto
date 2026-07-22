"""Generic dokumentum-engine: belépő/kilépő/jogi dokumentumok generálása.

Architektúra:
  - `DocumentContext` dataclass: minden lehetséges adat (employee, employment,
    company, pay_run-history, extra-mezők).
  - `assemble_document_context(session, doc_type, employee_id, ...)` — DB-olvasó
  - `DOCUMENT_REGISTRY`: doc_type → (template fájl, embedded sablon-paraméterek)
  - `generate_document_pdf(context, doc_type)` — Jinja2 + WeasyPrint render

Új dokumentumtípus felvétele: 
  1. Új HTML template a `templates/documents/`-ben
  2. Új sor a DOCUMENT_REGISTRY-ben
  3. Az assembly automatikusan kezeli, ha az új template a meglévő mezőkből épül.
"""
from .registry import (
    DOCUMENT_REGISTRY, DocumentTypeInfo, DocumentNotFound,
)
from .assembly import (
    DocumentContext, CompanyInfo, EmployeeInfo, EmploymentInfo,
    PayHistoryItem, assemble_document_context,
)
from .generator import (
    render_document_html, generate_document_pdf,
)

__all__ = [
    "DOCUMENT_REGISTRY", "DocumentTypeInfo", "DocumentNotFound",
    "DocumentContext", "CompanyInfo", "EmployeeInfo", "EmploymentInfo",
    "PayHistoryItem", "assemble_document_context",
    "render_document_html", "generate_document_pdf",
]

"""HR-dokumentumok REST API.

  GET  /v1/documents/types          → elérhető dokumentum-típusok listája
  POST /v1/documents/{doc_code}     → adott típusú PDF generálása
"""
from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_current_user, get_db_with_rls
from payroll_api.services.documents import (
    DOCUMENT_REGISTRY, DocumentNotFound,
    assemble_document_context, generate_document_pdf,
)
from payroll_api.services.documents.registry import lookup_document

router = APIRouter(prefix="/v1/documents", tags=["documents"])


class DocumentTypeView(BaseModel):
    code: str
    label_hu: str
    description: str
    requires_employment: bool
    needs_pay_history: int


class GenerateDocumentRequest(BaseModel):
    employee_id: UUID
    employment_id: Optional[UUID] = None
    issue_date: Optional[date] = None
    issue_place: str = Field("Budapest", max_length=100)
    purpose: Optional[str] = Field(None, max_length=500,
                                    description="Az igazolás célja (banki hitel, vízum, stb.)")


@router.get("/types", response_model=list[DocumentTypeView])
async def list_document_types(
    user = Depends(get_current_user),
):
    """Az összes regisztrált dokumentum-típus."""
    return [
        DocumentTypeView(
            code=info.code,
            label_hu=info.label_hu,
            description=info.description,
            requires_employment=info.requires_employment,
            needs_pay_history=info.needs_pay_history,
        )
        for info in DOCUMENT_REGISTRY.values()
    ]


@router.post("/{doc_code}.pdf")
async def generate_document(
    doc_code: str,
    payload: GenerateDocumentRequest,
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
):
    """Adott típusú dokumentum-PDF generálása.

    A `doc_code` URL-paraméter a `DOCUMENT_REGISTRY` egy kulcsa.
    A payload tartalmazza az employee-t és opcionálisan a célt (purpose).
    """
    try:
        doc_info = lookup_document(doc_code)
    except DocumentNotFound as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(e))

    extras = {}
    if payload.purpose:
        extras["purpose"] = payload.purpose

    try:
        ctx = await assemble_document_context(
            session=session,
            document_type=doc_info,
            employee_id=payload.employee_id,
            employment_id=payload.employment_id,
            issue_date=payload.issue_date,
            issue_place=payload.issue_place,
            extras=extras,
        )
    except DocumentNotFound as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(e))

    pdf = generate_document_pdf(ctx)

    issue_date = ctx.issue_date.strftime("%Y%m%d")
    employee_id = ctx.employee.personnel_number or "emp"
    filename = f"{doc_info.filename_prefix}_{employee_id}_{issue_date}.pdf"

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )

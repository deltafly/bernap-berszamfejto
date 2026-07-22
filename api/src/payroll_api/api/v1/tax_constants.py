"""Tax-constants REST API — rendszer-default + tenant-szintű felülírások.

Felelősség-megosztási elv: a rendszer hivatalos defaultokat ad, a tenant
felhasználói felülírhatják ezeket (kötelező indoklással, auditálva). A
bérszámfejtő motor a felülírt értéket használja, ha létezik; egyébként a
rendszer-default-ot.

Endpoint-ok:
  GET    /v1/tax-constants/{year}/{month} — összes hatályos érték listája
                                            override-státusszal
  PUT    /v1/tax-constants/{kind}         — új felülírás (kötelező indok)
  DELETE /v1/tax-constants/{kind}         — reset-to-default (soft-delete,
                                            kötelező clear-indok)
  GET    /v1/tax-constants/audit          — audit-log
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.services.tax_constants_service import (
    clear_override,
    create_override,
    list_audit_log,
    list_constants_for_tenant,
)

router = APIRouter(prefix="/v1/tax-constants", tags=["tax-constants"])


class TaxConstantResponse(BaseModel):
    kind: str
    valid_from: date
    valid_to: Optional[date]
    system_default_value: Decimal
    effective_value: Decimal
    is_overridden: bool
    override_id: Optional[UUID] = None
    override_reason: Optional[str] = None
    override_created_by_email: Optional[str] = None
    override_created_at: Optional[datetime] = None


class CreateOverrideRequest(BaseModel):
    kind: str = Field(..., min_length=1, max_length=80)
    valid_from: date
    valid_to: Optional[date] = None
    value_numeric: Decimal
    reason: str = Field(..., min_length=10,
                        description=("A felülírás indoka. Legalább 10 karakter. "
                                     "Auditálva — a felelősség-megosztás miatt kötelező."))


class CreateOverrideResponse(BaseModel):
    id: UUID
    kind: str
    valid_from: date
    value_numeric: Decimal
    reason: str
    created_at: datetime


class ClearOverrideRequest(BaseModel):
    kind: str = Field(..., min_length=1, max_length=80)
    valid_from: date
    cleared_reason: str = Field(..., min_length=10,
                                description="A reset-to-default indoka. Auditálva.")


class AuditEntryResponse(BaseModel):
    id: UUID
    kind: str
    valid_from: date
    value_numeric: Decimal
    reason: str
    created_by_email: str
    created_at: datetime
    cleared_at: Optional[datetime] = None
    cleared_by_email: Optional[str] = None
    cleared_reason: Optional[str] = None


@router.get("/{year}/{month}", response_model=list[TaxConstantResponse])
async def list_constants(
    year: int,
    month: int,
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant", "hr_manager"))],
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
):
    """Hatályos tax-constants a megadott hónapra a bejelentkezett tenant-en."""
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail=f"Érvénytelen hónap: {month}")
    as_of = date(year, month, 1)
    views = await list_constants_for_tenant(
        db, tenant_id=user.tid, as_of=as_of,
    )
    return [
        TaxConstantResponse(
            kind=v.kind,
            valid_from=v.valid_from,
            valid_to=v.valid_to,
            system_default_value=v.system_default_value,
            effective_value=v.effective_value,
            is_overridden=v.is_overridden,
            override_id=v.override_id,
            override_reason=v.override_reason,
            override_created_by_email=v.override_created_by_email,
            override_created_at=v.override_created_at,
        ) for v in views
    ]


@router.put("", response_model=CreateOverrideResponse,
            status_code=status.HTTP_201_CREATED)
async def put_override(
    body: CreateOverrideRequest,
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant"))],
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
):
    """Új felülírás vagy meglévő frissítése. **Indoklás (`reason`) kötelező.**

    Az override audit-naplózott — a hívó felhasználó ID-ja, időpontja és
    indoklása permanensen mentődik. A felülírt érték helyességéért
    a hívó felhasználó vállal felelősséget.
    """
    try:
        override_id = await create_override(
            db,
            tenant_id=user.tid,
            kind=body.kind,
            valid_from=body.valid_from,
            valid_to=body.valid_to,
            value_numeric=body.value_numeric,
            reason=body.reason,
            created_by=user.sub,
        )
        await db.commit()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return CreateOverrideResponse(
        id=override_id,
        kind=body.kind,
        valid_from=body.valid_from,
        value_numeric=body.value_numeric,
        reason=body.reason,
        created_at=datetime.now(),
    )


@router.delete("")
async def delete_override(
    body: ClearOverrideRequest,
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant"))],
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
):
    """Reset-to-default: a megadott override-ot soft-delete-eli (cleared_at).

    Az audit-trail megőrzve. A loader ettől a pillanattól a rendszer-default-ot
    fogja használni. **`cleared_reason` kötelező.**
    """
    try:
        deleted = await clear_override(
            db,
            tenant_id=user.tid,
            kind=body.kind,
            valid_from=body.valid_from,
            cleared_by=user.sub,
            cleared_reason=body.cleared_reason,
        )
        await db.commit()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Nem található aktív override: kind={body.kind}, valid_from={body.valid_from}",
        )
    return {"ok": True, "cleared": True}


@router.get("/audit", response_model=list[AuditEntryResponse])
async def get_audit_log(
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant"))],
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    kind: Optional[str] = None,
    limit: int = 100,
):
    """A tenant összes felülírás-eseménye (aktív + clear-elt, audit-trail)."""
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=400, detail="limit: 1..1000")
    entries = await list_audit_log(db, user.tid, kind=kind, limit=limit)
    return [
        AuditEntryResponse(
            id=e.id,
            kind=e.kind,
            valid_from=e.valid_from,
            value_numeric=e.value_numeric,
            reason=e.reason,
            created_by_email=e.created_by_email,
            created_at=e.created_at,
            cleared_at=e.cleared_at,
            cleared_by_email=e.cleared_by_email,
            cleared_reason=e.cleared_reason,
        ) for e in entries
    ]

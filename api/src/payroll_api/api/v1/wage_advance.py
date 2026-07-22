"""Bérelőleg endpoint-ok."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload

router = APIRouter(prefix="/v1/wage-advance", tags=["wage-advance"])


class WageAdvanceOut(BaseModel):
    id: UUID
    employee_id: UUID
    employee_name: str
    advance_amount: float
    purpose: str | None = None
    request_date: str
    status: str
    installment_count: int
    monthly_installment: float
    total_repaid: float
    remaining_balance: float


@router.get("")
async def list_advances(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    rows = await db.execute(text("""
        SELECT a.id, a.employee_id, a.advance_amount, a.purpose, a.request_date,
               a.status, a.installment_count, a.monthly_installment,
               a.total_repaid, a.remaining_balance,
               (e.last_name || ' ' || e.first_name) AS employee_name
          FROM wage_advance a
          JOIN employee e ON e.id = a.employee_id
         ORDER BY a.request_date DESC
    """))
    items = []
    for r in rows.mappings():
        items.append({
            "id": str(r["id"]),
            "employee_id": str(r["employee_id"]),
            "employee_name": r["employee_name"],
            "advance_amount": float(r["advance_amount"]),
            "purpose": r["purpose"],
            "request_date": r["request_date"].isoformat(),
            "status": r["status"],
            "installment_count": r["installment_count"],
            "monthly_installment": float(r["monthly_installment"]),
            "total_repaid": float(r["total_repaid"]),
            "remaining_balance": float(r["remaining_balance"]),
        })
    return {"items": items}


class WageAdvanceCreate(BaseModel):
    employee_id: UUID
    employment_id: UUID | None = None
    advance_amount: float
    purpose: str | None = None
    installment_count: int
    start_year: int
    start_month: int


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_advance(
    payload: WageAdvanceCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    from decimal import Decimal
    from payroll_api.services.wage_advance import install_advance
    employment_id = payload.employment_id
    if employment_id is None:
        row = await db.execute(text("""
            SELECT id FROM employment
             WHERE employee_id = :eid AND deleted_at IS NULL
               AND (end_date IS NULL OR end_date >= CURRENT_DATE)
             ORDER BY start_date DESC
             LIMIT 1
        """), {"eid": str(payload.employee_id)})
        employment_id = row.scalar_one_or_none()
        if employment_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "A dolgozóhoz nincs aktív jogviszony")
    advance_id = await install_advance(
        session=db, tenant_id=user.tid,
        employee_id=payload.employee_id, employment_id=employment_id,
        advance_amount=Decimal(str(payload.advance_amount)),
        installment_count=payload.installment_count,
        start_year=payload.start_year, start_month=payload.start_month,
        purpose=payload.purpose or "",
    )
    await db.commit()
    return {"id": str(advance_id)}


@router.post("/{advance_id}/approve")
async def approve_advance(
    advance_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    res = await db.execute(text("""
        UPDATE wage_advance
           SET approved_at = now(), approved_by_user_id = CAST(:uid AS uuid), updated_at = now()
         WHERE id = :id AND status = 'pending'
         RETURNING id, status, approved_at
    """), {"id": str(advance_id), "uid": str(user.sub)})
    r = res.mappings().first()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jóváhagyható bérelőleg nem található")
    await db.flush()
    return {"id": str(r["id"]), "status": r["status"], "approved_at": r["approved_at"].isoformat()}


@router.post("/{advance_id}/reject")
async def reject_advance(
    advance_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    res = await db.execute(text("""
        UPDATE wage_advance
           SET status = 'cancelled', remaining_balance = 0, updated_at = now(), notes = COALESCE(notes, '') || '\nElutasítva.'
         WHERE id = :id AND status = 'pending'
         RETURNING id, status
    """), {"id": str(advance_id)})
    r = res.mappings().first()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Elutasítható bérelőleg nem található")
    await db.flush()
    return {"id": str(r["id"]), "status": r["status"]}


@router.post("/{advance_id}/pay-out")
async def pay_out_advance(
    advance_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    res = await db.execute(text("""
        UPDATE wage_advance
           SET status = 'paid_out', paid_out_at = now(), updated_at = now()
         WHERE id = :id AND status = 'pending'
         RETURNING id, status
    """), {"id": str(advance_id)})
    r = res.mappings().first()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kifizethető bérelőleg nem található")
    await db.flush()
    return {"id": str(r["id"]), "status": r["status"]}

"""Cafeteria endpoint-ok."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.services.cafeteria import bootstrap_company_cafeteria

router = APIRouter(prefix="/v1/cafeteria", tags=["cafeteria"])


class CafeteriaElementOut(BaseModel):
    id: UUID
    code: str
    name: str
    tax_category: str
    yearly_limit_amount: float | None = None
    monthly_limit_amount: float | None = None
    legal_reference: str | None = None
    is_active: bool


class CafeteriaElementCreate(BaseModel):
    company_id: UUID
    code: str
    name: str
    tax_category: str
    yearly_limit_amount: float | None = None
    monthly_limit_amount: float | None = None
    yearly_limit_kind: str | None = None
    legal_reference: str | None = None
    notes: str | None = None


class CafeteriaAllocationOut(BaseModel):
    id: UUID
    employee_id: UUID
    employee_name: str
    cafeteria_element_id: UUID
    element_name: str
    tax_year: int
    allocated_amount: float
    used_amount: float
    status: str


@router.get("/elements")
async def list_elements(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    rows = await db.execute(text("""
        SELECT id, code, name, tax_category, yearly_limit_amount, monthly_limit_amount,
               legal_reference, is_active
          FROM cafeteria_element WHERE is_active ORDER BY name
    """))
    items = []
    for r in rows.mappings():
        items.append({
            "id": str(r["id"]),
            "code": r["code"],
            "name": r["name"],
            "tax_category": r["tax_category"],
            "yearly_limit_amount": float(r["yearly_limit_amount"]) if r["yearly_limit_amount"] else None,
            "monthly_limit_amount": float(r["monthly_limit_amount"]) if r["monthly_limit_amount"] else None,
            "legal_reference": r["legal_reference"],
            "is_active": r["is_active"],
        })
    return {"items": items}


@router.get("/allocations")
async def list_allocations(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
    year: int | None = None,
):
    if year is None:
        from datetime import date
        year = date.today().year
    rows = await db.execute(text("""
        SELECT a.id, a.employee_id, a.cafeteria_element_id, a.tax_year,
               a.allocated_amount, a.used_amount, a.status,
               (e.last_name || ' ' || e.first_name) AS employee_name,
               ce.name AS element_name
          FROM cafeteria_allocation a
          JOIN employee e ON e.id = a.employee_id
          JOIN cafeteria_element ce ON ce.id = a.cafeteria_element_id
         WHERE a.tax_year = :y
         ORDER BY e.last_name, e.first_name
    """), {"y": year})
    items = []
    for r in rows.mappings():
        items.append({
            "id": str(r["id"]),
            "employee_id": str(r["employee_id"]),
            "employee_name": r["employee_name"],
            "cafeteria_element_id": str(r["cafeteria_element_id"]),
            "element_name": r["element_name"],
            "tax_year": r["tax_year"],
            "allocated_amount": float(r["allocated_amount"]),
            "used_amount": float(r["used_amount"]),
            "status": r["status"],
        })
    return {"items": items}




class CafeteriaAllocationCreate(BaseModel):
    employee_id: UUID
    cafeteria_element_id: UUID
    tax_year: int
    allocated_amount: float
    notes: str | None = None


class CafeteriaAllocationUpdate(BaseModel):
    employee_id: UUID | None = None
    cafeteria_element_id: UUID | None = None
    tax_year: int | None = None
    allocated_amount: float | None = None
    used_amount: float | None = None
    status: str | None = None
    notes: str | None = None


class BootstrapRequest(BaseModel):
    company_id: UUID


@router.post("/bootstrap", status_code=status.HTTP_201_CREATED)
async def bootstrap_cafeteria(
    payload: BootstrapRequest,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin"))],
):
    n = await bootstrap_company_cafeteria(db, user.tid, payload.company_id)
    await db.commit()
    return {"inserted": n}


@router.post("/elements", status_code=status.HTTP_201_CREATED)
async def create_element(
    payload: CafeteriaElementCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    row = await db.execute(text("""
        INSERT INTO cafeteria_element (
          tenant_id, company_id, code, name, tax_category,
          yearly_limit_amount, monthly_limit_amount, yearly_limit_kind,
          legal_reference, notes, is_active
        ) VALUES (
          CAST(:tid AS uuid), CAST(:cid AS uuid), :code, :name, :tax_category,
          :yearly, :monthly, :limit_kind, :legal_reference, :notes, true
        )
        RETURNING id, code, name, tax_category, yearly_limit_amount, monthly_limit_amount, legal_reference, is_active
    """), {
        "tid": str(user.tid),
        "cid": str(payload.company_id),
        "code": payload.code,
        "name": payload.name,
        "tax_category": payload.tax_category,
        "yearly": payload.yearly_limit_amount,
        "monthly": payload.monthly_limit_amount,
        "limit_kind": payload.yearly_limit_kind,
        "legal_reference": payload.legal_reference,
        "notes": payload.notes,
    })
    await db.flush()
    r = row.mappings().first()
    return {
        "id": str(r["id"]),
        "code": r["code"],
        "name": r["name"],
        "tax_category": r["tax_category"],
        "yearly_limit_amount": float(r["yearly_limit_amount"]) if r["yearly_limit_amount"] is not None else None,
        "monthly_limit_amount": float(r["monthly_limit_amount"]) if r["monthly_limit_amount"] is not None else None,
        "legal_reference": r["legal_reference"],
        "is_active": r["is_active"],
    }




@router.post("/allocations", status_code=status.HTTP_201_CREATED)
async def create_allocation(
    payload: CafeteriaAllocationCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    # Runtime keret-ellenőrzés (Szja tv. 71. § + 593/2022 Korm. rend. — SZÉP-kártya
    # 450 000 Ft/év; Szja tv. 1. mell. 9.7 — otthontámogatás 1.8 M Ft/év)
    from payroll_api.services.cafeteria import check_cafeteria_limits  # lokális import
    limit_check = await check_cafeteria_limits(
        session=db,
        employee_id=payload.employee_id,
        cafeteria_element_id=payload.cafeteria_element_id,
        requested_amount=payload.allocated_amount,
        tax_year=payload.tax_year,
    )
    if not limit_check.allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                limit_check.warning
                or f"A kért összeg meghaladja a cafeteria-keretet "
                   f"({limit_check.excess_amount} Ft többlet). "
                   f"Még felhasználható: {limit_check.available_amount} Ft."
            ),
        )

    row = await db.execute(text("""
        INSERT INTO cafeteria_allocation (
          tenant_id, employee_id, cafeteria_element_id, tax_year,
          allocated_amount, used_amount, status, decision_date, notes
        ) VALUES (
          CAST(:tid AS uuid), CAST(:eid AS uuid), CAST(:ceid AS uuid), :year,
          :amount, 0, 'active', CURRENT_DATE, :notes
        )
        RETURNING id
    """), {
        "tid": str(user.tid),
        "eid": str(payload.employee_id),
        "ceid": str(payload.cafeteria_element_id),
        "year": payload.tax_year,
        "amount": payload.allocated_amount,
        "notes": payload.notes,
    })
    await db.flush()
    return {"id": str(row.scalar())}


@router.patch("/allocations/{allocation_id}")
async def update_allocation(
    allocation_id: UUID,
    payload: CafeteriaAllocationUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    data = payload.model_dump(exclude_unset=True)
    allowed = {
        "employee_id", "cafeteria_element_id", "tax_year",
        "allocated_amount", "used_amount", "status", "notes",
    }
    sets = ", ".join(f"{k} = :{k}" for k in data if k in allowed)
    if sets:
        res = await db.execute(text(f"""
            UPDATE cafeteria_allocation
               SET {sets}, updated_at = now()
             WHERE id = :id
             RETURNING id
        """), {**data, "id": str(allocation_id)})
        if not res.scalar_one_or_none():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Cafeteria-allokáció nem található")
        await db.flush()
    return {"id": str(allocation_id)}


@router.delete("/allocations/{allocation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_allocation(
    allocation_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
) -> None:
    res = await db.execute(text("UPDATE cafeteria_allocation SET status = 'cancelled' WHERE id = :id AND status <> 'cancelled' RETURNING id"), {"id": str(allocation_id)})
    if not res.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cafeteria-allokáció nem található")
    await db.flush()

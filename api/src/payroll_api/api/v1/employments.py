"""Jogviszony-kezelő endpoint-ok (employment).

A béta előtti hiányzó láncszem: eddig csak Employee-create REST volt, de a
pay-run `employment_id`-t vár (api/v1/pay_runs.py). Ezek az endpointok teszik
teljessé a "dolgozó → jogviszony → számfejtés" webes munkafolyamatot.

REST-forma:
  POST   /v1/employees/{employee_id}/employments   — jogviszony felvétele
  GET    /v1/employees/{employee_id}/employments   — egy dolgozó jogviszonyai
  GET    /v1/employments/{employment_id}           — egy jogviszony
  PATCH  /v1/employments/{employment_id}           — módosítás
  DELETE /v1/employments/{employment_id}           — soft delete
"""
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.db.models import Employee, Employment
from payroll_api.schemas import EmploymentCreate, EmploymentOut, EmploymentUpdate


router = APIRouter(prefix="/v1", tags=["employments"])

_READ_ROLES = ("tenant_admin", "hr_manager", "accountant", "manager")
_WRITE_ROLES = ("tenant_admin", "hr_manager")


async def _get_active_employee(db: AsyncSession, employee_id: UUID) -> Employee:
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")
    return emp


async def _get_active_employment(db: AsyncSession, employment_id: UUID) -> Employment:
    em = await db.get(Employment, employment_id)
    if not em or em.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Jogviszony nem található")
    return em


def _check_date_order(start, end) -> None:
    if start and end and end < start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A jogviszony vége nem lehet korábbi a kezdeténél",
        )


@router.post(
    "/employees/{employee_id}/employments",
    response_model=EmploymentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_employment(
    employee_id: UUID,
    payload: EmploymentCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role(*_WRITE_ROLES))],
) -> Employment:
    await _get_active_employee(db, employee_id)
    _check_date_order(payload.start_date, payload.end_date)

    em = Employment(
        tenant_id=user.tid,
        employee_id=employee_id,
        **payload.model_dump(),
    )
    db.add(em)
    await db.flush()
    await db.refresh(em)
    return em


@router.get(
    "/employees/{employee_id}/employments",
    response_model=list[EmploymentOut],
)
async def list_employments(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role(*_READ_ROLES))],
) -> list[Employment]:
    await _get_active_employee(db, employee_id)
    stmt = (
        select(Employment)
        .where(Employment.employee_id == employee_id, Employment.deleted_at.is_(None))
        .order_by(Employment.start_date)
    )
    return list((await db.execute(stmt)).scalars().all())


@router.get("/employments/{employment_id}", response_model=EmploymentOut)
async def get_employment(
    employment_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role(*_READ_ROLES))],
) -> Employment:
    return await _get_active_employment(db, employment_id)


@router.patch("/employments/{employment_id}", response_model=EmploymentOut)
async def update_employment(
    employment_id: UUID,
    payload: EmploymentUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role(*_WRITE_ROLES))],
) -> Employment:
    em = await _get_active_employment(db, employment_id)

    updates = payload.model_dump(exclude_unset=True)
    new_start = updates.get("start_date", em.start_date)
    new_end = updates.get("end_date", em.end_date)
    _check_date_order(new_start, new_end)

    for field, value in updates.items():
        setattr(em, field, value)

    await db.flush()
    await db.refresh(em)
    return em


@router.delete("/employments/{employment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_employment(
    employment_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role(*_WRITE_ROLES))],
) -> None:
    em = await _get_active_employment(db, employment_id)
    em.deleted_at = datetime.now(timezone.utc)
    await db.flush()

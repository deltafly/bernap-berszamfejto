"""Munkaidő-bélyegzés endpoint-ok (mobile clock-in/out + admin nézet).

A mobile app POST-olja a `POST /v1/time-entries/clock`-ot, amikor a dolgozó
beüt egy NFC-tag-et vagy QR-kódot. A backend rögzíti `recorded_at = now()`
és `effective_at = now()` (utólagos korrekciónál ezek eltérhetnek).

Az admin a `GET /v1/time-entries/currently-clocked-in` view-val látja
real-time, hogy ki van bent.
"""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.db.models import Employee, TimeEntry
from payroll_api.schemas import TimeEntryClockRequest, TimeEntryOut


router = APIRouter(prefix="/time-entries", tags=["time-entries"])


@router.post("/clock", response_model=TimeEntryOut, status_code=status.HTTP_201_CREATED)
async def clock(
    payload: TimeEntryClockRequest,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("employee"))],
) -> TimeEntry:
    """A dolgozó saját maga csekkol be/ki a mobil-appban."""
    # A jelenlegi user-hez tartozó employee_id-t kell megkeresni.
    # (Ha az `app_user.id` kapcsolódik az `employee.user_id`-hoz.)
    stmt = select(Employee).where(Employee.user_id == user.sub, Employee.deleted_at.is_(None))
    emp = (await db.execute(stmt)).scalar_one_or_none()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A felhasználóhoz nincs dolgozói profil rendelve",
        )

    now = datetime.now(timezone.utc)
    entry = TimeEntry(
        tenant_id=user.tid,
        employee_id=emp.id,
        direction=payload.direction,
        kind=payload.kind,
        recorded_at=now,
        effective_at=now,
        device_id=payload.device_id,
        gps_lat=payload.gps_lat,
        gps_lng=payload.gps_lng,
        notes=payload.notes,
        created_by_user_id=user.sub,
    )
    db.add(entry)
    await db.flush()
    await db.refresh(entry)
    return entry


@router.get("/me/today", response_model=list[TimeEntryOut])
async def my_today_entries(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("employee"))],
) -> list[TimeEntry]:
    """A bejelentkezett dolgozó mai bélyegzései."""
    emp_stmt = select(Employee.id).where(Employee.user_id == user.sub)
    emp_id = (await db.execute(emp_stmt)).scalar_one_or_none()
    if not emp_id:
        return []

    today = datetime.now(timezone.utc).date()
    stmt = (
        select(TimeEntry)
        .where(TimeEntry.employee_id == emp_id)
        .where(text("DATE(recorded_at AT TIME ZONE 'Europe/Budapest') = :today"))
        .params(today=today)
        .order_by(TimeEntry.recorded_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


@router.get("/currently-clocked-in")
async def currently_clocked_in(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "manager"))],
) -> list[dict]:
    """Admin nézet: ki van bent most? A `v_currently_clocked_in` view-ból."""
    result = await db.execute(text("""
        SELECT employee_id, full_name, last_clock_at, last_direction
        FROM v_currently_clocked_in
        WHERE last_direction = 'clock_in'
        ORDER BY last_clock_at DESC
    """))
    return [
        {
            "employee_id": str(row.employee_id),
            "full_name": row.full_name,
            "last_clock_at": row.last_clock_at.isoformat(),
            "last_direction": row.last_direction,
        }
        for row in result.all()
    ]

"""Szabadság-kérvény: dolgozó beadja → manager/HR jóváhagyja vagy elutasítja."""
from datetime import date, datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.db.models import Employee, TimeOffRequest
from payroll_api.schemas import (
    TimeOffRequestCreate,
    TimeOffRequestDecision,
    TimeOffRequestMineOut,
    TimeOffRequestOut,
    TimeOffTypeOut,
)


router = APIRouter(prefix="/time-off-requests", tags=["time-off"])


# time_off_type.code → absence_kind leképzés. A POT_* (pótszabadság) prefix
# kezelese kulon; ami nincs a tablaban, az a fizetettseg szerint other_*.
_CODE_TO_ABSENCE_KIND = {
    "EVES_ALAP": "vacation",
    "BETEGSZ": "sick_leave_paid",
    "TAPPENZ": "sick_pay",
    "GYED": "maternity_leave_gyed",
    "GYES": "gyes",
    "TEMETESI": "bereavement",
    "TANULM": "study_leave",
    "FIZNELKULI": "unpaid_leave",
}


def _absence_kind_for(code: str, is_paid: bool) -> str:
    """A szabadsag-tipus kodjabol az absence_kind enum-erteke."""
    if code.startswith("POT"):
        return "extra_vacation"
    mapped = _CODE_TO_ABSENCE_KIND.get(code)
    if mapped:
        return mapped
    return "other_paid" if is_paid else "other_unpaid"


async def _generate_absences(db: AsyncSession, req: TimeOffRequest) -> None:
    """Jovahagyott kervenyhez `absence` rekordokat general minden munkanapra
    (hetvege nelkul). Idempotens: ha az adott napra mar van aktiv absence,
    az ON CONFLICT kihagyja (nem irja felul). A tipus is_paid-jet es kodjat a
    time_off_type-bol veszi."""
    tt_row = await db.execute(
        text("SELECT code, is_paid FROM time_off_type WHERE id = :ttid"),
        {"ttid": str(req.time_off_type_id)},
    )
    tt = tt_row.mappings().first()
    if not tt:
        return
    kind = _absence_kind_for(tt["code"], tt["is_paid"])
    for d in _date_range(req.start_date, req.end_date):
        if d.weekday() >= 5:
            continue  # hetvege nem generál absence-t
        await db.execute(text("""
            INSERT INTO absence (tenant_id, employee_id, date, kind, is_paid, request_id)
            VALUES (:tid, :eid, :d, CAST(:kind AS absence_kind), :paid, :rid)
            ON CONFLICT (employee_id, date) WHERE deleted_at IS NULL DO NOTHING
        """), {"tid": str(req.tenant_id), "eid": str(req.employee_id), "d": d,
               "kind": kind, "paid": tt["is_paid"], "rid": str(req.id)})


@router.post("", response_model=TimeOffRequestOut, status_code=status.HTTP_201_CREATED)
async def submit_request(
    payload: TimeOffRequestCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("employee"))],
) -> TimeOffRequest:
    """A dolgozó beadja a kérvényét — `submitted` állapotban kerül be."""
    if payload.end_date < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A vége dátum nem lehet a kezdetnél korábbi",
        )
    if payload.start_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A kezdet dátuma nem lehet a múltban",
        )

    # limit(1)+first(): ha egy user több dolgozói rekordhoz kötődne (nincs rá
    # unique constraint), NE MultipleResultsFound → 500, hanem determinisztikus.
    emp_stmt = select(Employee.id).where(Employee.user_id == user.sub).limit(1)
    emp_id = (await db.execute(emp_stmt)).scalars().first()
    if not emp_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A felhasználóhoz nincs dolgozói profil",
        )

    # A szabadság-típus létezik, aktív és a tenant sajátja? (különben a FK nyers
    # 500-at dobna, illetve idegen/inaktív típus csúszhatna be.)
    type_ok = await db.execute(text("""
        SELECT 1 FROM time_off_type
         WHERE id = :ttid AND tenant_id = :tid AND is_active = true
    """), {"ttid": str(payload.time_off_type_id), "tid": str(user.tid)})
    if type_ok.first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ismeretlen vagy inaktív szabadság-típus",
        )

    # Munkanapok számolása (egyszerű: hétvége nélkül; később ünnepnapokat is figyelembe veszünk)
    days_count = sum(
        1 for d in _date_range(payload.start_date, payload.end_date) if d.weekday() < 5
    )

    req = TimeOffRequest(
        tenant_id=user.tid,
        employee_id=emp_id,
        time_off_type_id=payload.time_off_type_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        working_days_count=days_count,
        state="submitted",
        requested_by_user_id=user.sub,
        requested_at=datetime.now(timezone.utc),
        decision_note=payload.decision_note,
    )
    db.add(req)
    await db.flush()
    await db.refresh(req)
    return req


@router.get("/types", response_model=list[TimeOffTypeOut])
async def list_types(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[
        TokenPayload,
        Depends(require_role("employee", "tenant_admin", "hr_manager", "manager")),
    ],
) -> list[dict]:
    """Az aktív szabadság-típusok katalógusa a kérvény-form dropdownjához.
    Az RLS mellett explicit tenant-szűrő is (defense-in-depth); csak aktívak."""
    rows = await db.execute(text("""
        SELECT id, code, name, is_paid, requires_doctor_note
          FROM time_off_type
         WHERE is_active = true AND tenant_id = :tid
         ORDER BY CASE WHEN code = 'EVES_ALAP' THEN 0 ELSE 1 END, name
    """), {"tid": str(user.tid)})
    return [dict(r) for r in rows.mappings()]


@router.get("/mine", response_model=list[TimeOffRequestMineOut])
async def list_mine(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("employee"))],
) -> list[dict]:
    """A bejelentkezett dolgozó SAJÁT kérvényei (legújabb elöl), a típus nevével."""
    emp_id = (
        await db.execute(
            select(Employee.id).where(Employee.user_id == user.sub).limit(1)
        )
    ).scalars().first()
    if not emp_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A felhasználóhoz nincs dolgozói profil",
        )
    rows = await db.execute(text("""
        SELECT r.id, r.time_off_type_id, tt.code AS type_code, tt.name AS type_name,
               r.start_date, r.end_date, r.working_days_count, r.state,
               r.decision_note, r.created_at
          FROM time_off_request r
          JOIN time_off_type tt ON tt.id = r.time_off_type_id AND tt.tenant_id = r.tenant_id
         WHERE r.employee_id = :eid AND r.tenant_id = :tid
         ORDER BY r.start_date DESC, r.created_at DESC
    """), {"eid": str(emp_id), "tid": str(user.tid)})
    return [dict(r) for r in rows.mappings()]


@router.get("/pending", response_model=list[TimeOffRequestOut])
async def list_pending(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "manager"))],
) -> list[TimeOffRequest]:
    """Manager/HR nézet: jóváhagyásra váró kérvények.
    Explicit tenant-szűrő az RLS mellé (BYPASSRLS/superuser DB-n is szűr)."""
    stmt = (
        select(TimeOffRequest)
        .where(
            TimeOffRequest.state == "submitted",
            TimeOffRequest.tenant_id == user.tid,
        )
        .order_by(TimeOffRequest.requested_at)
    )
    return list((await db.execute(stmt)).scalars().all())


@router.post("/{request_id}/decide", response_model=TimeOffRequestOut)
async def decide_request(
    request_id: UUID,
    payload: TimeOffRequestDecision,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "manager"))],
) -> TimeOffRequest:
    """Jóváhagyás vagy elutasítás. Csak `submitted` állapotból."""
    req = await db.get(TimeOffRequest, request_id)
    # Tenant-scoping: idegen tenant kérvényét NEM láthatja/dönthet róla (a 404
    # nem árulja el, hogy létezik-e). Az RLS mellé explicit, BYPASSRLS DB-n is véd.
    if not req or req.tenant_id != user.tid:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kérvény nem található")

    if req.state != "submitted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Csak 'submitted' állapotú kérvényről dönthet (jelenleg: {req.state})",
        )

    req.state = payload.state
    req.decided_by_user_id = user.sub
    req.decided_at = datetime.now(timezone.utc)
    if payload.decision_note:
        req.decision_note = payload.decision_note
    await db.flush()

    # Jovahagyaskor a tavollet-rekordok generalasa (munkanaponkent). A
    # time_sheet_day on-demand szamol (assemble_timesheet), itt nem irjuk felul.
    if payload.state == "approved":
        await _generate_absences(db, req)

    await db.flush()
    await db.refresh(req)
    return req


def _date_range(start, end):
    from datetime import timedelta
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)

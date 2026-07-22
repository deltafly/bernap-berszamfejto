"""Jelenléti ív REST végpontok (Mt. 134. §)."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_current_user, get_db_with_rls
from payroll_api.services.timesheet import (
    assemble_timesheet_report, generate_timesheet_pdf, TimesheetNotFound,
)

router = APIRouter(prefix="/v1/timesheets", tags=["timesheets"])


@router.get("/{employee_id}/{year}/{month}.pdf")
async def get_employee_timesheet_pdf(
    employee_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Egy adott munkavállaló havi jelenléti íve PDF-ben.

    Mt. 134. § szerinti kötelező tartalom: napi érkezés/távozás, ledolgozott óra,
    túlóra, szabadság/táppénz/igazolatlan-jelzés, havi totál, aláírás-helyek
    a dolgozónak, közvetlen vezetőnek, HR-felelősnek, munkáltatói képviselőnek.
    """
    try:
        report = await assemble_timesheet_report(session, employee_id, year, month)
    except TimesheetNotFound as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(e))

    pdf = generate_timesheet_pdf(report)
    emp = report.employees[0]
    fn = f"jelenleti_iv_{emp.personnel_number or 'emp'}_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{fn}"',
            "X-Worked-Days": str(emp.days_worked),
            "X-Total-Hours": f"{emp.total_worked_hours:.2f}",
            "X-Overtime-Hours": f"{emp.total_overtime_hours:.2f}",
            "X-YTD-Overtime": f"{emp.ytd_overtime_hours:.2f}",
        },
    )

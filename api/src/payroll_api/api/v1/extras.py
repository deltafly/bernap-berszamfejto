"""Munkahelyek (geofence), rota (beosztás) és cégcsoport-konszolidáció endpoint-ok."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload


# ─────────────────────────────────────────────────────────────
#  /v1/work-locations — munkahelyek (geofence)
# ─────────────────────────────────────────────────────────────

work_locations_router = APIRouter(prefix="/v1/work-locations", tags=["work-locations"])


class WorkLocationOut(BaseModel):
    id: UUID
    company_id: UUID
    company_name: str
    name: str
    address: str | None = None
    center_lat: float
    center_lng: float
    radius_meters: int
    is_active: bool


@work_locations_router.get("")
async def list_work_locations(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    rows = await db.execute(text("""
        SELECT wl.id, wl.company_id, wl.name, wl.address,
               wl.center_lat, wl.center_lng, wl.radius_meters, wl.is_active,
               c.name AS company_name
          FROM work_location wl JOIN company c ON c.id = wl.company_id
         WHERE wl.is_active ORDER BY c.name, wl.name
    """))
    items = []
    for r in rows.mappings():
        items.append({
            "id": str(r["id"]),
            "company_id": str(r["company_id"]),
            "company_name": r["company_name"],
            "name": r["name"],
            "address": r["address"],
            # Geofence opcionális — NULL coord esetén None-t adunk vissza,
            # nem hasalunk el float(None)-on.
            "center_lat": float(r["center_lat"]) if r["center_lat"] is not None else None,
            "center_lng": float(r["center_lng"]) if r["center_lng"] is not None else None,
            "radius_meters": r["radius_meters"],
            "is_active": r["is_active"],
        })
    return {"items": items}


class WorkLocationUpdate(BaseModel):
    company_id: UUID | None = None
    name: str | None = None
    address: str | None = None
    center_lat: float | None = None
    center_lng: float | None = None
    radius_meters: int | None = None
    is_active: bool | None = None


class WorkLocationCreate(BaseModel):
    company_id: UUID
    name: str
    address: str | None = None
    # Geofence opcionális — ha mindkettő None, a clock-in geofence-check
    # 'no_location_set'-tel tér vissza (services/geofence.py kiszűri).
    center_lat: float | None = None
    center_lng: float | None = None
    radius_meters: int = 100


@work_locations_router.post("", status_code=status.HTTP_201_CREATED)
async def create_work_location(
    payload: WorkLocationCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    row = await db.execute(text("""
        INSERT INTO work_location (
          tenant_id, company_id, name, address,
          center_lat, center_lng, radius_meters, is_active
        ) VALUES (
          CAST(:tid AS uuid), CAST(:cid AS uuid),
          :n, :a, :lat, :lng, :r, true
        )
        RETURNING id
    """), {
        "tid": str(user.tid), "cid": str(payload.company_id),
        "n": payload.name, "a": payload.address,
        "lat": payload.center_lat, "lng": payload.center_lng,
        "r": payload.radius_meters,
    })
    await db.commit()
    return {"id": str(row.scalar())}


@work_locations_router.put("/{location_id}")
async def update_work_location(
    location_id: UUID,
    payload: WorkLocationUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
):
    data = payload.model_dump(exclude_unset=True)
    if data:
        allowed = {"company_id", "name", "address", "center_lat", "center_lng", "radius_meters", "is_active"}
        sets = ", ".join(f"{k} = :{k}" for k in data if k in allowed)
        if sets:
            res = await db.execute(text(f"UPDATE work_location SET {sets} WHERE id = :id RETURNING id"), {**data, "id": str(location_id)})
            if not res.scalar_one_or_none():
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Munkahely nem található")
            await db.flush()
    return {"id": str(location_id)}


@work_locations_router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_work_location(
    location_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
) -> None:
    res = await db.execute(text("UPDATE work_location SET is_active = false WHERE id = :id RETURNING id"), {"id": str(location_id)})
    if not res.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Munkahely nem található")
    await db.flush()


# ─────────────────────────────────────────────────────────────
#  /v1/rota — beosztás-tervező
# ─────────────────────────────────────────────────────────────

rota_router = APIRouter(prefix="/v1/rota", tags=["rota"])


@rota_router.get("")
async def list_shifts(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
    start_date: str | None = None,
    end_date: str | None = None,
):
    if start_date and end_date:
        clause = "WHERE shift_date BETWEEN :sd AND :ed"
        params = {"sd": start_date, "ed": end_date}
    else:
        clause = ""
        params = {}

    rows = await db.execute(text(f"""
        SELECT sa.id, sa.employee_id, sa.shift_pattern_id, sa.work_location_id,
               sa.shift_date, sa.start_time, sa.end_time, sa.break_minutes,
               sa.is_published,
               (e.last_name || ' ' || e.first_name) AS employee_name,
               sp.name AS pattern_name,
               wl.name AS location_name
          FROM shift_assignment sa
          JOIN employee e ON e.id = sa.employee_id
          LEFT JOIN shift_pattern sp ON sp.id = sa.shift_pattern_id
          LEFT JOIN work_location wl ON wl.id = sa.work_location_id
          {clause}
         ORDER BY sa.shift_date, sa.start_time
    """), params)
    items = []
    for r in rows.mappings():
        items.append({
            "id": str(r["id"]),
            "employee_id": str(r["employee_id"]),
            "employee_name": r["employee_name"],
            "shift_pattern_id": str(r["shift_pattern_id"]) if r["shift_pattern_id"] else None,
            "pattern_name": r["pattern_name"],
            "work_location_id": str(r["work_location_id"]) if r["work_location_id"] else None,
            "location_name": r["location_name"],
            "shift_date": r["shift_date"].isoformat(),
            "start_time": str(r["start_time"]),
            "end_time": str(r["end_time"]),
            "break_minutes": r["break_minutes"],
            "is_published": r["is_published"],
        })
    return {"items": items}


# ─────────────────────────────────────────────────────────────
#  /v1/consolidation — multi-cég konszolidáció
# ─────────────────────────────────────────────────────────────

consolidation_router = APIRouter(prefix="/v1/consolidation", tags=["consolidation"])


@consolidation_router.get("")
async def get_consolidation(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant"))],
    year: int,
    month: int,
):
    from payroll_api.services.consolidation import assemble_consolidation
    report = await assemble_consolidation(db, user.tid, year, month)
    return {
        "tenant_name": report.tenant_name,
        "label_hu": report.label_hu,
        "total_companies": report.total_companies,
        "total_employees": report.total_employees,
        "grand_total_gross": float(report.grand_total_gross),
        "grand_total_net": float(report.grand_total_net),
        "grand_total_nav": float(report.grand_total_nav),
        "companies": [
            {
                "company_id": str(c.company_id),
                "company_name": c.company_name,
                "company_tax_number": c.company_tax_number,
                "employee_count": c.employee_count,
                "total_gross": float(c.total_gross),
                "total_net": float(c.total_net),
                "total_nav_payment": float(c.total_nav_payment),
                "avg_gross_per_employee": float(c.avg_gross_per_employee),
                "gross_growth_pct": float(c.gross_growth_pct) if c.gross_growth_pct else None,
            }
            for c in report.companies
        ],
    }


@consolidation_router.get("/pdf")
async def get_consolidation_pdf(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "accountant"))],
    year: int,
    month: int,
):
    from payroll_api.services.consolidation import (
        assemble_consolidation, generate_consolidation_pdf,
    )
    report = await assemble_consolidation(db, user.tid, year, month)
    pdf = generate_consolidation_pdf(report)
    filename = f"konszolidacio_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

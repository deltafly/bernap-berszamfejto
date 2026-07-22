"""GET /v1/me — a bejelentkezett user/tenant/első cég adatai.

A frontend (admin sidebar, mobile clock screen) ezt használja a felhasználói
kontextus megjelenítéséhez. Minden adat DB-ből, semmi hardcoded fixture.
"""
import json
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_current_user, get_db_with_rls

router = APIRouter(prefix="/v1", tags=["meta"])


def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def _json_bytes(payload) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default).encode("utf-8")


class CompanyView(BaseModel):
    id: str
    name: str
    tax_number: str | None = None


class EmployeeView(BaseModel):
    id: str
    full_name: str
    personnel_number: str | None = None
    company_id: str
    company_name: str


class MeResponse(BaseModel):
    user_id: str
    email: str | None = None
    display_name: str
    tenant_id: str
    tenant_name: str
    roles: list[str]
    companies: list[CompanyView]
    # Csak ha a user EGY dolgozó (nem admin) — clock-in-hez kell
    employee: EmployeeView | None = None


@router.get("/me", response_model=MeResponse)
async def me(
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> MeResponse:
    """A bejelentkezett user kontextusa: tenant, cégek, ha dolgozó akkor employee."""
    user_row = await session.execute(text("""
        SELECT u.id, u.email, u.display_name, u.tenant_id,
               t.name AS tenant_name
          FROM app_user u
          JOIN tenant t ON t.id = u.tenant_id
         WHERE u.id = :uid AND u.is_active = true
    """), {"uid": str(user.sub)})
    u = user_row.mappings().first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")

    # Cégek a tenantban
    companies_rows = await session.execute(text("""
        SELECT id, name, tax_number FROM company
         WHERE tenant_id = :tid AND is_active = true AND deleted_at IS NULL
         ORDER BY name
    """), {"tid": str(user.tid)})
    companies = [
        CompanyView(id=str(r["id"]), name=r["name"], tax_number=r["tax_number"])
        for r in companies_rows.mappings()
    ]

    # Ha a user egy dolgozóhoz van kötve (employee.user_id), azt is hozzuk
    employee: EmployeeView | None = None
    emp_row = await session.execute(text("""
        SELECT e.id, e.last_name, e.first_name, e.personnel_number,
               c.id AS company_id, c.name AS company_name
          FROM employee e
          JOIN company c ON c.id = e.company_id
         WHERE e.user_id = :uid AND e.is_active = true
         LIMIT 1
    """), {"uid": str(user.sub)})
    e = emp_row.mappings().first()
    if e:
        employee = EmployeeView(
            id=str(e["id"]),
            full_name=f"{e['last_name']} {e['first_name']}",
            personnel_number=e["personnel_number"],
            company_id=str(e["company_id"]),
            company_name=e["company_name"],
        )

    return MeResponse(
        user_id=str(u["id"]),
        email=u["email"],
        display_name=u["display_name"],
        tenant_id=str(u["tenant_id"]),
        tenant_name=u["tenant_name"],
        roles=user.roles,
        companies=companies,
        employee=employee,
    )


@router.get("/me/gdpr-export")
async def gdpr_export(
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """GDPR adatexport ZIP-ben a belépett felhasználóhoz kötött dolgozói adatokkal.

    Admin user esetén, ha nincs dolgozói rekord hozzárendelve, a ZIP akkor is
    tartalmazza a user- és tenant-metaadatokat, de a dolgozói táblák üresek.
    """
    user_row = await session.execute(text("""
        SELECT u.id, u.email, u.display_name, u.tenant_id, t.name AS tenant_name
          FROM app_user u JOIN tenant t ON t.id = u.tenant_id
         WHERE u.id = :uid
    """), {"uid": str(user.sub)})
    user_data = dict(user_row.mappings().first() or {})

    emp_rows = await session.execute(text("""
        SELECT * FROM employee
         WHERE tenant_id = :tid AND user_id = :uid AND deleted_at IS NULL
         ORDER BY created_at
    """), {"tid": str(user.tid), "uid": str(user.sub)})
    employees = [dict(r) for r in emp_rows.mappings()]
    employee_ids = [str(e["id"]) for e in employees]

    async def rows_for(query: str, params: dict) -> list[dict]:
        result = await session.execute(text(query), params)
        return [dict(r) for r in result.mappings()]

    if employee_ids:
        common = {"tid": str(user.tid), "employee_ids": employee_ids}
        pay_runs = await rows_for("""
            SELECT pr.*, pc.*
              FROM pay_run pr
              LEFT JOIN pay_run_calculation pc ON pc.pay_run_id = pr.id
              JOIN employment em ON em.id = pr.employment_id
             WHERE pr.tenant_id = :tid AND em.employee_id = ANY(CAST(:employee_ids AS uuid[]))
             ORDER BY pr.period_year, pr.period_month
        """, common)
        time_entries = await rows_for("""
            SELECT * FROM time_entry
             WHERE tenant_id = :tid AND employee_id = ANY(CAST(:employee_ids AS uuid[]))
             ORDER BY work_date, start_time
        """, common)
        time_off = await rows_for("""
            SELECT * FROM time_off_request
             WHERE tenant_id = :tid AND employee_id = ANY(CAST(:employee_ids AS uuid[]))
             ORDER BY start_date
        """, common)
        cafeteria = await rows_for("""
            SELECT * FROM cafeteria_allocation
             WHERE tenant_id = :tid AND employee_id = ANY(CAST(:employee_ids AS uuid[]))
             ORDER BY tax_year, created_at
        """, common)
    else:
        pay_runs, time_entries, time_off, cafeteria = [], [], [], []

    manifest = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "tenant_id": str(user.tid),
        "user_id": str(user.sub),
        "files": [
            "user.json", "employee.json", "payslip_pay_runs.json",
            "time_entry.json", "time_off_request.json", "cafeteria_allocation.json",
        ],
    }

    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", _json_bytes(manifest))
        zf.writestr("user.json", _json_bytes(user_data))
        zf.writestr("employee.json", _json_bytes(employees))
        zf.writestr("payslip_pay_runs.json", _json_bytes(pay_runs))
        zf.writestr("time_entry.json", _json_bytes(time_entries))
        zf.writestr("time_off_request.json", _json_bytes(time_off))
        zf.writestr("cafeteria_allocation.json", _json_bytes(cafeteria))

    filename = f"gdpr_export_{user.sub}.zip"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

"""NAV-export endpointok.

Workflow:
  1. POST /v1/nav/submissions  → készít egy új adatszolgáltatást egy időszakra
  2. GET  /v1/nav/submissions/{id}/file  → letölti a generált .imp fájlt

A generálás háttérfeladatként is futhat (Celery), most szinkron.
"""
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.services.nav_export import NavValidationError


router = APIRouter(prefix="/nav", tags=["nav-export"])


class GenerateForm2608Request(BaseModel):
    company_id: UUID
    year: int = Field(ge=2020, le=2030)
    month: int = Field(ge=1, le=12)


class GenerateT1041Request(BaseModel):
    company_id: UUID
    submission_date: date | None = None
    days_back: int = Field(default=30, ge=1, le=365,
                           description="Hány napra visszamenőleg keressen eseményeket")


@router.post("/2608/preview", status_code=status.HTTP_200_OK)
async def preview_2608m(
    payload: GenerateForm2608Request,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    """Generálja a 2608M IMP-fájlt és visszaadja Win-1250-ben.

    A `company` és `pay_run_calculation` snapshot-okból építi —
    minden számfejtett dolgozó egy sora a bevallásnak. Az IMP-fájlt az
    ÁNYK NAV-program importálja.
    """
    from payroll_api.services.nav_export.assembly_2608m import (
        assemble_2608m_imp, Form2608AssemblyError,
    )
    try:
        imp_bytes, employee_count = await assemble_2608m_imp(
            db, payload.company_id, payload.year, payload.month
        )
    except Form2608AssemblyError as e:
        msg = str(e)
        if "nem található" in msg.lower():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=msg)
        if "nincs számfejtés" in msg.lower():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=msg)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=msg)
    except NavValidationError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    filename = f"2608M_{payload.year}_{payload.month:02d}.imp"
    return Response(
        content=imp_bytes,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Employee-Count": str(employee_count),
        },
    )


@router.post("/t1041/preview", status_code=status.HTTP_200_OK)
async def preview_t1041(
    payload: GenerateT1041Request,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    """26T1041 IMP-fájl generátor — be- és kilépés bejelentő.

    A megadott céghez tartozó utóbbi `days_back` (default 30) napban
    kezdődött vagy megszüntetett jogviszonyokat gyűjti össze, és a
    NAV-ÁNYK importálható IMP-fájlt adja vissza.

    A NAV felé minden új jogviszonyt és minden megszüntetést **8 napon
    belül** be kell jelenteni — így a `days_back` paraméter szabályozza,
    hogy mennyi múltbeli eseményt nézzünk át.
    """
    from payroll_api.services.nav_export.assembly_t1041 import (
        assemble_t1041_imp, T1041AssemblyError,
    )
    try:
        imp_bytes, entries = await assemble_t1041_imp(
            db, payload.company_id, payload.days_back, payload.submission_date
        )
    except T1041AssemblyError as e:
        msg = str(e)
        if "nem található" in msg.lower():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=msg)
        if "nincs bejelentésre" in msg.lower():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=msg)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=msg)
    except NavValidationError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    submission_date = payload.submission_date or date.today()
    filename = f"26T1041_{submission_date.strftime('%Y%m%d')}.imp"

    # Esemény-bontás a HTTP-fejlécbe (a frontend információként megmutatja)
    entries_count = len(entries)
    new_count = sum(1 for e in entries if e.operation == "entry")
    exit_count = sum(1 for e in entries if e.operation == "exit")

    return Response(
        content=imp_bytes,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Entries-Count": str(entries_count),
            "X-New-Entries": str(new_count),
            "X-Exit-Entries": str(exit_count),
        },
    )


@router.get("/forms")
async def list_form_definitions(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    """Listázza az aktívan érvényes NAV-űrlap-definíciókat (a `nav_form_definition`
    tábla alapján). Jelzi melyik évre milyen formátum-szám él.
    """
    from sqlalchemy import text
    res = await db.execute(text("""
        SELECT form_kind, form_year, form_code, version, valid_from, valid_to
          FROM nav_form_definition
         ORDER BY form_year DESC, form_code
    """))
    return [
        {
            "form_kind": row.form_kind,
            "form_year": row.form_year,
            "form_code": row.form_code,
            "version": row.version,
            "valid_from": row.valid_from.isoformat() if row.valid_from else None,
            "valid_to": row.valid_to.isoformat() if row.valid_to else None,
        }
        for row in res.all()
    ]


# ─────────────────────────────────────────────────────────────────────────
# M30 — Munkáltatói éves jövedelemigazolás (ÁNYK-export)
# ─────────────────────────────────────────────────────────────────────────

class M30RequestPayload(BaseModel):
    company_id: UUID
    tax_year: int = Field(..., ge=2020, le=2099)
    employee_ids: list[UUID] | None = None  # üres = összes dolgozó
    is_partial_year: bool = False           # kilépéses M30 esetén
    period_from: date | None = None         # csak ha is_partial_year
    period_to: date | None = None           # csak ha is_partial_year


@router.post("/m30")
async def generate_m30(
    payload: M30RequestPayload,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> Response:
    """M30-as munkáltatói jövedelemigazolás generálása ÁNYK IMP formátumban.

    Két használati eset:
      1. Adóév vége (jan 31. előtt): is_partial_year=False, az egész adóévre.
      2. Kilépéskor (kilépést követő 30 napon belül): is_partial_year=True
         a kilépés napjáig, period_to = kilépés napja.
    """
    from payroll_api.services.nav_export.assembly_m30 import (
        assemble_m30_submission, submission_to_imp,
    )

    submission = await assemble_m30_submission(
        session=db,
        company_id=payload.company_id,
        tax_year=payload.tax_year,
        employee_ids=payload.employee_ids,
        is_partial_year=payload.is_partial_year,
        period_from=payload.period_from,
        period_to=payload.period_to,
    )

    if not submission.employees:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail=f"Nincs M30-ra jogosult dolgozó a {payload.tax_year} időszakra"
        )

    imp_bytes = submission_to_imp(submission)

    suffix = "reszleges" if payload.is_partial_year else "eves"
    filename = f"M30_{payload.tax_year}_{suffix}.imp"

    return Response(
        content=imp_bytes,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Employee-Count": str(len(submission.employees)),
            "X-Tax-Year": str(payload.tax_year),
            "X-Is-Partial-Year": "true" if payload.is_partial_year else "false",
        },
    )

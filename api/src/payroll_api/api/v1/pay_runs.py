"""POST /v1/pay-runs — számfejtés futtatása.

A `payroll_engine.py` pure-function motort hívja, és az eredményt
elmenti a pay_run + pay_run_calculation + pay_run_income táblákba.
"""
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.core.rate_limit import limiter
from payroll_api.services.pay_run_service import (
    CalculationInput, GrossItemInput,
    calculate_and_persist, derive_employee_credits,
    PayRunServiceError,
    EmploymentNotFound, PayRunAlreadyExists, MissingWageCode,
)
from payroll_api.services.payroll_engine import FamilyAllowance, PersonalCredits


router = APIRouter(prefix="/v1/pay-runs", tags=["pay-runs"])


class GrossItemRequest(BaseModel):
    wage_code_id: UUID
    amount: Decimal = Field(..., gt=0, description="Bruttó összeg Ft-ban")
    hours: Decimal | None = Field(None, ge=0, description="Órás jogcímnél")


class FamilyAllowanceRequest(BaseModel):
    eligible_count: int = Field(..., ge=0, le=20)
    non_eligible_count: int = Field(0, ge=0, le=20)
    decline_contribution_credit: bool = False


class PersonalCreditsRequest(BaseModel):
    severely_disabled: bool = False
    newlywed: bool = False
    young_under_25: bool = False
    young_mother_under_30: bool = False
    mother_of_four: bool = False
    mother_of_two: bool = False      # 2025. évi XIV. tv. (2026-tól)
    mother_of_three: bool = False    # 2025. évi XV. tv.


class CalculatePayRunRequest(BaseModel):
    company_id: UUID
    employment_id: UUID
    period_year: int = Field(..., ge=2020, le=2099)
    period_month: int = Field(..., ge=1, le=12)
    gross_items: list[GrossItemRequest] = Field(..., min_length=1)
    worked_days: int | None = Field(None, ge=0, le=31)
    paid_absence_days: Decimal = Field(Decimal("0"), ge=0, le=31)
    family_allowance: FamilyAllowanceRequest | None = None
    personal_credits: PersonalCreditsRequest = Field(default_factory=PersonalCreditsRequest)




class PayRunListItem(BaseModel):
    id: UUID
    company_id: UUID
    employment_id: UUID
    employee_id: UUID | None = None
    period_year: int
    period_month: int
    state: str
    created_at: str
    employee_name: str | None = None
    gross_total: Decimal = Decimal("0")
    net_total: Decimal = Decimal("0")


class PayRunRunRequest(BaseModel):
    company_id: UUID
    period_year: int = Field(..., ge=2020, le=2099)
    period_month: int = Field(..., ge=1, le=12)


class PayRunRunResponse(BaseModel):
    count: int
    skipped: int
    pay_run_ids: list[UUID]
    warnings: list[str] = Field(default_factory=list)


class CalculatePayRunResponse(BaseModel):
    pay_run_id: UUID
    period_year: int
    period_month: int
    consolidated_income: Decimal
    consolidated_tax_base: Decimal
    family_allowance_used: Decimal
    total_tax_advance: Decimal
    pension_contribution: Decimal
    health_insurance_in_kind: Decimal
    health_insurance_cash: Decimal
    labor_market_contribution: Decimal
    szocho: Decimal
    net_payable: Decimal
    rounding_5_10: Decimal
    warnings: list[str] = Field(default_factory=list)




@router.get("", response_model=list[PayRunListItem])
async def list_pay_runs(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
    company_id: UUID | None = None,
    year: int | None = None,
    month: int | None = None,
) -> list[PayRunListItem]:
    clauses = ["pr.company_id = COALESCE(CAST(:company_id AS uuid), pr.company_id)"]
    if year is not None:
        clauses.append("pr.period_year = :year")
    if month is not None:
        clauses.append("pr.period_month = :month")
    where = " AND ".join(clauses)
    rows = await db.execute(text(f"""
        SELECT pr.id, pr.company_id, pr.employment_id, e.id AS employee_id,
               pr.period_year, pr.period_month,
               pr.state, pr.created_at,
               (e.last_name || ' ' || e.first_name) AS employee_name,
               COALESCE(pc.consolidated_income, 0) AS gross_total,
               COALESCE(pc.net_payable, 0) AS net_total
          FROM pay_run pr
          JOIN employment em ON em.id = pr.employment_id
          JOIN employee e ON e.id = em.employee_id
          LEFT JOIN LATERAL (
            SELECT consolidated_income, net_payable
              FROM pay_run_calculation
             WHERE pay_run_id = pr.id
             ORDER BY revision DESC
             LIMIT 1
          ) pc ON true
         WHERE {where}
         ORDER BY pr.period_year DESC, pr.period_month DESC, e.last_name, e.first_name
    """), {
        "company_id": str(company_id) if company_id else None,
        "year": year,
        "month": month,
    })
    return [
        PayRunListItem(
            id=r["id"], company_id=r["company_id"], employment_id=r["employment_id"],
            employee_id=r["employee_id"],
            period_year=r["period_year"], period_month=r["period_month"],
            state=r["state"], created_at=r["created_at"].isoformat(),
            employee_name=r["employee_name"],
            gross_total=Decimal(str(r["gross_total"])),
            net_total=Decimal(str(r["net_total"])),
        )
        for r in rows.mappings()
    ]


@router.post("/run", response_model=PayRunRunResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
async def run_company_payroll(
    request: Request,
    payload: PayRunRunRequest,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> PayRunRunResponse:
    """Cégszintű havi számfejtés.

    A dolgozók aktív jogviszonyait veszi, és elsődlegesen a bértörzsben lévő
    rendszeres jogcímet használja. Ha ilyen nincs, a cég/tenant 0100-as alapbér
    jogcímére és a jogviszony `agreed_wage` összegére esik vissza.
    """
    rows = await db.execute(text("""
        SELECT em.id AS employment_id, e.id AS employee_id,
               em.agreed_wage, em.kind, e.last_name, e.first_name,
               COALESCE(wca.wage_code_id, wc.id) AS wage_code_id,
               COALESCE(wca.default_amount, em.agreed_wage) AS amount
          FROM employment em
          JOIN employee e ON e.id = em.employee_id
          LEFT JOIN LATERAL (
            SELECT wage_code_id, default_amount
              FROM wage_code_assignment
             WHERE employment_id = em.id
               AND valid_from <= make_date(:year, :month, 1)
               AND (valid_to IS NULL OR valid_to >= make_date(:year, :month, 1))
             ORDER BY display_order, created_at
             LIMIT 1
          ) wca ON true
          LEFT JOIN LATERAL (
            SELECT id
              FROM wage_code
             WHERE tenant_id = CAST(:tid AS uuid)
               AND employment_kind = em.kind
               AND code = '0100'
               AND is_active = true
               AND (company_id = CAST(:cid AS uuid) OR company_id IS NULL)
             ORDER BY company_id NULLS LAST
             LIMIT 1
          ) wc ON true
         WHERE e.company_id = CAST(:cid AS uuid)
           AND e.deleted_at IS NULL AND e.is_active = true
           AND em.deleted_at IS NULL
           AND em.start_date <= (make_date(:year, :month, 1) + interval '1 month - 1 day')::date
           AND (em.end_date IS NULL OR em.end_date >= make_date(:year, :month, 1))
         ORDER BY e.last_name, e.first_name
    """), {"tid": str(user.tid), "cid": str(payload.company_id), "year": payload.period_year, "month": payload.period_month})

    pay_run_ids: list[UUID] = []
    warnings: list[str] = []
    skipped = 0
    for r in rows.mappings():
        if not r["wage_code_id"] or not r["amount"]:
            skipped += 1
            warnings.append(f"{r['last_name']} {r['first_name']}: nincs alapbér jogcím vagy összeg")
            continue
        # A tárolt nyilatkozatokból (családi + személyi kedvezmények) — hogy a
        # cégszintű számfejtés ne hagyja ki a kedvezményeket a nettóból.
        family_allowance, personal_credits = await derive_employee_credits(
            db, r["employee_id"], payload.period_year, payload.period_month,
        )
        inp = CalculationInput(
            employment_id=r["employment_id"],
            period_year=payload.period_year,
            period_month=payload.period_month,
            gross_items=[GrossItemInput(wage_code_id=r["wage_code_id"], amount=Decimal(str(r["amount"])))],
            family_allowance=family_allowance,
            personal_credits=personal_credits,
        )
        try:
            pay_run_id, _result = await calculate_and_persist(db, user.tid, payload.company_id, inp)
            pay_run_ids.append(pay_run_id)
        except PayRunAlreadyExists:
            skipped += 1
        except PayRunServiceError as exc:  # type: ignore[name-defined]
            skipped += 1
            warnings.append(f"{r['last_name']} {r['first_name']}: {exc}")

    await db.commit()
    return PayRunRunResponse(count=len(pay_run_ids), skipped=skipped, pay_run_ids=pay_run_ids, warnings=warnings)


@router.post("", response_model=CalculatePayRunResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("6/minute")
async def calculate_pay_run_endpoint(
    request: Request,
    payload: CalculatePayRunRequest,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> CalculatePayRunResponse:
    """Számfejtést futtat a megadott jogviszonyra és időszakra. Az engine
    kiszámolja az SZJA-t, járulékokat, szochót, kedvezményeket és nettót,
    snapshot-tál elmenti a pay_run táblákba. A bérlap-PDF letöltés ezt
    a snapshot-ot olvassa."""
    family = None
    if payload.family_allowance is not None:
        family = FamilyAllowance(
            eligible_count=payload.family_allowance.eligible_count,
            non_eligible_count=payload.family_allowance.non_eligible_count,
            decline_contribution_credit=payload.family_allowance.decline_contribution_credit,
        )
    credits = PersonalCredits(
        severely_disabled=payload.personal_credits.severely_disabled,
        newlywed=payload.personal_credits.newlywed,
        young_under_25=payload.personal_credits.young_under_25,
        young_mother_under_30=payload.personal_credits.young_mother_under_30,
        mother_of_four=payload.personal_credits.mother_of_four,
        mother_of_two=payload.personal_credits.mother_of_two,
        mother_of_three=payload.personal_credits.mother_of_three,
    )
    inp = CalculationInput(
        employment_id=payload.employment_id,
        period_year=payload.period_year,
        period_month=payload.period_month,
        gross_items=[
            GrossItemInput(wage_code_id=g.wage_code_id, amount=g.amount, hours=g.hours)
            for g in payload.gross_items
        ],
        worked_days=payload.worked_days,
        paid_absence_days=payload.paid_absence_days,
        family_allowance=family,
        personal_credits=credits,
    )

    try:
        pay_run_id, result = await calculate_and_persist(
            db, user.tid, payload.company_id, inp
        )
    except EmploymentNotFound as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(e))
    except PayRunAlreadyExists as e:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(e))
    except MissingWageCode as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    await db.commit()

    return CalculatePayRunResponse(
        pay_run_id=pay_run_id,
        period_year=inp.period_year,
        period_month=inp.period_month,
        consolidated_income=result.consolidated_income,
        consolidated_tax_base=result.consolidated_tax_base,
        family_allowance_used=result.family_allowance_used,
        total_tax_advance=result.total_tax_advance,
        pension_contribution=result.pension_contribution,
        health_insurance_in_kind=result.health_insurance_in_kind,
        health_insurance_cash=result.health_insurance_cash,
        labor_market_contribution=result.labor_market_contribution,
        szocho=result.szocho,
        net_payable=result.net_payable,
        rounding_5_10=result.rounding_5_10,
        warnings=result.warnings,
    )

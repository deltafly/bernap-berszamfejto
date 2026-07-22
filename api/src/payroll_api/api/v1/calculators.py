"""Adózási kalkulátor-endpointok: EFO (egyszerűsített foglalkoztatás) + átalányadó.

Ezek input-vezérelt számítások (nem perzisztálnak pay_run-t) — a meglévő pure
motorokra (`efo_engine`, `flat_tax_engine`) építenek, a tax_constants-ot a
hatályos dátumra töltik. A végkielégítés a dolgozó-adatokból számol, ezért az
`employees.py`-ban van (`GET /v1/employees/{id}/severance`).
"""
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.services.efo_engine import (
    EfoInput, EfoKind, EfoSkillLevel, calculate_efo_pay_run,
)
from payroll_api.services.flat_tax_engine import (
    FlatTaxCostShare, FlatTaxInput, calculate_flat_tax_annual,
)
from payroll_api.services.payroll_engine import TaxConstantKind
from payroll_api.services.pay_run_service import load_tax_constants

router = APIRouter(prefix="/v1/calc", tags=["calculators"])


# ─────────────────────────────────────────────────────────────────────────
# EFO — egyszerűsített foglalkoztatás (2010. évi LXXV. tv.)
# ─────────────────────────────────────────────────────────────────────────

class EfoCalcRequest(BaseModel):
    period_year: int = Field(..., ge=2020, le=2099)
    period_month: int = Field(..., ge=1, le=12)
    efo_kind: str
    skill_level: str = "unskilled"
    days_worked: int = Field(..., ge=1, le=31)
    daily_gross_wage: Decimal = Field(..., gt=0)
    days_used_ytd_before: int = Field(0, ge=0, le=365)


class EfoCalcResponse(BaseModel):
    daily_kozteher: float
    total_kozteher: float
    total_gross_wage: float
    daily_exempt_cap: float
    total_exempt_cap: float
    over_cap_taxable_amount: float
    pension_accrual_base_estimated: float
    net_payable: float
    warnings: list[str]


@router.post("/efo", response_model=EfoCalcResponse)
async def calc_efo(
    payload: EfoCalcRequest,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> EfoCalcResponse:
    """EFO közteher + adómentes keret számítás egy bevallási időszakra."""
    try:
        kind = EfoKind(payload.efo_kind)
        skill = EfoSkillLevel(payload.skill_level)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Ismeretlen EFO-típus vagy szakképzettség: {e}")

    on_date = date(payload.period_year, payload.period_month, 1)
    tc = await load_tax_constants(db, on_date)
    min_wage = tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS)

    inp = EfoInput(
        period_year=payload.period_year,
        period_month=payload.period_month,
        efo_kind=kind,
        skill_level=skill,
        days_worked=payload.days_worked,
        daily_gross_wage=payload.daily_gross_wage,
        days_used_ytd_before=payload.days_used_ytd_before,
        minimum_wage_monthly=Decimal(str(min_wage)),
    )
    try:
        r = calculate_efo_pay_run(inp, tc)
    except (ValueError, KeyError) as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    return EfoCalcResponse(
        daily_kozteher=float(r.daily_kozteher),
        total_kozteher=float(r.total_kozteher),
        total_gross_wage=float(r.total_gross_wage),
        daily_exempt_cap=float(r.daily_exempt_cap),
        total_exempt_cap=float(r.total_exempt_cap),
        over_cap_taxable_amount=float(r.over_cap_taxable_amount),
        pension_accrual_base_estimated=float(r.pension_accrual_base_estimated),
        net_payable=float(r.net_payable),
        warnings=r.warnings,
    )


# ─────────────────────────────────────────────────────────────────────────
# Átalányadó — egyéni vállalkozó éves SZJA (Szja 50-56. §)
# ─────────────────────────────────────────────────────────────────────────

class FlatTaxCalcRequest(BaseModel):
    period_year: int = Field(..., ge=2020, le=2099)
    annual_gross_revenue: Decimal = Field(..., ge=0)
    cost_share_percent: int = Field(40, description="40 / 80 / 90 (Szja 53. §)")


class FlatTaxCalcResponse(BaseModel):
    annual_tax_exempt_cap: float
    deductible_cost_amount: float
    annual_tax_base: float
    tax_exempt_amount: float
    annual_taxable_amount: float
    annual_szja: float
    warnings: list[str]


@router.post("/flat-tax", response_model=FlatTaxCalcResponse)
async def calc_flat_tax(
    payload: FlatTaxCalcRequest,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> FlatTaxCalcResponse:
    """Átalányadós EV éves SZJA. Az adómentes plafon = éves minimálbér / 2
    (Szja 53. § (5)) — a hatályos minimálbérből számolva, nem hardkódolva."""
    try:
        cost = FlatTaxCostShare(payload.cost_share_percent)
    except ValueError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A költséghányad csak 40, 80 vagy 90 lehet (Szja 53. §).",
        )

    on_date = date(payload.period_year, 1, 1)
    tc = await load_tax_constants(db, on_date)
    min_wage = tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS)
    annual_cap = (Decimal(str(min_wage)) * 12 / 2).quantize(Decimal("1"))

    inp = FlatTaxInput(
        period_year=payload.period_year,
        annual_gross_revenue=payload.annual_gross_revenue,
        cost_share=cost,
        annual_tax_exempt_cap=annual_cap,
    )
    try:
        r = calculate_flat_tax_annual(inp)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    return FlatTaxCalcResponse(
        annual_tax_exempt_cap=float(annual_cap),
        deductible_cost_amount=float(r.deductible_cost_amount),
        annual_tax_base=float(r.annual_tax_base),
        tax_exempt_amount=float(r.tax_exempt_amount),
        annual_taxable_amount=float(r.annual_taxable_amount),
        annual_szja=float(r.annual_szja),
        warnings=r.warnings,
    )

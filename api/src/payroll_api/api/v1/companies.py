"""Cégek CRUD endpoint."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload

router = APIRouter(prefix="/v1/companies", tags=["companies"])


class CompanyOut(BaseModel):
    id: UUID
    name: str
    tax_number: str
    company_registry_number: str | None = None
    address_postal_code: str | None = None
    address_city: str | None = None
    address_street_name: str | None = None
    address_house_number: str | None = None
    email: str | None = None
    phone: str | None = None
    bank_account: str | None = None
    representative_name: str | None = None
    representative_title: str | None = None
    is_active: bool = True


class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    tax_number: str = Field(..., min_length=1, max_length=20)
    company_registry_number: str | None = None
    address_postal_code: str | None = None
    address_city: str | None = None
    address_street_name: str | None = None
    address_house_number: str | None = None
    email: str | None = None
    phone: str | None = None
    bank_account: str | None = None
    representative_name: str | None = None
    representative_title: str | None = None


class CompanyUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    tax_number: str | None = Field(None, min_length=1, max_length=20)
    company_registry_number: str | None = None
    address_postal_code: str | None = None
    address_city: str | None = None
    address_street_name: str | None = None
    address_house_number: str | None = None
    email: str | None = None
    phone: str | None = None
    bank_account: str | None = None
    representative_name: str | None = None
    representative_title: str | None = None
    is_active: bool | None = None


class CompanyListResponse(BaseModel):
    items: list[CompanyOut]


@router.get("", response_model=CompanyListResponse)
async def list_companies(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    rows = await db.execute(text("""
        SELECT id, name, tax_number, company_registry_number,
               address_postal_code, address_city, address_street_name, address_house_number,
               email, phone, bank_account,
               representative_name, representative_title, is_active
          FROM company WHERE deleted_at IS NULL ORDER BY name
    """))
    items = [CompanyOut(**dict(r)) for r in rows.mappings()]
    return CompanyListResponse(items=items)


@router.post("", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
async def create_company(
    payload: CompanyCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin"))],
):
    row = await db.execute(text("""
        INSERT INTO company (
          tenant_id, name, tax_number, company_registry_number,
          address_postal_code, address_city, address_street_name, address_house_number,
          email, phone, bank_account,
          representative_name, representative_title, is_active
        ) VALUES (
          CAST(:tid AS uuid), :n, :tn, :cgsz,
          :pc, :ci, :st, :hn,
          :em, :ph, :bk,
          :rn, :rt, true
        )
        RETURNING id, name, tax_number, company_registry_number,
                  address_postal_code, address_city, address_street_name, address_house_number,
                  email, phone, bank_account,
                  representative_name, representative_title, is_active
    """), {
        "tid": str(user.tid), "n": payload.name, "tn": payload.tax_number,
        "cgsz": payload.company_registry_number,
        "pc": payload.address_postal_code, "ci": payload.address_city,
        "st": payload.address_street_name, "hn": payload.address_house_number,
        "em": payload.email, "ph": payload.phone,
        "bk": payload.bank_account,
        "rn": payload.representative_name, "rt": payload.representative_title,
    })
    await db.commit()
    return CompanyOut(**dict(row.mappings().first()))


@router.get("/{company_id}", response_model=CompanyOut)
async def get_company(
    company_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
):
    row = await db.execute(text("""
        SELECT id, name, tax_number, company_registry_number,
               address_postal_code, address_city, address_street_name, address_house_number,
               email, phone, bank_account,
               representative_name, representative_title, is_active
          FROM company WHERE id = :cid AND deleted_at IS NULL
    """), {"cid": str(company_id)})
    r = row.mappings().first()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cég nem található")
    return CompanyOut(**dict(r))


@router.put("/{company_id}", response_model=CompanyOut)
async def update_company(
    company_id: UUID,
    payload: CompanyUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin"))],
):
    data = payload.model_dump(exclude_unset=True)
    if data:
        allowed = {
            "name", "tax_number", "company_registry_number",
            "address_postal_code", "address_city", "address_street_name", "address_house_number",
            "email", "phone", "bank_account", "representative_name", "representative_title",
            "is_active",
        }
        sets = ", ".join(f"{k} = :{k}" for k in data if k in allowed)
        if sets:
            await db.execute(text(f"UPDATE company SET {sets} WHERE id = :cid AND deleted_at IS NULL"), {**data, "cid": str(company_id)})
            await db.flush()
    return await get_company(company_id, db, _user)


@router.patch("/{company_id}", response_model=CompanyOut)
async def patch_company(
    company_id: UUID,
    payload: CompanyUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin"))],
):
    return await update_company(company_id, payload, db, user)


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_company(
    company_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin"))],
) -> None:
    res = await db.execute(text("UPDATE company SET deleted_at = now(), is_active = false WHERE id = :cid AND deleted_at IS NULL RETURNING id"), {"cid": str(company_id)})
    if not res.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cég nem található")
    await db.flush()

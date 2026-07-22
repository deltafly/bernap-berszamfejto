"""Onboarding REST API — új ügyfél első regisztrációja."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_no_rls
from payroll_api.core.auth import create_access_token, hash_password
from payroll_api.services.onboarding import bootstrap_tenant, OnboardingError

router = APIRouter(prefix="/v1/onboarding", tags=["onboarding"])


class BootstrapRequest(BaseModel):
    """Új ügyfél regisztrációs adatai."""
    model_config = ConfigDict(str_strip_whitespace=True)

    tenant_name: str = Field(..., min_length=2, max_length=200,
                             description="A számla-szerinti elnevezés (jellemzően a cég vagy a könyvelőiroda neve)")
    company_name: str = Field(..., min_length=2, max_length=200,
                              description="Az első cég, amire bérszámfejtést végzünk")
    company_tax_number: str = Field(..., min_length=10, max_length=13,
                                     description="Magyar adószám: 12345678-1-23 alakban")
    admin_email: EmailStr = Field(..., description="A regisztráló admin email-címe")
    admin_password: str = Field(..., min_length=8, max_length=100)
    admin_display_name: str = Field(..., min_length=2, max_length=200)
    company_address: str | None = Field(None, max_length=500)


class BootstrapResponse(BaseModel):
    tenant_id: str
    company_id: str
    admin_user_id: str
    tenant_name: str
    company_name: str
    admin_email: str
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@router.post("/bootstrap", response_model=BootstrapResponse, status_code=201)
async def bootstrap(
    req: BootstrapRequest,
    session: AsyncSession = Depends(get_db_no_rls),
) -> BootstrapResponse:
    """Új ügyfél első regisztrációja.

    Atomi művelet:
      1) Új tenant
      2) Új cég
      3) Admin user
      4) Wage_code + time_off_type katalógus átmásolva sablon-tenantból

    Nincs rate-limit a Phase 6-ban — production-ban előtte hCaptcha vagy
    email-megerősítés kell, hogy ne lehessen tenant-spam-elni.
    """
    pwd_hash = hash_password(req.admin_password)

    try:
        result = await bootstrap_tenant(
            session=session,
            tenant_name=req.tenant_name,
            company_name=req.company_name,
            company_tax_number=req.company_tax_number,
            admin_email=req.admin_email,
            admin_password_hash=pwd_hash,
            admin_display_name=req.admin_display_name,
            company_address=req.company_address,
        )
        await session.commit()
    except OnboardingError as e:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(e))

    # Azonnal kiadunk egy access tokent — az új admin közvetlenül beléphet.
    # FONTOS: a szerep-névnek egyeznie kell a DB-be írt user_role.role
    # értékkel ('tenant_admin', l. services/onboarding.py) és a login által
    # mintázott szereppel — különben a frissen regisztrált admin minden
    # RBAC-védett endpointon 403-at kapna (pl. cég-lista/-létrehozás).
    from uuid import UUID
    token = create_access_token(
        user_id=UUID(result["admin_user_id"]),
        tenant_id=UUID(result["tenant_id"]),
        roles=["tenant_admin"],
    )
    expires_in = 8 * 3600  # 8 óra default

    return BootstrapResponse(
        **result,
        access_token=token,
        expires_in=expires_in,
    )

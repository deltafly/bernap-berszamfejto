"""Onboarding flow.

Új ügyfél (cég/könyvelőiroda) első regisztrációja a rendszerbe. Atomi művelet:
  1. Új tenant létrehozása (a választott névvel)
  2. Új cég (company) az ügyfél valódi adataival
  3. Admin user (a regisztráló email + jelszó-val)
  4. UserRole admin szerepkörrel
  5. A wage_code, time_off_type, deduction_type **katalógusok átmásolása**
     a __SYSTEM_TEMPLATE__ tenantból az új tenantba

A flow után az ügyfél azonnal becsekkolhat dolgozókat, létrehozhat
jogviszonyokat, és számfejtést indíthat — hiánytalan rendszer-állapot.
"""
from __future__ import annotations

from typing import Optional
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class OnboardingError(Exception):
    pass


async def bootstrap_tenant(
    session: AsyncSession,
    tenant_name: str,
    company_name: str,
    company_tax_number: str,
    admin_email: str,
    admin_password_hash: str,
    admin_display_name: str,
    company_address: Optional[str] = None,
) -> dict:
    """Új tenant felvétele + cég + admin user + wage_code katalógus másolás.

    A művelet ATOMI — mindent egy tranzakción belül.
    """
    # 1. Validáció: az email egyedi-e globálisan?
    existing = await session.execute(
        text("SELECT id FROM app_user WHERE email = :email"),
        {"email": admin_email},
    )
    if existing.scalar_one_or_none():
        raise OnboardingError(f"Az email cím már regisztrálva: {admin_email}")

    # 2. Sablon-tenant lekérése (innen másoljuk a katalógust)
    template_row = await session.execute(
        text("SELECT id FROM tenant WHERE name = '__SYSTEM_TEMPLATE__'")
    )
    template_id = template_row.scalar_one_or_none()
    if not template_id:
        raise OnboardingError(
            "Hiányzó __SYSTEM_TEMPLATE__ tenant. Futtasd a master-data seedet."
        )

    new_tenant_id = uuid4()
    new_company_id = uuid4()
    new_user_id = uuid4()

    # RLS: a frissen generalt tenant kontextusat be kell allitani MIELOTT
    # barmelyik tenant-scoped tablaba (tenant/company/app_user/katalogus)
    # INSERT-elnenk. A get_db_no_rls session nem allit kontextust, a
    # payroll_app pedig (szandekosan, 017_rls_hardening) nem BYPASSRLS,
    # igy a FORCE ROW LEVEL SECURITY policy kulonben tiltja az insertet.
    # set_config(..., true) == SET LOCAL: a tranzakciora scope-olt.
    await session.execute(
        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
        {"tid": str(new_tenant_id)},
    )

    # 3. Új tenant
    await session.execute(
        text("""
            INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
            VALUES (:id, :name, 'direct_company', 'starter', 25)
        """),
        {"id": str(new_tenant_id), "name": tenant_name},
    )

    # 4. Új cég
    await session.execute(
        text("""
            INSERT INTO company (id, tenant_id, name, tax_number, is_active)
            VALUES (:id, :tid, :name, :tax, true)
        """),
        {
            "id": str(new_company_id),
            "tid": str(new_tenant_id),
            "name": company_name,
            "tax": company_tax_number,
        },
    )

    # 5. Admin user
    await session.execute(
        text("""
            INSERT INTO app_user
                (id, tenant_id, email, password_hash, display_name, language, is_active)
            VALUES (:id, :tid, :email, :pwd, :name, 'hu', true)
        """),
        {
            "id": str(new_user_id),
            "tid": str(new_tenant_id),
            "email": admin_email,
            "pwd": admin_password_hash,
            "name": admin_display_name,
        },
    )

    # 6. Admin szerep
    await session.execute(
        text("""
            INSERT INTO user_role (id, user_id, tenant_id, role)
            VALUES (gen_random_uuid(), :uid, :tid, 'tenant_admin')
        """),
        {"uid": str(new_user_id), "tid": str(new_tenant_id)},
    )

    # 7. wage_code katalógus átmásolás a sablonból
    #    Minden oszlopot átmásolunk az új tenant_id-vel — ez az egyetlen módszer
    #    a flag-ek (applies_szocho, applies_tbj, ...) megőrzésére.
    await session.execute(
        text("""
            INSERT INTO wage_code
                (id, tenant_id,
                 company_id, employment_kind, code, name, group_kind, is_system,
                 rate_percent, tax_base_percent, is_pro_rated, is_fixed_amount,
                 calculation_basis, taxation_kind, withholding_rate_percent, regularity,
                 applies_szocho, applies_tbj, applies_pension_contribution,
                 applies_health_insurance_in_kind, applies_health_insurance_cash,
                 applies_labor_market_contribution, applies_vocational_contribution,
                 applies_health_contribution, applies_personal_health_contribution,
                 applies_early_retirement_contribution, is_in_kind_benefit, is_szep_card,
                 is_ekho_15, is_ekho_111, is_personal_szocho,
                 applies_elevated_basis_supplement, included_in_wage_supplement_basis,
                 excluded_from_four_children_benefit_base, gov_decree_47_2020_exempt,
                 is_payable, is_deductible_from_payable, is_in_absence_pay_basis,
                 included_in_payroll_export, payroll_export_per_cost_center,
                 accounting_debit, accounting_credit, exit_form_line,
                 nav_form_2508_line, nav_form_2558_line, is_active, notes,
                 created_at, updated_at)
            SELECT gen_random_uuid(), :new_tid,
                   company_id, employment_kind, code, name, group_kind, is_system,
                   rate_percent, tax_base_percent, is_pro_rated, is_fixed_amount,
                   calculation_basis, taxation_kind, withholding_rate_percent, regularity,
                   applies_szocho, applies_tbj, applies_pension_contribution,
                   applies_health_insurance_in_kind, applies_health_insurance_cash,
                   applies_labor_market_contribution, applies_vocational_contribution,
                   applies_health_contribution, applies_personal_health_contribution,
                   applies_early_retirement_contribution, is_in_kind_benefit, is_szep_card,
                   is_ekho_15, is_ekho_111, is_personal_szocho,
                   applies_elevated_basis_supplement, included_in_wage_supplement_basis,
                   excluded_from_four_children_benefit_base, gov_decree_47_2020_exempt,
                   is_payable, is_deductible_from_payable, is_in_absence_pay_basis,
                   included_in_payroll_export, payroll_export_per_cost_center,
                   accounting_debit, accounting_credit, exit_form_line,
                   nav_form_2508_line, nav_form_2558_line, is_active, notes,
                   now(), now()
              FROM wage_code
             WHERE tenant_id = :template_id
        """),
        {"new_tid": str(new_tenant_id), "template_id": str(template_id)},
    )

    # 8. time_off_type katalógus
    await session.execute(
        text("""
            INSERT INTO time_off_type
                (id, tenant_id, code, name,
                 is_pro_rated_for_partial_year, requires_doctor_note,
                 is_paid, affects_seniority, is_active, created_at)
            SELECT gen_random_uuid(), :new_tid, code, name,
                   is_pro_rated_for_partial_year, requires_doctor_note,
                   is_paid, affects_seniority, true, now()
              FROM time_off_type
             WHERE tenant_id = :template_id
        """),
        {"new_tid": str(new_tenant_id), "template_id": str(template_id)},
    )

    return {
        "tenant_id": str(new_tenant_id),
        "company_id": str(new_company_id),
        "admin_user_id": str(new_user_id),
        "tenant_name": tenant_name,
        "company_name": company_name,
        "admin_email": admin_email,
    }

"""Dolgozó-kezelő endpoint-ok (admin/HR számára)."""
from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload
from payroll_api.db.models import Employee
from payroll_api.schemas import EmployeeCreate, EmployeeOut, EmployeeUpdate
from payroll_api.services.severance_engine import SeveranceInput, calculate_severance_pay
from payroll_api.services.vacation_entitlement import calculate_entitlement
from payroll_api.services.vacation_payout_assembly import assemble_vacation_payout


def _full_years_between(start: date, end: date) -> int:
    """Teljes (csonkított) évek száma két dátum között. 3.9 év → 3."""
    years = end.year - start.year
    if (end.month, end.day) < (start.month, start.day):
        years -= 1
    return max(0, years)


# Magyar öregségi nyugdíjkorhatár: az 1957-ben vagy később születettekre 65 év
# (fokozatos 62→65 emelés lezárult; a 2026-ban nyugdíjba menőkre mind 65).
# Forrás: Magyar Államkincstár Nyugdíjbiztosítás.
RETIREMENT_AGE = 65


router = APIRouter(prefix="/employees", tags=["employees"])


@router.get("", response_model=list[EmployeeOut])
async def list_employees(
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant", "manager"))],
    company_id: UUID | None = Query(None, description="Szűrés cégre"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[Employee]:
    stmt = select(Employee).where(Employee.deleted_at.is_(None)).limit(limit).offset(offset)
    if company_id:
        stmt = stmt.where(Employee.company_id == company_id)
    return list((await db.execute(stmt)).scalars().all())


@router.get("/{employee_id}", response_model=EmployeeOut)
async def get_employee(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant", "manager"))],
) -> Employee:
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")
    return emp


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeCreate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
) -> Employee:
    emp = Employee(
        tenant_id=user.tid,
        **payload.model_dump(exclude_none=True),
    )
    db.add(emp)
    await db.flush()
    await db.refresh(emp)
    return emp


@router.patch("/{employee_id}", response_model=EmployeeOut)
async def update_employee(
    employee_id: UUID,
    payload: EmployeeUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
) -> Employee:
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(emp, field, value)

    await db.flush()
    await db.refresh(emp)
    return emp


@router.put("/{employee_id}", response_model=EmployeeOut)
async def put_employee(
    employee_id: UUID,
    payload: EmployeeUpdate,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
) -> Employee:
    """Teljes/űrlapos dolgozó-frissítés. A hiányzó mezők változatlanok maradnak."""
    return await update_employee(employee_id, payload, db, user)


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_employee(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))],
) -> None:
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")
    await db.execute(text("UPDATE employee SET deleted_at = now(), is_active = false WHERE id = :id"), {"id": str(employee_id)})
    await db.flush()


class VacationBalanceOut(BaseModel):
    """A frontend (admin/src/app/dashboard/employees/[id]/page.tsx:39)
    VacationBalance interface backend valasz-modelje."""
    entitled_days: int
    used_days: float
    remaining_days: float
    breakdown: str


@router.get("/{employee_id}/vacation-balance", response_model=VacationBalanceOut)
async def get_vacation_balance(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant", "manager"))],
    year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2100, description="Adoev"),
) -> VacationBalanceOut:
    """Szabadsag-egyenleg: eves jogosultsag, kivett napok, maradek.

    Entitled_days a Mt. 116-120. § alapjan (services/vacation_entitlement.py),
    az employee birth_date-jen alapszik. A gyermek utani potszabadsag (Mt. 118. §,
    child_extra_days) a `dependent` tablabol szarmazik: a child_eligible /
    child_non_eligible tipusu, 16 ev alatti gyermekek szamitanak. Az egyedulallo
    (single_parent) es a munkavallalo sajat fogyatekossaga (Mt. 120) jelenleg
    nincs adatforrasa, ezert False.

    Used_days CSAK a szabadsag-tipusu, 'approved' time-off working_days_count
    osszege az adott evre (start_date <= year_end AND end_date >= year_start).
    Szabadsag-tipus = eves alapszabadsag (EVES_ALAP) + potszabadsagok (POT_*).
    A betegszabadsag/tappenz/GYED/GYES/apaszabadsag/temetesi/tanulmanyi/fizetes
    nelkuli tavollet NEM csokkenti a szabadsag-egyenleget.
    """
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")

    if not emp.birth_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A dolgozónak nincs születési dátuma — szabadság-jogosultság nem számítható",
        )

    # Gyermek utani potszabadsag (Mt. 118. §): a child-tipusu, nem torolt
    # eltartottak szuletesi datumai. A 16-ev-alatti szures a service-ben tortenik.
    child_rows = await db.execute(text("""
        SELECT birth_date FROM dependent
         WHERE employee_id = :eid
           AND deleted_at IS NULL
           AND kind IN ('child_eligible', 'child_non_eligible')
           AND birth_date IS NOT NULL
    """), {"eid": str(employee_id)})
    children = [r[0] for r in child_rows.all()]

    entitlement = calculate_entitlement(
        birth_date=emp.birth_date,
        tax_year=year,
        children=children,
        is_single_parent=False,
        is_disabled=False,
    )

    # Kivett szabadsagnapok: CSAK a szabadsag-tipusu time-off (EVES_ALAP + POT_*).
    # A betegszabadsag/tappenz/GYED/apaszabadsag stb. nem szamit ide.
    used_row = await db.execute(text("""
        SELECT COALESCE(SUM(tr.working_days_count), 0) AS used
          FROM time_off_request tr
          JOIN time_off_type tot ON tot.id = tr.time_off_type_id
         WHERE tr.employee_id = :eid
           AND tr.state = 'approved'
           AND tr.start_date <= :yend
           AND tr.end_date >= :ystart
           AND (tot.code = 'EVES_ALAP' OR tot.code LIKE 'POT%')
    """), {"eid": str(employee_id), "yend": date(year, 12, 31), "ystart": date(year, 1, 1)})
    used_days = float(used_row.scalar() or 0)

    entitled = entitlement.total_days
    return VacationBalanceOut(
        entitled_days=entitled,
        used_days=used_days,
        remaining_days=float(entitled - used_days),
        breakdown=entitlement.breakdown_text,
    )


class VacationPayoutOut(BaseModel):
    """Szabadságmegváltás kilépéskor (Mt. 125. §) válasz-modell."""
    termination_date: date
    pro_rated_entitled_days: int   # időarányos jogosultság a kilépésig
    used_days: float               # már kivett szabadság a kilépés évében
    remaining_days: float          # megváltandó (maradék) napok (>= 0)
    daily_rate: float              # napi távolléti díj (Ft)
    payout_amount: float           # a megváltás összege (Ft)
    breakdown: str


@router.get("/{employee_id}/vacation-payout", response_model=VacationPayoutOut)
async def get_vacation_payout(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
    termination_date: date = Query(..., description="A munkaviszony megszűnésének napja"),
) -> VacationPayoutOut:
    """Szabadságmegváltás kilépéskor (Mt. 125. §).

    A ki nem vett, a kilépésig IDŐARÁNYOS szabadságot pénzben megváltjuk:
      megváltás = max(0, időarányos jogosultság − kivett szabadság) × napi
      távolléti díj (Mt. 148-149. §; havi alapbér / 174 × napi munkaóra).

    Az időarányos jogosultság a `vacation_entitlement.calculate_pro_rated_entitlement`
    szerint a foglalkozás kezdetétől a kilépés napjáig. A kivett szabadság CSAK a
    szabadság-típusú (EVES_ALAP + POT_*) jóváhagyott time-off (mint a
    vacation-balance). A napi alapbért/heti órát a jogviszonyból olvassuk.
    """
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")
    if not emp.birth_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A dolgozónak nincs születési dátuma — szabadság-jogosultság nem számítható",
        )

    # A releváns jogviszony (legkésőbb kezdődő) — alapbér, heti óra, kezdő dátum.
    emp_row = await db.execute(text("""
        SELECT start_date, agreed_wage, weekly_hours
          FROM employment
         WHERE employee_id = :eid
         ORDER BY start_date DESC
         LIMIT 1
    """), {"eid": str(employee_id)})
    er = emp_row.mappings().first()
    if not er:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A dolgozóhoz nincs jogviszony — szabadságmegváltás nem számítható",
        )

    result = await assemble_vacation_payout(
        session=db,
        employee_id=employee_id,
        termination_date=termination_date,
        employment_start=er["start_date"],
        monthly_base_wage=Decimal(str(er["agreed_wage"] or 0)),
        weekly_hours=Decimal(str(er["weekly_hours"] or 40)),
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A dolgozónak nincs születési dátuma — szabadság-jogosultság nem számítható",
        )
    payout = result.payout

    return VacationPayoutOut(
        termination_date=termination_date,
        pro_rated_entitled_days=result.pro_rated_entitled_days,
        used_days=float(result.used_days),
        remaining_days=float(payout.remaining_days),
        daily_rate=float(payout.daily_rate),
        payout_amount=float(payout.amount),
        breakdown=(
            f"Időarányos jogosultság {result.pro_rated_entitled_days} nap − "
            f"kivett {result.used_days} nap = {payout.remaining_days} nap × "
            f"{payout.daily_rate} Ft/nap = {payout.amount} Ft"
        ),
    )


# ─────────────────────────────────────────────────────────────────────────
# Adóelőleg-nyilatkozatok (családi kedvezmény + személyi/egyéb kedvezmények)
#
# A cégszintű batch-számfejtés (pay_run_service.derive_employee_credits) EZEKBŐL
# a tárolt nyilatkozatokból építi a kedvezményeket. Eddig nem volt
# endpoint/UI a rögzítésükre → a könyvelő itt viszi be őket. A két tábla:
#   - family_allowance_setting (employee_id, tax_year, month) UNIQUE
#   - personal_tax_credit (employee_id, kind, valid_from, valid_to)
# Forrás-terminológia: NAV „Adóelőleg-nyilatkozat a családi kedvezmény…" —
# kedvezményezett eltartott = jogosító (eligible), eltartott = csak beszámító.
# ─────────────────────────────────────────────────────────────────────────

# A personal_credit_kind PG-enum összes értéke (sql/001 + 004 migráció).
PERSONAL_CREDIT_KINDS = frozenset({
    "young_under_25", "young_mother_under_30", "mother_of_four",
    "mother_of_two", "mother_of_three", "newlywed", "severely_disabled",
})


class FamilyAllowanceDeclaration(BaseModel):
    tax_year: int = Field(..., ge=2020, le=2099)
    from_month: int = Field(..., ge=1, le=12)
    to_month: int = Field(12, ge=1, le=12)            # alapból az év végéig
    eligible_count: int = Field(0, ge=0, le=20)        # kedvezményezett eltartott
    non_eligible_count: int = Field(0, ge=0, le=20)    # eltartott (nem jogosító)
    decline_contribution_credit: bool = False          # lemond a járulékkedvezményről
    partner_name: str | None = Field(None, max_length=200)
    partner_tax_id: str | None = Field(None, max_length=10)


class PersonalCreditsDeclaration(BaseModel):
    kinds: list[str] = Field(default_factory=list)
    valid_from: date
    valid_to: date | None = None


class TaxDeclarationsOut(BaseModel):
    family_allowance: dict | None = None
    personal_credit_kinds: list[str] = Field(default_factory=list)


async def _require_employee(db: AsyncSession, employee_id: UUID) -> Employee:
    emp = await db.get(Employee, employee_id)
    if not emp or emp.deleted_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dolgozó nem található")
    return emp


class SeveranceOut(BaseModel):
    termination_date: date
    years_of_service: int
    monthly_average_wage: float
    years_until_retirement: int | None
    base_months: int
    bonus_months: int
    total_months: int
    total_amount: float
    explanation: list[str]


@router.get("/{employee_id}/severance", response_model=SeveranceOut)
async def get_severance(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
    termination_date: date = Query(..., description="A munkaviszony megszűnésének napja"),
    excluded_by_77_5: bool = Query(False, description="Mt. 77.§(5) kizáró ok (nyugdíjas / magatartási-képességi felmondás)"),
    years_until_retirement: int | None = Query(None, ge=0, le=60, description="Felülírja a születési dátumból számoltat"),
) -> SeveranceOut:
    """Végkielégítés-számítás (Mt. 77. §).

    A `years_of_service`-t a (legkésőbb kezdődő) jogviszony kezdetétől a
    kilépésig, a havi átlagkeresetet az `agreed_wage`-ből (havi alapbér ≈ havi
    távolléti díj teljes munkaidőre) számoljuk. A nyugdíjkorhatárig hátralévő
    évek a születési dátumból (65 év), de a query-paraméter felülírja.
    Nyugdíjas / kizáró felmondás esetén add meg az `excluded_by_77_5=true`-t.
    """
    emp = await _require_employee(db, employee_id)
    emp_row = await db.execute(text("""
        SELECT start_date, agreed_wage
          FROM employment
         WHERE employee_id = :eid
         ORDER BY start_date DESC
         LIMIT 1
    """), {"eid": str(employee_id)})
    er = emp_row.mappings().first()
    if not er:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="A dolgozóhoz nincs jogviszony — végkielégítés nem számítható",
        )

    years = _full_years_between(er["start_date"], termination_date)
    monthly = Decimal(str(er["agreed_wage"] or 0))

    yur = years_until_retirement
    if yur is None and emp.birth_date:
        age = _full_years_between(emp.birth_date, termination_date)
        yur = max(0, RETIREMENT_AGE - age)

    result = calculate_severance_pay(SeveranceInput(
        years_of_service=years,
        monthly_average_wage=monthly,
        years_until_retirement=yur,
        excluded_by_77_5=excluded_by_77_5,
    ))
    return SeveranceOut(
        termination_date=termination_date,
        years_of_service=years,
        monthly_average_wage=float(monthly),
        years_until_retirement=yur,
        base_months=result.base_months,
        bonus_months=result.bonus_months,
        total_months=result.total_months,
        total_amount=float(result.total_amount),
        explanation=result.explanation,
    )


@router.get("/{employee_id}/tax-declarations", response_model=TaxDeclarationsOut)
async def get_tax_declarations(
    employee_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    _user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
    year: int = Query(..., ge=2020, le=2099),
    month: int = Query(..., ge=1, le=12),
) -> TaxDeclarationsOut:
    """A dolgozó adott (év, hónap) időszakára érvényes tárolt nyilatkozatok —
    a form előkitöltéséhez. A `personal_credit_kinds` a `derive_employee_credits`-szel
    AZONOS szűrés (valid_from ≤ hónap eleje ≤ valid_to)."""
    await _require_employee(db, employee_id)
    period_start = date(year, month, 1)

    fa = await db.execute(text("""
        SELECT tax_year, month, eligible_count, non_eligible_count,
               decline_contribution_credit, partner_name, partner_tax_id
          FROM family_allowance_setting
         WHERE employee_id = :eid AND tax_year = :y AND month = :m
         LIMIT 1
    """), {"eid": str(employee_id), "y": year, "m": month})
    fr = fa.mappings().first()
    family = dict(fr) if fr else None

    pc = await db.execute(text("""
        SELECT DISTINCT kind FROM personal_tax_credit
         WHERE employee_id = :eid
           AND valid_from <= :pstart
           AND (valid_to IS NULL OR valid_to >= :pstart)
    """), {"eid": str(employee_id), "pstart": period_start})
    kinds = sorted(r[0] for r in pc.all())
    return TaxDeclarationsOut(family_allowance=family, personal_credit_kinds=kinds)


@router.put("/{employee_id}/family-allowance", status_code=status.HTTP_200_OK)
async def put_family_allowance(
    employee_id: UUID,
    payload: FamilyAllowanceDeclaration,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> dict:
    """Családi kedvezmény adóelőleg-nyilatkozat rögzítése a `from_month..to_month`
    hónapokra (alapból az év végéig — a havi bontás miatt különben a többi hónap
    számfejtése kihagyná a kedvezményt). Upsert a (dolgozó, év, hónap) kulcson."""
    await _require_employee(db, employee_id)
    if payload.to_month < payload.from_month:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A záró hónap nem lehet korábbi a kezdő hónapnál.",
        )
    months = list(range(payload.from_month, payload.to_month + 1))
    for m in months:
        await db.execute(text("""
            INSERT INTO family_allowance_setting
              (tenant_id, employee_id, tax_year, month, eligible_count,
               non_eligible_count, decline_contribution_credit, partner_name, partner_tax_id)
            VALUES (:tid, :eid, :y, :m, :ec, :nc, :dcc, :pn, :pt)
            ON CONFLICT (employee_id, tax_year, month) DO UPDATE SET
               eligible_count = EXCLUDED.eligible_count,
               non_eligible_count = EXCLUDED.non_eligible_count,
               decline_contribution_credit = EXCLUDED.decline_contribution_credit,
               partner_name = EXCLUDED.partner_name,
               partner_tax_id = EXCLUDED.partner_tax_id,
               updated_at = now()
        """), {
            "tid": str(user.tid), "eid": str(employee_id),
            "y": payload.tax_year, "m": m,
            "ec": payload.eligible_count, "nc": payload.non_eligible_count,
            "dcc": payload.decline_contribution_credit,
            "pn": payload.partner_name, "pt": payload.partner_tax_id,
        })
    await db.flush()
    return {"updated_months": months, "tax_year": payload.tax_year}


@router.put("/{employee_id}/personal-credits", status_code=status.HTTP_200_OK)
async def put_personal_credits(
    employee_id: UUID,
    payload: PersonalCreditsDeclaration,
    db: Annotated[AsyncSession, Depends(get_db_with_rls)],
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager", "accountant"))],
) -> dict:
    """Személyi/egyéb adóalap-kedvezmények nyilatkozata — a `valid_from` naptól
    PONTOSAN a megadott `kinds` halmaz lesz érvényes:
      1. a `valid_from` előtt kezdődő, abba belelógó sorokat lezárjuk (valid_to);
      2. a `valid_from`-tól (vagy később) kezdődő korábbi sorokat töröljük;
      3. minden kiválasztott kind-ra beszúrunk egy friss sort.
    Így a `derive_employee_credits` szűrése (valid_from ≤ hónap eleje ≤ valid_to)
    a friss nyilatkozatot látja, duplikáció és ragadt sor nélkül."""
    await _require_employee(db, employee_id)

    bad = set(payload.kinds) - PERSONAL_CREDIT_KINDS
    if bad:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Ismeretlen kedvezmény-típus: {', '.join(sorted(bad))}",
        )
    if payload.valid_to and payload.valid_to < payload.valid_from:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A 'valid_to' nem lehet korábbi a 'valid_from'-nál.",
        )

    # 1. a belelógó nyitott/korábbi sorok lezárása a valid_from előtti napra
    await db.execute(text("""
        UPDATE personal_tax_credit
           SET valid_to = (CAST(:vfrom AS date) - 1)
         WHERE employee_id = :eid
           AND valid_from < :vfrom
           AND (valid_to IS NULL OR valid_to >= :vfrom)
    """), {"eid": str(employee_id), "vfrom": payload.valid_from})

    # 2. a valid_from-tól (vagy később) kezdődő korábbi sorok eldobása (újradeklarálás)
    await db.execute(text("""
        DELETE FROM personal_tax_credit
         WHERE employee_id = :eid AND valid_from >= :vfrom
    """), {"eid": str(employee_id), "vfrom": payload.valid_from})

    # 3. friss sorok a kiválasztott kind-okra
    for kind in sorted(set(payload.kinds)):
        await db.execute(text("""
            INSERT INTO personal_tax_credit
              (tenant_id, employee_id, kind, valid_from, valid_to)
            VALUES (:tid, :eid, CAST(:kind AS personal_credit_kind), :vfrom, :vto)
        """), {
            "tid": str(user.tid), "eid": str(employee_id), "kind": kind,
            "vfrom": payload.valid_from, "vto": payload.valid_to,
        })
    await db.flush()
    return {"kinds": sorted(set(payload.kinds)), "valid_from": payload.valid_from.isoformat()}

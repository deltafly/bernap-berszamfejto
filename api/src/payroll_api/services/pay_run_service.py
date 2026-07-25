"""Pay-run szolgáltatás — a `payroll_engine.py` pure-function motort köti
össze a DB-vel.

Folyamat:
  1. tax_constants betöltése a hatályos dátumra
  2. wage_code-ok betöltése a tenant-ból (a kódokra hivatkozva)
  3. PayRunInput összeállítása
  4. calculate_pay_run hívás (pure)
  5. SNAPSHOT mentése: pay_run + pay_run_calculation + pay_run_income táblákba
  6. Visszatérés: pay_run_id és a kerekített eredmények
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .absence_pay import paid_absence_amount as compute_paid_absence
from .absence_pay import unpaid_shortfall_days
from .vacation_payout_assembly import (
    SZABADSAGMEGVALTAS_WAGE_CODE,
    assemble_vacation_payout,
)
from .payroll_engine import (
    TaxConstants, TaxConstantKind,
    WageCode, WageCodeGroup, TaxationKind, Regularity,
    PayRunInput, PayRunResult, IncomeItem,
    FamilyAllowance, PersonalCredits,
    calculate_pay_run, Q2,
)
from payroll_api.config import get_settings
from .tax_rule_engine import evaluate_rules
from .tax_rule_loader import load_tax_rules


class PayRunServiceError(Exception):
    pass


class EmploymentNotFound(PayRunServiceError):
    pass


class PayRunAlreadyExists(PayRunServiceError):
    pass


class MissingWageCode(PayRunServiceError):
    pass


@dataclass
class GrossItemInput:
    wage_code_id: UUID
    amount: Decimal
    hours: Optional[Decimal] = None


@dataclass
class CalculationInput:
    employment_id: UUID
    period_year: int
    period_month: int
    gross_items: list[GrossItemInput]
    worked_days: Optional[int] = None
    paid_absence_days: Decimal = Decimal("0")
    family_allowance: Optional[FamilyAllowance] = None
    personal_credits: PersonalCredits = field(default_factory=PersonalCredits)


_DEFAULTS_2026 = {
    TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("322800"),
    TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS: Decimal("373200"),
    TaxConstantKind.TAX_ADVANCE_RATE_PERCENT: Decimal("15"),
    TaxConstantKind.PENSION_CONTRIBUTION_RATE_PERCENT: Decimal("10"),
    TaxConstantKind.HEALTH_INSURANCE_IN_KIND_RATE_PERCENT: Decimal("4"),
    TaxConstantKind.HEALTH_INSURANCE_CASH_RATE_PERCENT: Decimal("3"),
    TaxConstantKind.LABOR_MARKET_CONTRIBUTION_RATE_PERCENT: Decimal("1.5"),
    TaxConstantKind.SZOCHO_RATE_PERCENT: Decimal("13"),
    TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_1: Decimal("66670"),
    TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_2: Decimal("133330"),
    TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_3PLUS: Decimal("220000"),
    TaxConstantKind.NEWLYWED_TAX_CREDIT_MONTHLY: Decimal("33335"),
    TaxConstantKind.SEVERELY_DISABLED_TAX_CREDIT_MONTHLY: Decimal("107600"),
    TaxConstantKind.ROUNDING_UNIT: Decimal("5"),
    TaxConstantKind.STANDARD_MONTHLY_WORKHOURS: Decimal("174"),
}


async def load_tax_constants(
    session: AsyncSession, on_date: date
) -> TaxConstants:
    """Hatályos tax_constants a megadott dátumra. A DB-ből ami nincs, a
    `_DEFAULTS_2026`-ból egészül ki."""
    rows = await session.execute(text("""
        SELECT DISTINCT ON (kind)
               kind, value_numeric
          FROM tax_constants
         WHERE valid_from <= :d
           AND (valid_to IS NULL OR valid_to > :d)
         ORDER BY kind, valid_from DESC
    """), {"d": on_date})

    db_values: dict[TaxConstantKind, Decimal] = {}
    for r in rows.mappings():
        kind_raw = r["kind"]
        try:
            tck = TaxConstantKind(kind_raw)
        except ValueError:
            # Több enum-érték a DB-ben mint az engine-ben (EKHO, KIVA, ...)
            continue
        db_values[tck] = Decimal(str(r["value_numeric"]))

    final_values = {**_DEFAULTS_2026, **db_values}
    return TaxConstants(valid_for=on_date, values=final_values)


_DB_GROUP_TO_ENGINE = {
    "regular_income": WageCodeGroup.REGULAR_INCOME,
    "overtime_supplement": WageCodeGroup.OVERTIME_SUPPLEMENT,
    "non_regular_income": WageCodeGroup.NON_REGULAR_INCOME,
    "other_taxable_payment": WageCodeGroup.OTHER_TAXABLE_PAYMENT,
    "non_taxable_payment": WageCodeGroup.NON_TAXABLE_PAYMENT,
    "withholding_tax_income": WageCodeGroup.WITHHOLDING_TAX_INCOME,
    "commission_fee": WageCodeGroup.COMMISSION_FEE,
    "deduction": WageCodeGroup.DEDUCTION,
}


async def load_wage_codes(
    session: AsyncSession, ids: list[UUID]
) -> dict[UUID, WageCode]:
    """A megadott wage_code_id-kat lekéri és engine WageCode-ká alakítja."""
    if not ids:
        return {}

    rows = await session.execute(text("""
        SELECT id, code, name, group_kind, rate_percent, tax_base_percent,
               is_pro_rated, taxation_kind, regularity,
               applies_szocho, applies_pension_contribution,
               applies_health_insurance_in_kind, applies_health_insurance_cash,
               applies_labor_market_contribution,
               is_payable, is_deductible_from_payable
          FROM wage_code
         WHERE id = ANY(CAST(:ids AS uuid[]))
    """), {"ids": [str(i) for i in ids]})

    result: dict[UUID, WageCode] = {}
    for r in rows.mappings():
        group_raw = r["group_kind"]
        if group_raw not in _DB_GROUP_TO_ENGINE:
            raise PayRunServiceError(f"Ismeretlen wage_code_group: {group_raw}")

        result[UUID(str(r["id"]))] = WageCode(
            code=r["code"],
            name=r["name"],
            group=_DB_GROUP_TO_ENGINE[group_raw],
            rate_percent=Decimal(str(r["rate_percent"])),
            tax_base_percent=Decimal(str(r["tax_base_percent"])),
            is_pro_rated=r["is_pro_rated"],
            taxation_kind=TaxationKind(r["taxation_kind"]),
            regularity=Regularity(r["regularity"]),
            applies_szocho=r["applies_szocho"],
            applies_pension_contribution=r["applies_pension_contribution"],
            applies_health_insurance_in_kind=r["applies_health_insurance_in_kind"],
            applies_health_insurance_cash=r["applies_health_insurance_cash"],
            applies_labor_market_contribution=r["applies_labor_market_contribution"],
            is_payable=r["is_payable"],
            is_deductible_from_payable=r["is_deductible_from_payable"],
        )

    found_ids = set(result.keys())
    missing = [i for i in ids if i not in found_ids]
    if missing:
        raise MissingWageCode(f"Nem található wage_code: {missing}")

    return result


async def derive_employee_credits(
    session: AsyncSession,
    employee_id: UUID,
    period_year: int,
    period_month: int,
) -> tuple[Optional[FamilyAllowance], PersonalCredits]:
    """A TÁROLT nyilatkozatokból építi a számfejtéshez a kedvezményeket.

    - `family_allowance_setting` (adott évre+hónapra) → családi kedvezmény
      (eligible_count, non_eligible_count, decline_contribution_credit).
    - `personal_tax_credit` (az időszakra érvényes sorok) → személyi kedvezmény
      flag-ek (25/30 alatti, NÉTAK, 2/3 gyerm. anya, első házas, súlyos fog.).

    Ha nincs tárolt nyilatkozat → (None, üres PersonalCredits) = nincs kedvezmény.
    A cégszintű batch számfejtés ezt hívja minden dolgozóra, hogy a kedvezmények
    ne maradjanak ki a nettóból.
    """
    period_start = date(period_year, period_month, 1)

    fa_row = await session.execute(text("""
        SELECT eligible_count, non_eligible_count, decline_contribution_credit
          FROM family_allowance_setting
         WHERE employee_id = :eid AND tax_year = :y AND month = :m
         LIMIT 1
    """), {"eid": str(employee_id), "y": period_year, "m": period_month})
    fr = fa_row.mappings().first()
    family_allowance: Optional[FamilyAllowance] = None
    if fr and int(fr["eligible_count"] or 0) > 0:
        family_allowance = FamilyAllowance(
            eligible_count=int(fr["eligible_count"]),
            non_eligible_count=int(fr["non_eligible_count"] or 0),
            decline_contribution_credit=bool(fr["decline_contribution_credit"]),
        )

    pc_rows = await session.execute(text("""
        SELECT kind FROM personal_tax_credit
         WHERE employee_id = :eid
           AND valid_from <= :pstart
           AND (valid_to IS NULL OR valid_to >= :pstart)
    """), {"eid": str(employee_id), "pstart": period_start})
    kinds = {r[0] for r in pc_rows.all()}
    personal_credits = PersonalCredits(
        young_under_25="young_under_25" in kinds,
        young_mother_under_30="young_mother_under_30" in kinds,
        mother_of_four="mother_of_four" in kinds,
        mother_of_two="mother_of_two" in kinds,
        mother_of_three="mother_of_three" in kinds,
        newlywed="newlywed" in kinds,
        severely_disabled="severely_disabled" in kinds,
    )
    return family_allowance, personal_credits


async def _find_wage_code_id(
    session: AsyncSession, tenant_id: UUID, code: str
) -> Optional[UUID]:
    """A megadott jogcím-kód id-ja a tenant-nál (vagy None, ha a tenant-nak
    nincs ilyen kódja — pl. a szabadságmegváltás (0402) nincs seedelve)."""
    row = await session.execute(text("""
        SELECT id FROM wage_code
         WHERE tenant_id = :tid AND code = :code
         LIMIT 1
    """), {"tid": str(tenant_id), "code": code})
    val = row.scalar_one_or_none()
    return UUID(str(val)) if val else None


def _workdays_in_month(year: int, month: int) -> int:
    """Hétfő-péntek napok száma (egyszerű — a magyar munkaszüneteket nem
    vonja le; Phase 11-ben pontos naptár)."""
    cal = calendar.monthcalendar(year, month)
    return sum(1 for week in cal for day_idx, day in enumerate(week)
               if day != 0 and day_idx < 5)


async def calculate_and_persist(
    session: AsyncSession,
    tenant_id: UUID,
    company_id: UUID,
    inp: CalculationInput,
) -> tuple[UUID, PayRunResult]:
    """Számfejtés + snapshot mentése. Visszaad: (pay_run_id, engine_result)."""
    # 1. Employment létezik-e
    emp_row = await session.execute(text("""
        SELECT em.id, em.employee_id, em.income_type, em.kind, em.agreed_wage,
               em.weekly_hours, em.start_date, em.end_date,
               e.last_name, e.first_name
          FROM employment em
          JOIN employee e ON e.id = em.employee_id
         WHERE em.id = :eid
    """), {"eid": str(inp.employment_id)})
    emp = emp_row.mappings().first()
    if not emp:
        raise EmploymentNotFound(f"Nincs ilyen employment: {inp.employment_id}")

    # 2. Duplikátum check
    dup = await session.execute(text("""
        SELECT id FROM pay_run
         WHERE employment_id = :eid
           AND period_year = :y AND period_month = :m
    """), {"eid": str(inp.employment_id),
           "y": inp.period_year, "m": inp.period_month})
    if dup.scalar_one_or_none():
        raise PayRunAlreadyExists(
            f"Már van pay_run a {emp['last_name']} {emp['first_name']} "
            f"jogviszonyhoz a {inp.period_year}.{inp.period_month:02d} hónapra"
        )

    # 3. Tax constants
    on_date = date(inp.period_year, inp.period_month, 1)
    tax_constants = await load_tax_constants(session, on_date)

    period_start = date(inp.period_year, inp.period_month, 1)
    period_end = date(inp.period_year, inp.period_month,
                      calendar.monthrange(inp.period_year, inp.period_month)[1])

    # 3b. Szabadságmegváltás auto-injektálás kilépő pay-runba (Mt. 125. §).
    # Ha a jogviszony az aktuális hónapban szűnik meg (end_date a tárgyhónapban),
    # a ki nem vett, IDŐARÁNYOS szabadságot pénzben megváltjuk és nem rendszeres
    # jövedelemként (0402) a számfejtésbe tesszük. Defenzív: ha a '0402' jogcím
    # nincs a tenant-nál, nincs maradék nap, vagy a tétel már szerepel, csendben
    # kihagyjuk → a normál (nem kilépő) pay-run viselkedése VÁLTOZATLAN.
    gross_items = list(inp.gross_items)
    end_date = emp["end_date"]
    if end_date and period_start <= end_date <= period_end:
        sv_id = await _find_wage_code_id(
            session, tenant_id, SZABADSAGMEGVALTAS_WAGE_CODE,
        )
        already = sv_id is not None and any(gi.wage_code_id == sv_id for gi in gross_items)
        if sv_id and not already:
            vp = await assemble_vacation_payout(
                session=session,
                employee_id=emp["employee_id"],
                termination_date=end_date,
                employment_start=emp["start_date"],
                monthly_base_wage=Decimal(str(emp["agreed_wage"] or 0)),
                weekly_hours=Decimal(str(emp["weekly_hours"] or 40)),
            )
            if vp and vp.payout.amount > 0:
                gross_items.append(GrossItemInput(
                    wage_code_id=sv_id, amount=vp.payout.amount,
                ))

    # 4. Wage codes
    wc_ids = list({gi.wage_code_id for gi in gross_items})
    wage_codes = await load_wage_codes(session, wc_ids)

    # 5. PayRunInput
    workdays = _workdays_in_month(inp.period_year, inp.period_month)
    incomes = [
        IncomeItem(
            wage_code=wage_codes[gi.wage_code_id],
            original_amount=gi.amount,
            hours=gi.hours,
        )
        for gi in gross_items
    ]

    # 5b. Fizetett távollét (szabadság/betegszabadság) díja a jóváhagyott
    # absence-rekordokból (Mt. 148-149. § távolléti díj; szabadság 100%,
    # betegszabadság 70%; a táppénzt a TB fizeti → kimarad). Ha a hívó explicit
    # megadott paid_absence_days-t, azt tartjuk tiszteletben (override).
    abs_rows = await session.execute(text("""
        SELECT kind, COUNT(*) AS days
          FROM absence
         WHERE employee_id = :eid
           AND deleted_at IS NULL
           AND date BETWEEN :p_start AND :p_end
         GROUP BY kind
    """), {"eid": str(emp["employee_id"]),
           "p_start": period_start, "p_end": period_end})
    absence_days_by_kind = {r["kind"]: int(r["days"]) for r in abs_rows.mappings()}
    paid_absence_amount, derived_paid_days = compute_paid_absence(
        absence_days_by_kind,
        Decimal(str(emp["agreed_wage"] or 0)),
        Decimal(str(emp["weekly_hours"] or 40)),
    )
    paid_absence_days = (inp.paid_absence_days if inp.paid_absence_days
                         else Decimal(derived_paid_days))

    # worked_days: ha a hívó nem adta meg, a teljes havi munkanapból levonjuk a
    # nem (teljesen) fizetett távollét miatt kieső munkanap-ekvivalenst. A motor
    # időarányosítása így a helyes nettót adja (szabadság: nincs csökkenés;
    # betegszab.: 30% csökkenés; fizetés nélküli/táppénz: teljes nap). >=0-ra zárva.
    if inp.worked_days is not None:
        worked_days: Decimal = Decimal(inp.worked_days)
    else:
        worked_days = max(Decimal("0"),
                          Decimal(workdays) - unpaid_shortfall_days(absence_days_by_kind))

    pri_input = PayRunInput(
        period_year=inp.period_year,
        period_month=inp.period_month,
        incomes=incomes,
        deductions=[],
        family_allowance=inp.family_allowance,
        personal_credits=inp.personal_credits,
        workdays_in_month=workdays,
        worked_days=worked_days,
        paid_absence_days=paid_absence_days,
    )

    # 6. ENGINE FUTTATÁS
    result = calculate_pay_run(pri_input, tax_constants)

    # 6b. ADATVEZÉRELT EXTRA ADÓSZABÁLYOK (Fázis-1, ADDITÍV + GUARDED).
    # A hardkódolt motor UTÁN, a tenant tax_rule soraiból az interpreter extra
    # tételeket (pl. új különadó) számol a motor-eredményre. KRITIKUS: ha a
    # tenantnak NINCS aktív tax_rule sora (a normál eset), ez TELJES NO-OP →
    # a bérszámfejtés viselkedése BITTRE VÁLTOZATLAN (a golden tesztek ezt
    # bizonyítják). Vész-kikapcsoló: settings.enable_tax_rule_engine.
    extra_net_delta = Decimal("0")
    if get_settings().enable_tax_rule_engine:
        extra_rules = await load_tax_rules(session, on_date, tenant_id)
        if extra_rules:
            rule_ctx = {
                "gross": result.consolidated_income,
                "consolidated_income": result.consolidated_income,
                "consolidated_tax_base": result.consolidated_tax_base,
                "net": result.net_payable,
                # a 44 tax_constant névvel (floor_ref/képlet hivatkozhat rájuk)
                **{k.value: v for k, v in tax_constants.values.items()},
            }
            rule_meta = {
                "income_type": emp["income_type"],
                "employment_kind": emp["kind"],
            }
            rr = evaluate_rules(extra_rules, rule_ctx, rule_meta)
            # a szabályok által a nettóból levont összeg (Σ affects=net)
            extra_net_delta = Q2(result.net_payable - rr.net)

    # 7a) pay_run
    pr_row = await session.execute(text("""
        INSERT INTO pay_run (
          id, tenant_id, company_id, employment_id,
          period_year, period_month, payment_date, state, notes
        ) VALUES (
          gen_random_uuid(), :tid, :cid, :empid,
          :year, :month, NULL, 'calculated',
          :notes
        )
        RETURNING id
    """), {
        "tid": str(tenant_id), "cid": str(company_id),
        "empid": str(inp.employment_id),
        "year": inp.period_year, "month": inp.period_month,
        "notes": f"Engine által generált snapshot ({len(incomes)} jogcím-tétel)",
    })
    pay_run_id = pr_row.scalar_one()

    # 7b) pay_run_income — a motorral EGYEZŐ időarányosítással (worked_days), hogy a
    # bérlap jogcím-tételei összegezzék a (prorált) consolidated_income-ot.
    pro_rate = (worked_days / Decimal(workdays)) if workdays > 0 else Decimal("1")
    for gi in gross_items:
        wc = wage_codes[gi.wage_code_id]
        calc_amt = gi.amount * wc.rate_percent / Decimal("100")
        if wc.is_pro_rated and pro_rate < 1:
            calc_amt = calc_amt * pro_rate
        calc_amt = Q2(calc_amt)
        tax_base = Q2(calc_amt * wc.tax_base_percent / Decimal("100"))
        await session.execute(text("""
            INSERT INTO pay_run_income (
              id, tenant_id, pay_run_id, wage_code_id,
              original_amount, calculated_amount, tax_base_amount
            ) VALUES (
              gen_random_uuid(), :tid, :prid, :wcid,
              :original, :calculated, :tb
            )
        """), {
            "tid": str(tenant_id), "prid": str(pay_run_id),
            "wcid": str(gi.wage_code_id),
            "original": gi.amount,
            "calculated": calc_amt,
            "tb": tax_base,
        })

    # 7c) pay_run_calculation
    await session.execute(text("""
        INSERT INTO pay_run_calculation (
          id, tenant_id, pay_run_id, revision,
          wage_income, other_income, paid_absence_amount, in_kind_benefit,
          consolidated_income, regular_income, non_regular_income,
          consolidated_tax_base, regular_tax_base,
          severely_disabled_credit, newlywed_credit,
          family_allowance_used, family_contribution_credit_used,
          total_tax_advance, withheld_tax_advance,
          pension_contribution, health_insurance_in_kind,
          health_insurance_cash, labor_market_contribution,
          szocho, total_employer_contributions,
          total_deductions, rounding_5_10, net_payable,
          calculated_by_engine_version
        ) VALUES (
          gen_random_uuid(), :tid, :prid, 1,
          :wage_income, 0, :paid_absence, :in_kind,
          :cons_inc, :cons_inc, :non_reg,
          :tax_base, :tax_base,
          :sev_disabled, :newlywed,
          :fam_used, :fam_contrib,
          :tax_advance, :tax_advance,
          :pension, :health_kind,
          :health_cash, :labor_market,
          :szocho, :szocho,
          :deductions, :rounding, :net,
          '0.1.0'
        )
    """), {
        "tid": str(tenant_id), "prid": str(pay_run_id),
        "wage_income": result.wage_income,
        "paid_absence": paid_absence_amount,
        "in_kind": result.in_kind_benefit,
        "cons_inc": result.consolidated_income,
        "non_reg": result.non_regular_income,
        "tax_base": result.consolidated_tax_base,
        "sev_disabled": result.severely_disabled_credit,
        "newlywed": result.newlywed_credit,
        "fam_used": result.family_allowance_used,
        "fam_contrib": result.family_contribution_credit_used,
        "tax_advance": result.total_tax_advance,
        "pension": result.pension_contribution,
        "health_kind": result.health_insurance_in_kind,
        "health_cash": result.health_insurance_cash,
        "labor_market": result.labor_market_contribution,
        "szocho": result.szocho,
        # Fázis-1: az adatvezérelt extra szabályok additívan növelik a levonást
        # és csökkentik a nettót. extra_net_delta == 0, ha nincs tax_rule → változatlan.
        "deductions": result.total_deductions + extra_net_delta,
        "rounding": result.rounding_5_10,
        "net": result.net_payable - extra_net_delta,
    })

    return UUID(str(pay_run_id)), result

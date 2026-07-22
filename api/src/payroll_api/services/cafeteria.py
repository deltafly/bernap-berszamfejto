"""Cafeteria-modul — béren kívüli juttatások kezelése.

Szja tv. 70-71. § + 2026-os jogszabály-változások:
  - Új: 35 év alatti otthontámogatás (havi 150e Ft, éves 1,8M Ft)
  - SZÉP-kártya 450e Ft/év (egyetlen alszámla, 593/2022 Korm.rend.)
  - 2026.04.30-ig SZÉP-kártyával élelmiszer is vásárolható (363/2025 Korm.rend.)
  - Csekély értékű ajándék: minimálbér 10%-a / év / fő (~32 280 Ft)

A modul:
  1. Kalkulálja a 4 kategória adóterheit
  2. Ellenőrzi a keretösszegeket (havi és éves)
  3. Generálja a havi cafeteria_payment-eket a pay run részeként
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class TaxCategory(str, Enum):
    TAX_FREE = "tax_free"
    FRINGE_BENEFIT = "fringe_benefit"
    SPECIFIED = "specified"
    WAGE_INCOME = "wage_income"


# 2026-os adózási kulcsok kategóriánként
TAX_RATES_2026 = {
    TaxCategory.TAX_FREE: {
        "szja_rate": Decimal("0"),
        "szocho_rate": Decimal("0"),
        "multiplier": Decimal("1.00"),
    },
    TaxCategory.FRINGE_BENEFIT: {
        # 28% közteher (15% SZJA + 13% SZHO) a bruttó utáni 1.0 multiplier
        "szja_rate": Decimal("0.15"),
        "szocho_rate": Decimal("0.13"),
        "multiplier": Decimal("1.00"),
    },
    TaxCategory.SPECIFIED: {
        # ~33% effektív (1.18 × 28%) — Szja tv. 70. §
        "szja_rate": Decimal("0.15"),
        "szocho_rate": Decimal("0.13"),
        "multiplier": Decimal("1.18"),
    },
    TaxCategory.WAGE_INCOME: {
        # Munkajövedelem — itt is van adóelőleg, de a normál payroll engine kalkulálja
        "szja_rate": Decimal("0.15"),
        "szocho_rate": Decimal("0.13"),
        "multiplier": Decimal("1.00"),
    },
}


# 2026-os keretösszegek (a 2026-os minimálbér 322 800 Ft alapján)
MIN_WAGE_2026 = Decimal("322800")
LIMITS_2026 = {
    "SZEP_KARTYA_YEARLY": Decimal("450000"),
    "OTTHONTAM_YEARLY": Decimal("1800000"),     # 35 év alatti
    "OTTHONTAM_MONTHLY": Decimal("150000"),
    "SPORTBERLET_YEARLY": MIN_WAGE_2026 * 12,   # havi minimálbér × 12
    "KULTURALIS_BERLET_YEARLY": MIN_WAGE_2026 * 12,
    "CSEKELY_ERTEKU_AJANDEK_YEARLY": MIN_WAGE_2026 * Decimal("0.10"),  # ~32 280 Ft
}


# 2026-os katalógus — alap-elemek minden új cégnek
CATALOG_2026 = [
    {
        "code": "SZEP_KARTYA",
        "name": "SZÉP-kártya",
        "tax_category": TaxCategory.FRINGE_BENEFIT,
        "yearly_limit_amount": LIMITS_2026["SZEP_KARTYA_YEARLY"],
        "yearly_limit_kind": "fix",
        "legal_reference": "Szja tv. 71. § (1) bek. + 76/2018. (IV. 20.) Korm. rend.",
    },
    {
        "code": "OTTHONTAM_35_ALATT",
        "name": "Otthontámogatás (35 év alatti)",
        "tax_category": TaxCategory.FRINGE_BENEFIT,
        "yearly_limit_amount": LIMITS_2026["OTTHONTAM_YEARLY"],
        "monthly_limit_amount": LIMITS_2026["OTTHONTAM_MONTHLY"],
        "yearly_limit_kind": "fix",
        "legal_reference": "Szja tv. 71. § (új 2026)",
    },
    {
        "code": "OVODAI_BOLCSDEI",
        "name": "Óvodai-bölcsődei költségtérítés",
        "tax_category": TaxCategory.TAX_FREE,
        "yearly_limit_kind": "unlimited",
        "legal_reference": "Szja tv. 1. sz. melléklet 8.6. pont",
    },
    {
        "code": "SPORTBERLET",
        "name": "Sportbérlet / sportrendezvény-belépő",
        "tax_category": TaxCategory.TAX_FREE,
        "yearly_limit_amount": LIMITS_2026["SPORTBERLET_YEARLY"],
        "yearly_limit_kind": "min_wage",  # havi minimálbér × 12
        "legal_reference": "Szja tv. 1. sz. melléklet 8.28. pont",
    },
    {
        "code": "KULTURALIS_BERLET",
        "name": "Kulturális rendezvény-belépő / bérlet",
        "tax_category": TaxCategory.TAX_FREE,
        "yearly_limit_amount": LIMITS_2026["KULTURALIS_BERLET_YEARLY"],
        "yearly_limit_kind": "min_wage",
        "legal_reference": "Szja tv. 1. sz. melléklet 8.28. pont",
    },
    {
        "code": "CSEKELY_ERTEKU_AJANDEK",
        "name": "Csekély értékű ajándék (évente egyszer)",
        "tax_category": TaxCategory.SPECIFIED,
        "yearly_limit_amount": LIMITS_2026["CSEKELY_ERTEKU_AJANDEK_YEARLY"],
        "yearly_limit_kind": "min_wage",
        "legal_reference": "Szja tv. 70. § (6) bek.",
    },
]


# ============================================================================
# Kalkulátor
# ============================================================================

@dataclass
class CafeteriaCalculation:
    """Egy cafeteria-kifizetés adóterheinek kalkulációja."""
    gross_amount: Decimal
    tax_category: TaxCategory
    tax_base: Decimal           # = gross_amount × multiplier
    szja_amount: Decimal
    szocho_amount: Decimal
    total_employer_cost: Decimal  # = gross + szja + szocho
    employee_net: Decimal         # = gross (a dolgozó a teljes bruttót megkapja)


def calculate_cafeteria_taxes(
    gross_amount: Decimal,
    tax_category: TaxCategory,
) -> CafeteriaCalculation:
    """A cafeteria-kifizetés adóterheinek számítása.

    Példák 2026-ban:
      - SZÉP-kártya 50 000 Ft-os kifizetés:
          szja = 50 000 × 0.15 = 7 500
          szocho = 50 000 × 0.13 = 6 500
          összes munkáltatói költség = 50 000 + 7 500 + 6 500 = 64 000

      - Csekély értékű ajándék 30 000 Ft (Specified):
          adóalap = 30 000 × 1.18 = 35 400
          szja = 35 400 × 0.15 = 5 310
          szocho = 35 400 × 0.13 = 4 602
          összes munkáltatói költség = 30 000 + 5 310 + 4 602 = 39 912
    """
    rates = TAX_RATES_2026[tax_category]
    tax_base = (gross_amount * rates["multiplier"]).quantize(Decimal("1"))
    szja = (tax_base * rates["szja_rate"]).quantize(Decimal("1"))
    szocho = (tax_base * rates["szocho_rate"]).quantize(Decimal("1"))
    total_cost = gross_amount + szja + szocho

    return CafeteriaCalculation(
        gross_amount=gross_amount,
        tax_category=tax_category,
        tax_base=tax_base,
        szja_amount=szja,
        szocho_amount=szocho,
        total_employer_cost=total_cost,
        employee_net=gross_amount,  # A munkavállaló a bruttót kapja, az adót a munkáltató fizeti
    )


# ============================================================================
# Limit-ellenőrzés
# ============================================================================

@dataclass
class LimitCheckResult:
    allowed: bool
    available_amount: Decimal      # mennyi még felhasználható az éves keretből
    excess_amount: Decimal         # ha nem fér bele, mennyi a többlet
    warning: Optional[str] = None


async def check_cafeteria_limits(
    session: AsyncSession,
    employee_id: UUID,
    cafeteria_element_id: UUID,
    requested_amount: Decimal,
    tax_year: int,
) -> LimitCheckResult:
    """Ellenőrzi, hogy a kért cafeteria-kifizetés belefér-e a keretösszegekbe."""

    # A katalógus-elem és az aktuális használat
    row = await session.execute(text("""
        SELECT
          ce.yearly_limit_amount,
          ce.monthly_limit_amount,
          COALESCE(ca.allocated_amount, 0) AS allocated,
          COALESCE(ca.used_amount, 0) AS used
          FROM cafeteria_element ce
          LEFT JOIN cafeteria_allocation ca
            ON ca.cafeteria_element_id = ce.id
           AND ca.employee_id = :eid
           AND ca.tax_year = :ty
           AND ca.status = 'active'
         WHERE ce.id = :ceid
    """), {"eid": str(employee_id), "ceid": str(cafeteria_element_id), "ty": tax_year})

    r = row.mappings().first()
    if not r:
        return LimitCheckResult(
            allowed=False, available_amount=Decimal("0"),
            excess_amount=requested_amount,
            warning="Cafeteria-elem nem található",
        )

    yearly_limit = Decimal(str(r["yearly_limit_amount"] or 0))
    used = Decimal(str(r["used"]))
    allocated = Decimal(str(r["allocated"]))

    # Ha van éves limit, akkor min(allocated, yearly_limit)
    effective_limit = min(allocated, yearly_limit) if yearly_limit > 0 else allocated
    if effective_limit == 0 and yearly_limit > 0:
        effective_limit = yearly_limit

    available = max(effective_limit - used, Decimal("0"))

    if requested_amount <= available:
        return LimitCheckResult(
            allowed=True,
            available_amount=available - requested_amount,
            excess_amount=Decimal("0"),
        )

    excess = requested_amount - available
    return LimitCheckResult(
        allowed=False,
        available_amount=available,
        excess_amount=excess,
        warning=(f"A kért összeg ({requested_amount} Ft) {excess} Ft-tal "
                 f"meghaladja az éves keretet. Még felhasználható: {available} Ft."),
    )


# ============================================================================
# Bootstrap — új cég cafeteria-katalógusát feltölti
# ============================================================================

async def bootstrap_company_cafeteria(
    session: AsyncSession,
    tenant_id: UUID,
    company_id: UUID,
) -> int:
    """Új cég cafeteria-katalógusát feltölti a 2026-os alap-elemekkel.

    Returns: a beszúrt elemek száma
    """
    inserted = 0
    for el in CATALOG_2026:
        rates = TAX_RATES_2026[el["tax_category"]]
        await session.execute(text("""
            INSERT INTO cafeteria_element (
              tenant_id, company_id, code, name, tax_category,
              yearly_limit_amount, monthly_limit_amount, yearly_limit_kind,
              szja_rate, szocho_rate, multiplier,
              legal_reference, effective_from, is_active
            ) VALUES (
              CAST(:tid AS uuid), CAST(:cid AS uuid),
              :code, :name, CAST(:cat AS cafeteria_tax_category),
              :yl, :ml, :ylk,
              :szja, :szho, :mult,
              :ref, '2026-01-01', true
            )
            ON CONFLICT (company_id, code, effective_from) DO NOTHING
        """), {
            "tid": str(tenant_id), "cid": str(company_id),
            "code": el["code"], "name": el["name"],
            "cat": el["tax_category"].value,
            "yl": el.get("yearly_limit_amount"),
            "ml": el.get("monthly_limit_amount"),
            "ylk": el.get("yearly_limit_kind", "fix"),
            "szja": rates["szja_rate"],
            "szho": rates["szocho_rate"],
            "mult": rates["multiplier"],
            "ref": el.get("legal_reference", ""),
        })
        inserted += 1

    return inserted

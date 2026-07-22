"""NAV adó-átutalási bizonylat — havi cég-szintű összesítő.

A magyar bérszámfejtés havi zárásának egyik kritikus dokumentuma:
a tárgyhónap utáni 12. napig az egyéni járulékokat és a munkáltatói
közterheket a NAV megfelelő számláira kell átutalni. Ez a lista
megadja az átutalandó tételeket adónem-kódonként.

A bizonylat egyezik a 2608M bevallás összegével — a bizonylatot a
bérszámfejtő készíti, a 2608M-et a NAV-hoz be kell adni.

Forrás: a `pay_run_calculation` cég-szintű aggregátuma.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class NavPaymentNotFound(Exception):
    pass


# ============================================================================
# NAV adónem-katalógus 2026 (Phase 13-ban a tax_constants-be vándorol)
# ============================================================================

@dataclass(frozen=True)
class NavTaxItem:
    code: str         # adónem-kód
    name: str         # megnevezés
    account: str      # NAV-számlaszám (10032000-...)


# 2026-os érvényes NAV adónem-kódok és számlaszámok
NAV_SZJA = NavTaxItem(
    code="290",
    name="Személyi jövedelemadó-előleg",
    account="10032000-06055950",
)
NAV_TBJ = NavTaxItem(
    code="188",
    name="Társadalombiztosítási járulék (egységes 18.5%)",
    account="10032000-06055688",
)
NAV_SZHO = NavTaxItem(
    code="258",
    name="Szociális hozzájárulási adó",
    account="10032000-06055912",
)
# Megjegyzés: a szakképzési hozzájárulást 2022-ben beolvasztották a SZHO-ba,
# tehát 2026-ban már nincs különálló sor.


# ============================================================================
# Számolási segéd-konstansok (konzisztens a többi listával)
# ============================================================================

SZJA_RATE = Decimal("0.15")
TBJ_RATE = Decimal("0.185")
SZOCHO_RATE = Decimal("0.13")


# ============================================================================
# Adat-modell
# ============================================================================

@dataclass
class NavPaymentLine:
    item: NavTaxItem
    base_amount: Decimal      # az adóalap, amire vetítettük
    rate_percent: Decimal     # százalékos kulcs (megjelenítéshez)
    amount: Decimal           # a tényleges fizetendő összeg


@dataclass
class NavPaymentSummary:
    company_name: str
    company_tax_number: str
    period_year: int
    period_month: int
    deadline: date              # bevallási és fizetési határidő (tárgyhónap+1.12.)
    headcount: int

    lines: list[NavPaymentLine]

    total_amount: Decimal       # az összes NAV-átutalás
    employee_burden: Decimal    # SZJA + TBJ
    employer_burden: Decimal    # SZHO

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


# ============================================================================
# Bevallási határidő — tárgyhónap + 1 hónap 12. napja
# ============================================================================

def nav_deadline(year: int, month: int) -> date:
    """A NAV 2608M bevallás és a fizetés határideje: a tárgyhónapot követő
    hónap 12. napja. Pl. 2026.02-re: 2026.03.12."""
    if month == 12:
        return date(year + 1, 1, 12)
    return date(year, month + 1, 12)


# ============================================================================
# Cégszintű aggregálás
# ============================================================================

async def assemble_nav_payment_summary(
    session: AsyncSession,
    company_id: UUID,
    year: int,
    month: int,
) -> NavPaymentSummary:
    """A teljes cégre, az adott hónapra összegzi a NAV-felé fizetendő adót.

    A `pay_run_calculation` aggregátumokat összegzi. A SZJA-t újra-számoljuk
    a kedvezmények figyelembevételével (konzisztens a bérjegyzékkel és
    a kifizetési listákkal).
    """
    company_row = await session.execute(text("""
        SELECT name, tax_number FROM company WHERE id = :cid
    """), {"cid": str(company_id)})
    crow = company_row.mappings().first()
    if not crow:
        raise NavPaymentNotFound(f"Cég nem található: {company_id}")

    # Cég-szintű aggregátum a pay_run_calculation snapshot-okból
    rows = await session.execute(text("""
        SELECT
          SUM(prc.consolidated_income)        AS total_gross,
          SUM(prc.consolidated_tax_base)      AS total_tax_base,
          SUM(prc.family_allowance_used)      AS total_family,
          SUM(prc.severely_disabled_credit)   AS total_sev_disabled,
          SUM(prc.newlywed_credit)            AS total_newlywed,
          SUM(prc.mother_of_four_credit)      AS total_mother_of_four,
          COUNT(*)                            AS headcount
          FROM pay_run pr
          JOIN pay_run_calculation prc ON prc.pay_run_id = pr.id
         WHERE pr.company_id = :cid
           AND pr.period_year = :y AND pr.period_month = :m
           AND prc.revision = (
             SELECT MAX(revision) FROM pay_run_calculation
              WHERE pay_run_id = pr.id
           )
    """), {"cid": str(company_id), "y": year, "m": month})

    agg = rows.mappings().first()
    if not agg or not agg["headcount"]:
        raise NavPaymentNotFound(
            f"Nincs számfejtés a {year}.{month:02d} hónapra"
        )

    total_gross = Decimal(str(agg["total_gross"] or 0))
    total_tax_base = Decimal(str(agg["total_tax_base"] or 0))
    total_family = Decimal(str(agg["total_family"] or 0))
    total_sev_disabled = Decimal(str(agg["total_sev_disabled"] or 0))
    total_newlywed = Decimal(str(agg["total_newlywed"] or 0))
    total_mother_of_four = Decimal(str(agg["total_mother_of_four"] or 0))
    headcount = int(agg["headcount"])

    # SZJA-előleg cég-szinten:
    #   alap = adóalap-aggregátum
    #   csökkentő = az összes adójellegű kedvezmény × 15%
    total_credits = (total_family + total_sev_disabled
                     + total_newlywed + total_mother_of_four)
    szja_gross = (total_tax_base * SZJA_RATE)
    szja = max(Decimal("0"), szja_gross - total_credits * SZJA_RATE)
    szja = szja.quantize(Decimal("1"))

    tbj = (total_gross * TBJ_RATE).quantize(Decimal("1"))
    szocho = (total_gross * SZOCHO_RATE).quantize(Decimal("1"))

    lines = [
        NavPaymentLine(
            item=NAV_SZJA,
            base_amount=total_tax_base,
            rate_percent=Decimal("15"),
            amount=szja,
        ),
        NavPaymentLine(
            item=NAV_TBJ,
            base_amount=total_gross,
            rate_percent=Decimal("18.5"),
            amount=tbj,
        ),
        NavPaymentLine(
            item=NAV_SZHO,
            base_amount=total_gross,
            rate_percent=Decimal("13"),
            amount=szocho,
        ),
    ]

    return NavPaymentSummary(
        company_name=crow["name"],
        company_tax_number=crow["tax_number"] or "",
        period_year=year,
        period_month=month,
        deadline=nav_deadline(year, month),
        headcount=headcount,
        lines=lines,
        total_amount=szja + tbj + szocho,
        employee_burden=szja + tbj,
        employer_burden=szocho,
    )

"""Egyszerűsített foglalkoztatás (EFO) bérszámfejtő motor.

Külön a normál `payroll_engine.py`-tól, mert az EFO-szabályrendszer
teljesen különálló mechanika:

  - A munkáltató **napi átalány közteher**-t fizet (NEM 13 % szocho),
    munka-típus szerint differenciálva.
  - A munkavállaló **NEM fizet TBJ-t**, **NEM fizet SZJA-előleget**
    a mentesített keretösszegig.
  - A bevallás nem a 2608M-en megy, hanem **T1042E** nyomtatványon,
    a munkavégzés MEGKEZDÉSE előtt.
  - Éves napkorlát (alkalmi: 120, mezőgazdasági: 210, turisztikai: 120)
    munkavállalónként követendő.

A 2026.01.01 hatályos szabály-rendszer alapján (2010. évi LXXV. tv. módosítása).

A jelen modul:
  - Számolja a munkáltatói közteher-t napi szinten, munka-típus alapján
  - Számolja a mentesített keretösszeget (szakképzettség-szint szerint)
  - Számolja a bruttó bért, és figyelmeztet, ha túllépi a keretösszeget
  - Figyelmezet, ha az éves napkorlát közelít vagy túllép
  - Becsült nyugellátás-alapot számol (lásd a `pension_accrual_base`
    field-et és a hozzá tartozó disclaimer-t)

NEM része ennek a modulnak:
  - T1042E NAV-bevallás generálás (hivatalos kitöltési útmutató kell hozzá)
  - Az SZJA-bevallás logikája, ha a keretösszeget túllépik (jelenleg
    figyelmeztetés-szinten)

A teljes EFO-flow (bejelentés → számfejtés → bevallás) bérszakértői
konzultációt igényel a launch előtt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum

from .payroll_engine import TaxConstantKind, TaxConstants


# ============================================================================
# EFO munka-típus enum
# ============================================================================

class EfoKind(str, Enum):
    """EFO foglalkoztatás-típus. A NAV nem külön `employment_kind`-ra teszi,
    hanem a 2010. évi LXXV. tv. szerinti sub-classifikálás."""
    MEZOGAZD_IDENYMUNKA_1_120 = "mezogazd_idenymunka_1_120"      # 1-120. naptári nap
    MEZOGAZD_IDENYMUNKA_121_210 = "mezogazd_idenymunka_121_210"  # 121-210. naptári nap
    TURISZTIKAI_IDENYMUNKA = "turisztikai_idenymunka"
    ALKALMI_MUNKA = "alkalmi_munka"
    FILMIPARI_STATISZTA = "filmipari_statiszta"


class EfoSkillLevel(str, Enum):
    """A mentesített keretösszeg eltér a szakképzettség-szint szerint."""
    UNSKILLED = "unskilled"  # szakképzettséget nem igénylő, napi 19 305 Ft 2026-ban
    SKILLED = "skilled"      # szakképzettséget igénylő, napi 22 308 Ft 2026-ban


# ============================================================================
# Bemenet / kimenet dataclass-ok
# ============================================================================

@dataclass
class EfoInput:
    """Egy EFO-munkavállaló egy bevallási-időszakos számfejtés bemenete.

    Tipikus időszak: egy hónap, egy munkáltató, egy munkavállaló.
    """
    period_year: int
    period_month: int
    efo_kind: EfoKind
    skill_level: EfoSkillLevel = EfoSkillLevel.UNSKILLED
    # Napszám az adott bevallási időszakban (hány napot dolgozott most).
    days_worked: int = 0
    # Bruttó bér / nap (a munkáltató és a dolgozó megállapodása).
    # A NAV előírja, hogy a minimum órabér (1 578 / 1 866 Ft) napi 8 órára
    # vetítve legalább elérje a min.bér-arányos összeget.
    daily_gross_wage: Decimal = Decimal("0")
    # Az év elejétől halmozott EFO-napok száma a dolgozónak (a napkorlát-
    # ellenőrzéshez). Ezt a hívónak kell az employment-rekordból összegyűjteni.
    days_used_ytd_before: int = 0
    # 2026 minimálbér (a közteher-számolás alapja).
    # Default-ként 0; a hívónak be kell tölteni a tax_constants-ból.
    minimum_wage_monthly: Decimal = Decimal("0")


@dataclass
class EfoResult:
    """Egy EFO-számfejtés eredménye."""
    # Munkáltatói közteher: napi átalány × ledolgozott napok
    daily_kozteher: Decimal = Decimal("0")
    total_kozteher: Decimal = Decimal("0")

    # Bruttó kifizetés
    total_gross_wage: Decimal = Decimal("0")

    # Mentesített keret-számolás
    daily_exempt_cap: Decimal = Decimal("0")
    total_exempt_cap: Decimal = Decimal("0")
    # Mennyi a keret feletti rész — utólag SZJA-bevallandó az MUNKAVÁLLALÓNAK
    # (NEM az EFO-bérlapon kell levonni!)
    over_cap_taxable_amount: Decimal = Decimal("0")

    # Becsült nyugellátás-alap (per nap × ledolgozott napok)
    # FIGYELEM: ez heurisztikus számítás a 2026-os új szabály szerint,
    # NAV-hivatalos képlet még nem jelent meg részletesen.
    pension_accrual_base_estimated: Decimal = Decimal("0")

    # Net payable a munkavállalónak (bruttó, mert EFO-ban TBJ és SZJA nincs)
    net_payable: Decimal = Decimal("0")

    # Diagnosztika
    warnings: list[str] = field(default_factory=list)


# ============================================================================
# A motor maga
# ============================================================================

def Q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def Q0(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


# A munka-típus → közteher-konstans-leképzés
_KIND_TO_KOZTEHER_CONSTANT: dict[EfoKind, TaxConstantKind] = {
    EfoKind.MEZOGAZD_IDENYMUNKA_1_120: TaxConstantKind.EFO_KOZTEHER_MEZOGAZD_1_120_PCT,
    EfoKind.MEZOGAZD_IDENYMUNKA_121_210: TaxConstantKind.EFO_KOZTEHER_MEZOGAZD_121_210_PCT,
    EfoKind.TURISZTIKAI_IDENYMUNKA: TaxConstantKind.EFO_KOZTEHER_TURISZTIKAI_PCT,
    EfoKind.ALKALMI_MUNKA: TaxConstantKind.EFO_KOZTEHER_ALKALMI_PCT,
    EfoKind.FILMIPARI_STATISZTA: TaxConstantKind.EFO_KOZTEHER_FILMIPARI_PCT,
}

# A munka-típus → éves napkorlát-konstans-leképzés (None ha nincs külön limit)
_KIND_TO_YEARLY_LIMIT_CONSTANT: dict[EfoKind, TaxConstantKind | None] = {
    EfoKind.MEZOGAZD_IDENYMUNKA_1_120: TaxConstantKind.EFO_YEARLY_MAX_DAYS_MEZOGAZD,
    EfoKind.MEZOGAZD_IDENYMUNKA_121_210: TaxConstantKind.EFO_YEARLY_MAX_DAYS_MEZOGAZD,
    EfoKind.TURISZTIKAI_IDENYMUNKA: TaxConstantKind.EFO_YEARLY_MAX_DAYS_TURISZTIKAI,
    EfoKind.ALKALMI_MUNKA: TaxConstantKind.EFO_YEARLY_MAX_DAYS_ALKALMI,
    EfoKind.FILMIPARI_STATISZTA: None,  # nincs explicit éves limit
}


def calculate_efo_pay_run(inp: EfoInput, tc: TaxConstants) -> EfoResult:
    """EFO bérszámfejtés egy bevallási-időszakra. Pure function."""
    result = EfoResult()

    if inp.days_worked <= 0:
        result.warnings.append("Nincs ledolgozott nap — nincs EFO-számfejtés.")
        return result

    if inp.minimum_wage_monthly <= 0:
        raise ValueError(
            "EFO-számfejtéshez minimum_wage_monthly meg kell adni "
            "(általában a tax_constants MINIMUM_WAGE_GROSS értéke)."
        )

    # ----- 1. Munkáltatói közteher -----
    # Konstans = decimális arányszám (pl. 0.0075 = 0.75%) × havi min.bér
    # → ebből napi átalány. A NAV-példák száz Ft-ra kerekítenek.
    kozteher_constant_key = _KIND_TO_KOZTEHER_CONSTANT[inp.efo_kind]
    kozteher_pct = tc.get(kozteher_constant_key)
    raw_daily = inp.minimum_wage_monthly * kozteher_pct
    # Száz Ft-ra kerekítés (a NAV tájékoztatóban szerepelő érték)
    result.daily_kozteher = (raw_daily / Decimal("100")).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    ) * Decimal("100")
    result.total_kozteher = Q0(result.daily_kozteher * Decimal(inp.days_worked))

    # ----- 2. Bruttó bér -----
    result.total_gross_wage = Q0(inp.daily_gross_wage * Decimal(inp.days_worked))

    # ----- 3. Mentesített keretösszeg -----
    if inp.skill_level == EfoSkillLevel.UNSKILLED:
        result.daily_exempt_cap = tc.get(TaxConstantKind.EFO_DAILY_EXEMPT_CAP_UNSKILLED)
    else:
        result.daily_exempt_cap = tc.get(TaxConstantKind.EFO_DAILY_EXEMPT_CAP_SKILLED)
    result.total_exempt_cap = Q0(result.daily_exempt_cap * Decimal(inp.days_worked))

    # Túllépés a kereten? Ha igen, a többletre a MUNKAVÁLLALÓNAK kell utólag SZJA-t
    # bevallani — az EFO-bérlapon NEM von a munkáltató.
    if result.total_gross_wage > result.total_exempt_cap:
        result.over_cap_taxable_amount = result.total_gross_wage - result.total_exempt_cap
        result.warnings.append(
            f"A bruttó bér ({result.total_gross_wage} Ft) meghaladja a {inp.days_worked} napos "
            f"mentesített keretet ({result.total_exempt_cap} Ft). A többlet "
            f"({result.over_cap_taxable_amount} Ft) után a MUNKAVÁLLALÓNAK kell utólag "
            f"SZJA-bevallást tennie (a munkáltató NEM vonja le)."
        )

    # ----- 4. Éves napkorlát-ellenőrzés -----
    yearly_limit_key = _KIND_TO_YEARLY_LIMIT_CONSTANT[inp.efo_kind]
    if yearly_limit_key is not None:
        yearly_limit = int(tc.get(yearly_limit_key))
        total_days_ytd = inp.days_used_ytd_before + inp.days_worked
        if total_days_ytd > yearly_limit:
            result.warnings.append(
                f"Éves EFO-napkorlát ({yearly_limit}) túllépve: {total_days_ytd} nap. "
                f"A többletre NEM EFO, hanem NORMÁL MUNKAVISZONY szabályai vonatkoznak. "
                f"Compliance-kockázat (NAV-bírság)."
            )
        elif total_days_ytd > yearly_limit * 0.9:
            result.warnings.append(
                f"Éves EFO-napkorlát közelít: {total_days_ytd}/{yearly_limit} nap (>90 %)."
            )

    # ----- 5. Nyugellátás-alap (becslés) -----
    # 2026-os új szabály: az EFO 2.1-8.4 % min.bér-arányos nyugellátás-alapot generál.
    # Heurisztikus képlet: a közteher-arány × 2.8 ≈ nyugellátás-alap-arány a min.bérből.
    # FIGYELEM: NAV-hivatalos képlet még nincs publikálva részletesen; ez a számítás
    # csak tájékoztató. A tényleges nyugellátás-alap a NAV-bevallás után derül ki.
    pension_pct = kozteher_pct * Decimal("2.8")
    pension_daily = Q0(inp.minimum_wage_monthly * pension_pct)
    result.pension_accrual_base_estimated = Q0(pension_daily * Decimal(inp.days_worked))

    # ----- 6. Net payable -----
    # EFO-ban a munkavállaló semmilyen levonást nem szenved (TBJ és SZJA nincs).
    # A nettó = bruttó.
    result.net_payable = result.total_gross_wage

    return result

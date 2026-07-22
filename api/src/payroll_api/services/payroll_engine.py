"""
Magyar bérszámfejtő rule engine — prototípus
=============================================

Cél: pure-function alapú, tesztelhető bérszámfejtő mag, ami a `tax_constants`
és a `wage_code` flag-ek alapján számol. A DB-ből csak adatot olvas; a
számolás teljesen pure (nincs DB-write), így könnyen tesztelhető és deterministic.

Használat:
    engine = PayrollEngine(tax_constants=..., wage_codes=...)
    result = engine.calculate(pay_run_input)

A számolási folyamat a magyar bér-jogszabályok által előírt sorrendet követi:
    1. Jövedelmek összegyűjtése (jogcímenként)
    2. Adóalapok képzése
    3. Kedvezmények alkalmazása (fix sorrendben)
    4. SZJA-előleg számítás
    5. Egyéni járulékok (családi járulékkedvezménnyel)
    6. Levonások (sorrend: gyerektartás → letiltás → ...)
    7. Foglalkoztatói járulékok
    8. Nettó kerekítés 5/10 Ft-ra
    9. Pay slip adatok generálása
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from datetime import date
from enum import Enum
from typing import Optional


# ============================================================================
# Adóalapú konstansok (TaxConstants megfelelője — DB-ből töltendő)
# ============================================================================

class TaxConstantKind(str, Enum):
    MINIMUM_WAGE_GROSS = "minimum_wage_gross"
    GUARANTEED_MINIMUM_WAGE_GROSS = "guaranteed_minimum_wage_gross"
    TAX_ADVANCE_RATE_PERCENT = "tax_advance_rate_percent"
    PENSION_CONTRIBUTION_RATE_PERCENT = "pension_contribution_rate_percent"
    HEALTH_INSURANCE_IN_KIND_RATE_PERCENT = "health_insurance_in_kind_rate_percent"
    HEALTH_INSURANCE_CASH_RATE_PERCENT = "health_insurance_cash_rate_percent"
    LABOR_MARKET_CONTRIBUTION_RATE_PERCENT = "labor_market_contribution_rate_percent"
    SZOCHO_RATE_PERCENT = "szocho_rate_percent"
    FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_1 = "family_allowance_per_eligible_child_1"
    FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_2 = "family_allowance_per_eligible_child_2"
    FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_3PLUS = "family_allowance_per_eligible_child_3plus"
    NEWLYWED_TAX_CREDIT_MONTHLY = "newlywed_tax_credit_monthly"
    SEVERELY_DISABLED_TAX_CREDIT_MONTHLY = "severely_disabled_tax_credit_monthly"
    # Cap-alapú adóalap-mentességek (Szja tv. 29/D §, 29/E §, 29/F §).
    # Mindhárom esetben `cap == 0` SENTINEL = NINCS plafon, teljes adóalap-mentesség.
    # NÉTAK (29/D §): mindig korlátlan, alapértelmezetten cap=0.
    # 30 év alatti anyák (29/E §): a 2026.01.01-i módosítás óta korlátlan-vita;
    #   a v1.0 SQL `ELLENŐRIZD` kommenttel 715 765 Ft cap-pel jött; bérszakértői
    #   konfirmáció után cap=0-ra állítható.
    # 25 év alatti fiatalok (29/F §): a hatályos szabály szerint cap-os.
    YOUNG_UNDER_25_TAX_EXEMPT_CAP_MONTHLY = "young_under_25_tax_exempt_cap_monthly"
    YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY = "young_mother_under_30_tax_exempt_cap_monthly"
    MOTHER_OF_FOUR_TAX_CREDIT_CAP_MONTHLY = "mother_of_four_tax_credit_cap_monthly"
    # 2025. évi XIV. tv. (2 gyermek) és XV. tv. (3 gyermek) szerinti anyák
    # kedvezménye 2026-tól. A 2 gyerm. kedv. életkor-kapuval indul:
    # 2026: 40 év alatt, 2027: 50 év alatt, 2028: 60 év alatt, 2029: mindenki.
    # Az életkor-szabályt a hívó értékeli (a flag csak akkor `True`, ha az
    # adott évre a jogosultság fennáll).
    MOTHER_OF_TWO_TAX_CREDIT_CAP_MONTHLY = "mother_of_two_tax_credit_cap_monthly"
    MOTHER_OF_THREE_TAX_CREDIT_CAP_MONTHLY = "mother_of_three_tax_credit_cap_monthly"
    # EFO (egyszerűsített foglalkoztatás, 2010. évi LXXV. tv. + 2026.01.01 hatályos módosítás).
    # A munkáltatói közteher munka-típus szerint differenciált, az értéke a minimálbér
    # százaléka — ezért a konstansok decimális arányszámként (0.0075 = 0.75 %) tárolódnak,
    # és a futtató kódnak kell `× min_wage`-ből napi Ft-os értéket számolnia.
    EFO_KOZTEHER_MEZOGAZD_1_120_PCT = "efo_kozteher_mezogazd_1_120_pct"
    EFO_KOZTEHER_MEZOGAZD_121_210_PCT = "efo_kozteher_mezogazd_121_210_pct"
    EFO_KOZTEHER_TURISZTIKAI_PCT = "efo_kozteher_turisztikai_pct"
    EFO_KOZTEHER_ALKALMI_PCT = "efo_kozteher_alkalmi_pct"
    EFO_KOZTEHER_FILMIPARI_PCT = "efo_kozteher_filmipari_pct"
    EFO_DAILY_EXEMPT_CAP_UNSKILLED = "efo_daily_exempt_cap_unskilled"
    EFO_DAILY_EXEMPT_CAP_SKILLED = "efo_daily_exempt_cap_skilled"
    EFO_YEARLY_MAX_DAYS_MEZOGAZD = "efo_yearly_max_days_mezogazd"
    EFO_YEARLY_MAX_DAYS_TURISZTIKAI = "efo_yearly_max_days_turisztikai"
    EFO_YEARLY_MAX_DAYS_ALKALMI = "efo_yearly_max_days_alkalmi"
    # Vht. dinamikus mentesített összeg (2025. évi XVI. tv. 6-7. §, 2025.07.01-től).
    # Min.bér 60% nettó értéke. 2025: 116 029 Ft, 2026: kiszámítani a 322 800 Ft × 0.60 × 0.665.
    # A végrehajtás-tartalmú levonás után a dolgozónak legalább ennyi nettó marad.
    VHT_NET_EXEMPT_LIMIT = "vht_net_exempt_limit"
    # Anyák éves szocho-cap (Szocho-tv. 1. § (5) bek. + 2025. évi anyák kedv.).
    # A 2/3/4 gyermekes anyák a 13% szocho ALÓL is mentesek a kedvezmény alapját
    # képező jövedelemre, AMÍG az éves halmozott összeg nem haladja meg a
    # mindenkori minimálbér 24-szeresét (2026-ban: 34 356 720 Ft = 322 800 × 24
    # nagyjából, illetve a "havi átlagkereset négyszeresének"-formátum-egyezés
    # alapján). A cap fölött a többletre 13% szocho fizetendő.
    MOTHERLY_YEARLY_SZOCHO_CAP = "motherly_yearly_szocho_cap"
    # Munkába járás (39/2010. Korm. rend.) és mobilitási lakhatási támogatás
    # (Szja tv. 1. sz. melléklet 9.7 pont). 2026.
    COMMUTE_KM_MIN_MANDATORY_HUF = "commute_km_min_mandatory_huf"
    COMMUTE_KM_MAX_EXEMPT_HUF = "commute_km_max_exempt_huf"
    MOBILITY_HOUSING_FIRST_24MO_PCT = "mobility_housing_first_24mo_pct"
    MOBILITY_HOUSING_SECOND_24MO_PCT = "mobility_housing_second_24mo_pct"
    MOBILITY_HOUSING_FOLLOWUP_12MO_PCT = "mobility_housing_followup_12mo_pct"
    SZEP_CARD_YEARLY_CAP_HUF = "szep_card_yearly_cap_huf"
    ROUNDING_UNIT = "rounding_unit"
    STANDARD_MONTHLY_WORKHOURS = "standard_monthly_workhours"


@dataclass(frozen=True)
class TaxConstants:
    """Hatályos adójogi konstansok egy adott időpontra."""
    valid_for: date
    values: dict[TaxConstantKind, Decimal]

    def get(self, kind: TaxConstantKind) -> Decimal:
        if kind not in self.values:
            raise ValueError(f"Hiányzó tax constant: {kind} ({self.valid_for}-ra)")
        return self.values[kind]


# ============================================================================
# Jogcím (wage_code) — paraméter-csomag
# ============================================================================

class WageCodeGroup(str, Enum):
    REGULAR_INCOME = "regular_income"
    OVERTIME_SUPPLEMENT = "overtime_supplement"
    NON_REGULAR_INCOME = "non_regular_income"
    OTHER_TAXABLE_PAYMENT = "other_taxable_payment"
    NON_TAXABLE_PAYMENT = "non_taxable_payment"
    WITHHOLDING_TAX_INCOME = "withholding_tax_income"
    COMMISSION_FEE = "commission_fee"
    DEDUCTION = "deduction"


class TaxationKind(str, Enum):
    CONSOLIDATED = "consolidated"
    WITHHOLDING = "withholding"
    TAX_EXEMPT = "tax_exempt"


class Regularity(str, Enum):
    REGULAR = "regular"
    NON_REGULAR = "non_regular"
    TAX_EXEMPT = "tax_exempt"


@dataclass(frozen=True)
class WageCode:
    """A jogcím-paraméterek pure adat-objektum változata."""
    code: str
    name: str
    group: WageCodeGroup
    rate_percent: Decimal = Decimal("100")
    tax_base_percent: Decimal = Decimal("100")
    is_pro_rated: bool = True
    taxation_kind: TaxationKind = TaxationKind.CONSOLIDATED
    regularity: Regularity = Regularity.REGULAR
    # adóalap és járulék-flag-ek
    applies_szocho: bool = False
    applies_pension_contribution: bool = False
    applies_health_insurance_in_kind: bool = False
    applies_health_insurance_cash: bool = False
    applies_labor_market_contribution: bool = False
    is_payable: bool = True
    is_deductible_from_payable: bool = False


# ============================================================================
# Számfejtés bemenetei és kimenetei
# ============================================================================

@dataclass
class IncomeItem:
    wage_code: WageCode
    original_amount: Decimal
    hours: Optional[Decimal] = None     # órás jogcímnél


@dataclass
class DeductionItem:
    wage_code: WageCode
    fixed_amount: Optional[Decimal] = None
    percent_of_net: Optional[Decimal] = None
    priority: int = 100


@dataclass
class FamilyAllowance:
    eligible_count: int                      # kedvezményezettek
    non_eligible_count: int = 0              # nem kedvezményezett (de eltartott)
    decline_contribution_credit: bool = False  # ha "nem kéri"


@dataclass
class PersonalCredits:
    severely_disabled: bool = False
    newlywed: bool = False
    young_under_25: bool = False
    young_mother_under_30: bool = False
    mother_of_four: bool = False
    # 2025. évi XIV. tv. (2 gyerm.) + XV. tv. (3 gyerm.) — 2026.01.01-től.
    # A 2 gyerm. kedv. életkor-kapus: 2026 → 40 év alatt, 2027 → 50, 2028 → 60,
    # 2029 → mindenki. A hívó (pay_run_service) értékeli a jogosultságot.
    mother_of_two: bool = False
    mother_of_three: bool = False


@dataclass
class PayRunInput:
    period_year: int
    period_month: int
    incomes: list[IncomeItem]
    deductions: list[DeductionItem] = field(default_factory=list)
    family_allowance: Optional[FamilyAllowance] = None
    personal_credits: PersonalCredits = field(default_factory=PersonalCredits)
    workdays_in_month: int = 21
    worked_days: int = 21
    paid_absence_days: Decimal = Decimal("0")    # pl. szabadság-napok
    sick_leave_days_used_ytd: int = 0
    # CSED / GYED / ÖFD adómentesség (2025. évi XVI. tv. 1. §, 2025.07.01-től).
    # A folyósító szerv (TB-kifizetőhely vagy MÁK) az ellátás kifizetésekor
    # AUTOMATIKUSAN érvényesíti — NEM kell adóelőleg-nyilatkozat. Ha a
    # munkáltató saját kifizetőhelyet üzemeltet és ő folyósítja a CSED/GYED/ÖFD-t,
    # ide kell beírni az adott havi ellátás-összeget. A teljes összeg
    # adómentes (cap NÉLKÜL).
    csed_gyed_ofd_amount: Decimal = Decimal("0")
    # Anyák éves szocho-mentessége — a tárgyév elejétől halmozott szocho-mentes
    # jövedelem összege ZÁRT időszakra (a hívó tartja nyilván). A motor az új havi
    # szocho-alapot ehhez hozzáadva ellenőrzi, hogy elérik-e a 2026-os 34 356 720 Ft-os
    # éves cap-et — ha igen, a többletre a normál 13% szocho fizetendő. Csak akkor
    # vesszük figyelembe, ha a dolgozó valamelyik anyák-kedvezményével érintett
    # (mother_of_two / mother_of_three / mother_of_four).
    motherly_szocho_cap_used_ytd: Decimal = Decimal("0")
    # Bértábla-validáció — ha a hívó átadja a tervezett havi alapbért és a
    # `requires_skilled_minimum`-ot is, az engine `warnings`-ba sort tesz, ha
    # a beadott jövedelem-alap kevesebb a min.bérnél (vagy garantált bm.-nél).
    # 0 = nincs validáció.
    expected_base_wage_for_validation: Decimal = Decimal("0")
    # Jogviszony-típus a járulékfizetés-szabályozáshoz. Default a leggyakoribb eset.
    # A `nyugdijas_alkalmazott` saját jogú nyugdíjas: Tbj. szerint MENTES minden
    # egyéni járulék és szocho alól. EFO-hoz külön az `efo_engine.py` modult kell
    # használni — nem a normál pay_run-ágon megy.
    employment_kind: str = "foglalkozas_fo"
    # Megbízási költséghányad (Szja 17. § (3) b). HA megadva (> 0), az SZJA-alap
    # a `bruttó × (1 - cost_share_pct/100)` képlettel csökken — a megbízott
    # nyilatkozata szerint választható 10% átalány vagy tételes elszámolás.
    # Csak akkor van értelme, ha `employment_kind == "megbizas"` — más jogviszonynál
    # nem használt.
    cost_share_pct: Decimal = Decimal("0")
    # Egyéni vállalkozó (EV) — főfoglalkozású-e (Tbj. 6. § + 31. §).
    # Ha True és `employment_kind in ('egyeni_vallalkozo', 'eva_vallalkozo')`,
    # a járulékalap **minimum** a min.bér 112.5 %-a, akkor is, ha a kivett
    # jövedelem ennél kevesebb. (Garantált bérminimum-igényű tevékenységnél
    # a hívó adja át a `requires_skilled_minimum=True`-t — akkor a garantált
    # bérminimum × 112.5 % a minimum.)
    # Mellékállású EV (False) csak a tényleges kivét után fizet.
    is_self_employed_primary: bool = False
    requires_skilled_minimum: bool = False


@dataclass
class PayRunResult:
    # bevételek
    wage_income: Decimal = Decimal("0")
    non_regular_income: Decimal = Decimal("0")
    in_kind_benefit: Decimal = Decimal("0")
    consolidated_income: Decimal = Decimal("0")
    # adóalap
    consolidated_tax_base: Decimal = Decimal("0")
    # kedvezmények — adóalap-csökkentő tételek, alkalmazási sorrendben
    young_mother_under_30_credit: Decimal = Decimal("0")   # Szja + 2025. évi XIII. tv. — cap=0=teljes 2026
    mother_of_four_credit: Decimal = Decimal("0")          # NÉTAK (Szja 29/D §) — teljes mentesség
    mother_of_three_credit: Decimal = Decimal("0")         # 2025. évi XV. tv. — cap-os
    mother_of_two_credit: Decimal = Decimal("0")           # 2025. évi XIV. tv., 40 év alatti 2026-ban
    young_under_25_credit: Decimal = Decimal("0")          # Szja 29/F §, cap-os
    severely_disabled_credit: Decimal = Decimal("0")
    newlywed_credit: Decimal = Decimal("0")
    family_allowance_used: Decimal = Decimal("0")
    family_contribution_credit_used: Decimal = Decimal("0")
    csed_gyed_ofd_credit: Decimal = Decimal("0")           # 2025. évi XVI. tv. — TB-ellátás adómentessége
    other_credits: Decimal = Decimal("0")                  # egyéb aggregált kedvezmények
    # SZJA
    total_tax_advance: Decimal = Decimal("0")
    withheld_tax_advance: Decimal = Decimal("0")
    # egyéni járulékok
    # 2020.07.01-től (2019. évi CXXII. tv. — Tbj.) a korábbi külön nyugdíj- (10%),
    # természetbeni (4%) és pénzbeli (3%) egészségbiztosítási, valamint
    # munkaerőpiaci (1,5%) járulék EGYSÉGES, 18,5%-os társadalombiztosítási
    # járulékká olvadt össze. Az alábbi négy mező a TB-járulék belső
    # részösszetevőit tartja (megjelenítés/jelentés célból); az
    # adójogilag releváns érték a `social_security_contribution` (a négy összege),
    # és a családi járulékkedvezmény is a TELJES 18,5%-ra jár (lásd lentebb).
    pension_contribution: Decimal = Decimal("0")
    health_insurance_in_kind: Decimal = Decimal("0")
    health_insurance_cash: Decimal = Decimal("0")
    labor_market_contribution: Decimal = Decimal("0")
    # Egységes társadalombiztosítási járulék (18,5%) — a négy részösszetevő összege
    # a családi járulékkedvezmény érvényesítése UTÁN (a ténylegesen levont összeg).
    social_security_contribution: Decimal = Decimal("0")
    # foglalkoztatói
    szocho: Decimal = Decimal("0")
    # nettó
    total_deductions: Decimal = Decimal("0")
    rounding_5_10: Decimal = Decimal("0")
    net_payable: Decimal = Decimal("0")
    # Anyák szocho-mentessége — tárgyhavi felhasznált cap-rész (a hívó YTD-be
    # akkumulálja a következő hónapra).
    motherly_szocho_cap_used_this_month: Decimal = Decimal("0")
    # diagnosztika
    warnings: list[str] = field(default_factory=list)


# ============================================================================
# A motor maga
# ============================================================================

def Q2(value: Decimal) -> Decimal:
    """Két tizedesre kerekít (banki mód)."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_pay_run(inp: PayRunInput, tc: TaxConstants) -> PayRunResult:
    """
    Számfejtés egy jogviszonyra, egy hónapra. Pure function.
    """
    result = PayRunResult()

    # ----- 1. Jövedelmek összegyűjtése -----
    # "Számolt" oszlop: az eredeti × rate × esetleg időarányosítás
    # "Adóalap": számolt × tax_base_percent
    pro_rate = (
        Decimal(inp.worked_days) / Decimal(inp.workdays_in_month)
        if inp.workdays_in_month > 0 else Decimal("1")
    )

    consolidated_tax_base = Decimal("0")

    for item in inp.incomes:
        wc = item.wage_code
        # rate-szel korrigált összeg
        calculated = item.original_amount * wc.rate_percent / Decimal("100")
        # időarányosítás
        if wc.is_pro_rated and pro_rate < 1:
            calculated = calculated * pro_rate
        calculated = Q2(calculated)
        # adóalap
        tax_base = Q2(calculated * wc.tax_base_percent / Decimal("100"))

        # csoportonkénti aggregáció
        if wc.group == WageCodeGroup.REGULAR_INCOME:
            result.wage_income += calculated
        elif wc.group == WageCodeGroup.NON_REGULAR_INCOME:
            result.non_regular_income += calculated
        elif wc.group == WageCodeGroup.OVERTIME_SUPPLEMENT:
            result.wage_income += calculated  # rendszeres kategória
        elif wc.group == WageCodeGroup.OTHER_TAXABLE_PAYMENT and not wc.is_payable:
            result.in_kind_benefit += calculated  # SZÉP-kártya, étkezési stb.

        # SZJA-alap (csak az összevontan adózó tételekből)
        if wc.taxation_kind == TaxationKind.CONSOLIDATED:
            consolidated_tax_base += tax_base

    result.consolidated_income = result.wage_income + result.non_regular_income
    result.consolidated_tax_base = Q2(consolidated_tax_base)

    # ----- 1.4. Bértábla-validáció — figyelmeztetés a min.bér alatt -----
    # Ha a hívó megadta a tervezett alapbért, ellenőrizzük, hogy nem alacsonyabb-e
    # a hatályos minimálbérnél (vagy garantált bérminimumnál szakképzettség igényűre).
    # Ez NEM blocking — csak warning, mert speciális jogviszonyok (részmunkaidő,
    # egyszerűsített) esetén értelmes lehet alacsonyabb összeg.
    if inp.expected_base_wage_for_validation > 0:
        try:
            min_wage_to_check = (
                tc.get(TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS)
                if inp.requires_skilled_minimum
                else tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS)
            )
            if inp.expected_base_wage_for_validation < min_wage_to_check:
                kind_label = "garantált bérminimum" if inp.requires_skilled_minimum else "minimálbér"
                result.warnings.append(
                    f"Bértábla-figyelmeztetés: a beadott alapbér "
                    f"({inp.expected_base_wage_for_validation:,.0f} Ft) "
                    f"kevesebb mint a hatályos {kind_label} "
                    f"({min_wage_to_check:,.0f} Ft). Részmunkaidős "
                    f"jogviszonynál arányos érték, egyébként ellenőrizendő."
                    .replace(",", " ")
                )
        except ValueError:
            pass  # ha a constant nincs betöltve, csendben kihagyjuk

    # ----- 1.5. Megbízási költséghányad (Szja 17. § (3) b) -----
    # Ha a dolgozó megbízási jogviszonyban van és élt a 10% átalány vagy a
    # tételes költséghányad választásával, az adóalap csökken bruttó × (1 - %/100)
    # képlet szerint. A tényleges választást a megbízott nyilatkozata határozza
    # meg — a hívó adja át a `cost_share_pct` mezővel.
    if inp.cost_share_pct > 0 and inp.employment_kind == "megbizas":
        share_factor = Decimal("1") - inp.cost_share_pct / Decimal("100")
        result.consolidated_tax_base = Q2(result.consolidated_tax_base * share_factor)
        result.warnings.append(
            f"Megbízási költséghányad {inp.cost_share_pct} % alkalmazva — "
            f"SZJA-alap csökkentve (Szja 17. § (3) b)."
        )

    # ----- 2. Kedvezmények — fix alkalmazási sorrend! -----
    # Hatályos sorrend a NAV 2026-os tájékoztatója szerint:
    #   1. 30 év alatti anyák kedvezménye    (2026.01.01-től minden mást MEGELŐZ)
    #   2. NÉTAK (4+ gyermekes anyák)         (teljes mentesség)
    #   3. 25 év alatti fiatalok kedvezménye  (cap-os adóalap-mentesség)
    #   4. Súlyosan fogyatékos kedvezmény     (cap-os adóalap-csökkentés)
    #   5. Első házasok kedvezménye           (cap-os adóalap-csökkentés)
    #   6. Családi kedvezmény                 (utolsó, mert ennek van járulékkedv-átvezetése)
    #
    # FIGYELEM — `cap == 0` SENTINEL: mind a 3 cap-os kedvezménynél (NÉTAK,
    # young_mother_under_30, young_under_25) a `cap == 0` érték "NINCS PLAFON =
    # teljes adóalap-mentesség" jelentésű. Ez azért fontos, mert:
    #   - A NÉTAK (Szja 29/D §) jogszabály szerint mindig korlátlan.
    #   - A 30 év alatti anyák kedvezménye (Szja tv. + 2025. évi XIII. tv.,
    #     2026.01.01-től hatályos): a teljes bérjövedelem adómentes, cap NÉLKÜL.
    #     A `sql/020_young_mother_2026_uncapped.sql` migráció állítja a 2026-os
    #     cap-et 0-ra.
    #   - A 25 év alatti fiatalok kedvezménye (Szja 29/F §): a hatályos szabály
    #     szerint cap-os, de a sentinel itt is működik a rugalmasságért.
    remaining_tax_base = result.consolidated_tax_base

    def _apply_capped_credit(remaining: Decimal, cap: Decimal) -> Decimal:
        """A `cap == 0` jelentése: nincs plafon → teljes maradék adóalap-mentesség."""
        if cap == 0:
            return max(Decimal("0"), remaining)
        return min(remaining, cap)

    # 0. CSED / GYED / ÖFD adómentessége (2025. évi XVI. tv. 1. §, 2025.07.01-től).
    #    Speciális kedvezmény: az ellátás teljes összege adómentes, plafon nélkül.
    #    Az automatikus érvényesítés a folyósító szerv dolga, de ha a munkáltató
    #    a saját kifizetőhelyén folyósítja, az engine itt is érvényesíti.
    #    Sorrend-független — az ellátás-összeget vonja le az adóalapból.
    if inp.csed_gyed_ofd_amount > 0:
        used = min(remaining_tax_base, inp.csed_gyed_ofd_amount)
        result.csed_gyed_ofd_credit = Q2(used)
        remaining_tax_base = max(Decimal("0"), remaining_tax_base - used)

    # 1. 30 év alatti anyák kedvezménye (Szja tv. + 2025. évi XIII. tv.,
    #    2026.01.01-től cap nélkül).
    if inp.personal_credits.young_mother_under_30:
        cap = tc.get(TaxConstantKind.YOUNG_MOTHER_UNDER_30_TAX_EXEMPT_CAP_MONTHLY)
        used = _apply_capped_credit(remaining_tax_base, cap)
        result.young_mother_under_30_credit = Q2(used)
        remaining_tax_base = max(Decimal("0"), remaining_tax_base - used)

    # 2. NÉTAK — négy és többgyermekes anyák kedvezménye (Szja 29/D §).
    if inp.personal_credits.mother_of_four and remaining_tax_base > 0:
        cap = tc.get(TaxConstantKind.MOTHER_OF_FOUR_TAX_CREDIT_CAP_MONTHLY)
        used = _apply_capped_credit(remaining_tax_base, cap)
        result.mother_of_four_credit = Q2(used)
        remaining_tax_base = max(Decimal("0"), remaining_tax_base - used)

    # 3. Három gyermeket nevelő anyák kedvezménye (2025. évi XV. tv.).
    if inp.personal_credits.mother_of_three and remaining_tax_base > 0:
        cap = tc.get(TaxConstantKind.MOTHER_OF_THREE_TAX_CREDIT_CAP_MONTHLY)
        used = _apply_capped_credit(remaining_tax_base, cap)
        result.mother_of_three_credit = Q2(used)
        remaining_tax_base = max(Decimal("0"), remaining_tax_base - used)

    # 4. Két gyermeket nevelő anyák kedvezménye (2025. évi XIV. tv.).
    # ÉLETKOR-KAPU: 2026: 40 év alatt, 2027: 50 alatt, 2028: 60 alatt, 2029: mindenki.
    # A hívó (`pay_run_service`) értékeli a jogosultságot az életkor + tárgyév
    # alapján, és csak akkor adja a `mother_of_two=True` flag-et, ha az adott
    # évben a 2 gyerm. anya jogosult.
    if inp.personal_credits.mother_of_two and remaining_tax_base > 0:
        cap = tc.get(TaxConstantKind.MOTHER_OF_TWO_TAX_CREDIT_CAP_MONTHLY)
        used = _apply_capped_credit(remaining_tax_base, cap)
        result.mother_of_two_credit = Q2(used)
        remaining_tax_base = max(Decimal("0"), remaining_tax_base - used)

    # 5. 25 év alatti fiatalok kedvezménye (Szja 29/F §).
    if inp.personal_credits.young_under_25 and remaining_tax_base > 0:
        cap = tc.get(TaxConstantKind.YOUNG_UNDER_25_TAX_EXEMPT_CAP_MONTHLY)
        used = _apply_capped_credit(remaining_tax_base, cap)
        result.young_under_25_credit = Q2(used)
        remaining_tax_base = max(Decimal("0"), remaining_tax_base - used)

    # 4. Súlyos fogyatékos
    if inp.personal_credits.severely_disabled:
        cred = tc.get(TaxConstantKind.SEVERELY_DISABLED_TAX_CREDIT_MONTHLY)
        result.severely_disabled_credit = cred

    # 5. Első házasok
    if inp.personal_credits.newlywed:
        cred = tc.get(TaxConstantKind.NEWLYWED_TAX_CREDIT_MONTHLY)
        result.newlywed_credit = cred

    # 6. Családi kedvezmény (legutoljára, mert ennek van járulékkedvezmény-átvezetése)
    if inp.family_allowance and inp.family_allowance.eligible_count > 0:
        per_child = _family_allowance_per_child(inp.family_allowance.eligible_count, tc)
        result.family_allowance_used = per_child * inp.family_allowance.eligible_count

    # SZJA-alap csökkentés (a kedvezmények SZJA-alapot csökkentenek, nem közvetlenül adót!)
    # FIGYELEM: Magyar adójogban a családi kedvezmény az ADÓALAPBÓL vonódik, nem az adóból.
    # A NÉTAK + 30-alatti-anyák + 25-alatti-fiatalok már a `remaining_tax_base`-ben
    # vannak; a maradék 3 itt vonódik le.
    tax_base_after_credits = (
        remaining_tax_base
        - result.severely_disabled_credit
        - result.newlywed_credit
        - result.family_allowance_used
    )
    if tax_base_after_credits < 0:
        # Ha mínusz, akkor a maradék "családi járulékkedvezményként" érvényesíthető
        unused_family = -tax_base_after_credits
        result.family_contribution_credit_used = Q2(min(
            unused_family,
            result.family_allowance_used  # csak a családi kedvezményt veheti vissza
        ))
        # A többi kedvezmény (súlyos fog., újházasok, NÉTAK, fiatalok) nem tehető át járulékkedvezménybe
        tax_base_after_credits = Decimal("0")

    # ----- 3. SZJA-előleg -----
    tax_rate = tc.get(TaxConstantKind.TAX_ADVANCE_RATE_PERCENT) / Decimal("100")
    result.total_tax_advance = Q2(tax_base_after_credits * tax_rate)
    result.withheld_tax_advance = result.total_tax_advance

    # ----- 4. Egyéni járulékok (a járulékalapból) -----
    # Egyszerűsítve: a járulékalap = wage_income (a rate × tax_base_percent után, járulékos jogcímeknél)
    # TELJES verzióban tételenként kellene gyűjteni az `applies_*` flag-ek alapján.
    contribution_base = result.wage_income + result.non_regular_income

    # Főfoglalkozású egyéni vállalkozó: Tbj. 6. § + 31. § szerint a járulékalap
    # MINIMUM a min.bér (vagy garantált bm. a középfokú végzettséget igénylő
    # tevékenységnél), akkor is, ha a kivett jövedelem ennél kevesebb.
    # Mellékállású EV esetén ez a felülírás NEM alkalmazódik.
    # 2026.01.01-től MEGSZŰNT a 112,5 %-os szorzó: a minimum tb-járulék- ÉS
    # szocho-alap egységesen a minimálbér/gar. bm. 100 %-a (forrás: NAV — „nem
    # kell már alkalmazni a 112,5 százalékos szorzót"). ≤2025-re marad a 112,5 %.
    is_ev = inp.employment_kind in ("egyeni_vallalkozo", "eva_vallalkozo")
    if is_ev and inp.is_self_employed_primary:
        if inp.requires_skilled_minimum:
            min_base = tc.get(TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS)
        else:
            min_base = tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS)
        ev_multiplier = Decimal("1") if inp.period_year >= 2026 else Decimal("1.125")
        ev_min_contribution_base = (min_base * ev_multiplier).quantize(Decimal("1"))
        if contribution_base < ev_min_contribution_base:
            contribution_base = ev_min_contribution_base
            pct = "100" if inp.period_year >= 2026 else "112.5"
            result.warnings.append(
                f"Főfoglalkozású EV: járulékalap a min.bér {pct} %-ára emelve "
                f"({ev_min_contribution_base} Ft). Tbj. 6. § + 31. §."
            )

    # Tartós megbízási jogviszony (2026.01.01-től): a biztosítottság a megbízás
    # teljes időtartamára fennáll, és a járulékalap (tb-járulék ÉS szocho — azonos
    # alap) havi MINIMUMa a minimálbér 30 %-a (2026: 322 800 × 30 % = 96 840 Ft).
    # Ha a tényleges díj ennél kevesebb, a 30 %-os minimumot kell alapul venni (floor).
    # (Töredékhónap napi arányosítása — napi = 30 %·min.bér/30 — további finomítás,
    # amely jogviszony-napok inputot igényel; teljes hónapra a havi minimum áll.)
    if inp.employment_kind == "tartos_megbizas":
        min_wage = tc.get(TaxConstantKind.MINIMUM_WAGE_GROSS)
        ltc_min_base = (min_wage * Decimal("0.30")).quantize(Decimal("1"))
        if contribution_base < ltc_min_base:
            contribution_base = ltc_min_base
            result.warnings.append(
                f"Tartós megbízás: járulékalap a minimálbér 30 %-ára emelve "
                f"({ltc_min_base} Ft). Tbj. (2026.01.01-től)."
            )

    # Saját jogú nyugdíjas (Tbj. szerinti `nyugdijas_alkalmazott` jogviszony):
    # MENTES minden egyéni járulék és szocho alól. Egyedül a SZJA-t fizeti.
    # Ez fontos a 10% nyugdíj + 7% eb. + 1.5% labor market = 18.5% túlvonás
    # elkerüléséhez egy aktív nyugdíjasnál.
    is_pensioner = inp.employment_kind == "nyugdijas_alkalmazott"

    if is_pensioner:
        pension = Decimal("0")
        health_in_kind = Decimal("0")
        health_cash = Decimal("0")
        labor_market = Decimal("0")
    else:
        pension_rate = tc.get(TaxConstantKind.PENSION_CONTRIBUTION_RATE_PERCENT) / Decimal("100")
        health_in_kind_rate = tc.get(TaxConstantKind.HEALTH_INSURANCE_IN_KIND_RATE_PERCENT) / Decimal("100")
        health_cash_rate = tc.get(TaxConstantKind.HEALTH_INSURANCE_CASH_RATE_PERCENT) / Decimal("100")
        labor_market_rate = tc.get(TaxConstantKind.LABOR_MARKET_CONTRIBUTION_RATE_PERCENT) / Decimal("100")

        pension = Q2(contribution_base * pension_rate)
        health_in_kind = Q2(contribution_base * health_in_kind_rate)
        health_cash = Q2(contribution_base * health_cash_rate)
        labor_market = Q2(contribution_base * labor_market_rate)

    # Családi járulékkedvezmény: 2020.07.01 óta (egységes 18,5% TB-járulék) a
    # kedvezmény a TELJES társadalombiztosítási járulék erejéig érvényesíthető
    # (Tbj. 34. §). A levezetést részösszetevő-sorrendben tartjuk — nyugdíj →
    # term. eg.bizt. → pénzbeli eg.bizt. → MUNKAERŐPIACI —, de a kimerítés a
    # négy rész ÖSSZEGÉIG (18,5%) megy, nem áll meg 17%-nál. (Korábban a
    # munkaerőpiaci 1,5% kimaradt → nagy családoknál a kedvezmény alulvonódott
    # és a nettó túl alacsony volt.)
    family_credit_remaining = (
        result.family_contribution_credit_used * tax_rate
        if not (inp.family_allowance and inp.family_allowance.decline_contribution_credit)
        else Decimal("0")
    )
    if family_credit_remaining > 0:
        applied = min(pension, family_credit_remaining)
        pension -= applied
        family_credit_remaining -= applied
    if family_credit_remaining > 0:
        applied = min(health_in_kind, family_credit_remaining)
        health_in_kind -= applied
        family_credit_remaining -= applied
    if family_credit_remaining > 0:
        applied = min(health_cash, family_credit_remaining)
        health_cash -= applied
        family_credit_remaining -= applied
    if family_credit_remaining > 0:
        applied = min(labor_market, family_credit_remaining)
        labor_market -= applied
        family_credit_remaining -= applied

    result.pension_contribution = pension
    result.health_insurance_in_kind = health_in_kind
    result.health_insurance_cash = health_cash
    result.labor_market_contribution = labor_market
    # Egységes 18,5% TB-járulék = a négy részösszetevő összege (kedvezmény után).
    result.social_security_contribution = Q2(
        pension + health_in_kind + health_cash + labor_market
    )

    # ----- 5. Foglalkoztatói járulékok (cég-oldali) -----
    # Nyugdíjasnál a szocho is mentes (a cégnek nem kell utánuk 13%-ot fizetni).
    if is_pensioner:
        result.szocho = Decimal("0")
    else:
        szocho_rate = tc.get(TaxConstantKind.SZOCHO_RATE_PERCENT) / Decimal("100")
        # Anyák éves szocho-cap (2026-tól, 34 356 720 Ft a 2/3/4 gyerm. anyáknál):
        # A kedvezmény alapját képező jövedelem a 13% szocho ALÓL is mentes,
        # AMÍG az éves halmozott jövedelem nem haladja meg a 24×min.bér cap-et.
        # A felette 13% szocho ismét fizetendő.
        is_mother_credit_eligible = (
            inp.personal_credits.mother_of_two
            or inp.personal_credits.mother_of_three
            or inp.personal_credits.mother_of_four
        )
        if is_mother_credit_eligible:
            yearly_cap = tc.get(TaxConstantKind.MOTHERLY_YEARLY_SZOCHO_CAP)
            remaining_cap = max(Decimal("0"), yearly_cap - inp.motherly_szocho_cap_used_ytd)
            szocho_exempt_this_month = min(contribution_base, remaining_cap)
            szocho_taxable = contribution_base - szocho_exempt_this_month
            result.szocho = Q2(szocho_taxable * szocho_rate)
            result.motherly_szocho_cap_used_this_month = szocho_exempt_this_month
            if szocho_taxable > 0:
                result.warnings.append(
                    f"Anyák éves szocho-cap ({yearly_cap:,.0f} Ft) elérve. "
                    f"A tárgyhavi szocho-alapból {szocho_exempt_this_month:,.0f} Ft mentes, "
                    f"{szocho_taxable:,.0f} Ft pedig 13% szocho-köteles.".replace(",", " ")
                )
        else:
            result.szocho = Q2(contribution_base * szocho_rate)

    # ----- 6. Levonások (sorrend szerint) -----
    deduction_total = Decimal("0")
    sorted_deductions = sorted(inp.deductions, key=lambda d: d.priority)
    # Figyelem: a százalékos levonásokat a maradék nettóból kell számolni
    # (egyszerűsítés most: csak fix összegek)
    for d in sorted_deductions:
        if d.fixed_amount:
            deduction_total += d.fixed_amount

    # ----- 7. Nettó számítás -----
    total_personal_deductions = (
        result.withheld_tax_advance
        + result.pension_contribution
        + result.health_insurance_in_kind
        + result.health_insurance_cash
        + result.labor_market_contribution
        + deduction_total
    )
    result.total_deductions = Q2(total_personal_deductions)

    raw_net = result.consolidated_income - result.total_deductions
    # Kerekítés 5 vagy 10 Ft-ra
    rounding_unit = tc.get(TaxConstantKind.ROUNDING_UNIT)
    rounded_net = (raw_net / rounding_unit).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * rounding_unit
    result.rounding_5_10 = rounded_net - raw_net
    result.net_payable = rounded_net

    # ----- 8. Figyelmeztetések -----
    if inp.sick_leave_days_used_ytd > 15:
        result.warnings.append(f"15 napos betegszabadság-küszöb túllépve: {inp.sick_leave_days_used_ytd} nap")
    if pro_rate < Decimal("0.5"):
        result.warnings.append(f"Részmunkaidős/csonka hónap: ledolgozott {inp.worked_days}/{inp.workdays_in_month} nap")

    return result


def _family_allowance_per_child(eligible_count: int, tc: TaxConstants) -> Decimal:
    """Sávos családi kedvezmény eltartottanként."""
    if eligible_count == 1:
        return tc.get(TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_1)
    elif eligible_count == 2:
        return tc.get(TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_2)
    else:
        return tc.get(TaxConstantKind.FAMILY_ALLOWANCE_PER_ELIGIBLE_CHILD_3PLUS)


# ============================================================================
# Példa-futtatás (fejlesztői próba)
# ============================================================================

def _example_2025_tax_constants() -> TaxConstants:
    """A `tax_constants` táblából töltődne — ez most hardkódolt példa."""
    return TaxConstants(
        valid_for=date(2025, 6, 15),
        values={
            TaxConstantKind.MINIMUM_WAGE_GROSS: Decimal("290800"),
            TaxConstantKind.GUARANTEED_MINIMUM_WAGE_GROSS: Decimal("348800"),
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
            TaxConstantKind.SEVERELY_DISABLED_TAX_CREDIT_MONTHLY: Decimal("13520"),
            TaxConstantKind.ROUNDING_UNIT: Decimal("5"),
            TaxConstantKind.STANDARD_MONTHLY_WORKHOURS: Decimal("174"),
        }
    )


def _wage_code_monthly_salary() -> WageCode:
    """0100: Havi bér főfoglalkozású alkalmazott — minden járulék-flag aktív."""
    return WageCode(
        code="0100",
        name="Havi bér - főfoglalkozású alkalmazott",
        group=WageCodeGroup.REGULAR_INCOME,
        applies_szocho=True,
        applies_pension_contribution=True,
        applies_health_insurance_in_kind=True,
        applies_health_insurance_cash=True,
        applies_labor_market_contribution=True,
    )


def demo():
    print("=" * 76)
    print("PRÓBAFUTÁS: Magyar bérszámfejtés — havi bér 450 000 Ft, 2 gyermek")
    print("=" * 76)

    tc = _example_2025_tax_constants()
    salary_code = _wage_code_monthly_salary()

    inp = PayRunInput(
        period_year=2025,
        period_month=6,
        incomes=[
            IncomeItem(wage_code=salary_code, original_amount=Decimal("450000"))
        ],
        family_allowance=FamilyAllowance(eligible_count=2),
        workdays_in_month=21,
        worked_days=21,
    )

    result = calculate_pay_run(inp, tc)

    print(f"  Bérjövedelem (bruttó):              {result.wage_income:>14,.2f} Ft")
    print(f"  Összevont jövedelem:                {result.consolidated_income:>14,.2f} Ft")
    print(f"  SZJA-alap (kedvezmény előtt):       {result.consolidated_tax_base:>14,.2f} Ft")
    print(f"  Családi kedv. (2 gyerek × 133 330): {result.family_allowance_used:>14,.2f} Ft")
    if result.family_contribution_credit_used > 0:
        print(f"  Családi járulékkedvezmény:          {result.family_contribution_credit_used:>14,.2f} Ft")
    print(f"  Levont SZJA (15%):                  {result.withheld_tax_advance:>14,.2f} Ft")
    print(f"  Nyugdíjjárulék (10%):               {result.pension_contribution:>14,.2f} Ft")
    print(f"  Eg.bizt. term. (4%):                {result.health_insurance_in_kind:>14,.2f} Ft")
    print(f"  Eg.bizt. pénzb. (3%):               {result.health_insurance_cash:>14,.2f} Ft")
    print(f"  Munkaerő-piaci jár. (1.5%):         {result.labor_market_contribution:>14,.2f} Ft")
    print(f"  Összes levonás:                     {result.total_deductions:>14,.2f} Ft")
    print(f"  Kerekítés:                          {result.rounding_5_10:>14,.2f} Ft")
    print(f"  NETTÓ KIFIZETENDŐ:                  {result.net_payable:>14,.2f} Ft")
    print("  ---")
    print(f"  Cég-oldali SZHO (13%):              {result.szocho:>14,.2f} Ft")
    print(f"  Cég teljes költsége:                {result.consolidated_income + result.szocho:>14,.2f} Ft")
    if result.warnings:
        print("\n  Figyelmeztetések:")
        for w in result.warnings:
            print(f"    ⚠️  {w}")


if __name__ == "__main__":
    demo()

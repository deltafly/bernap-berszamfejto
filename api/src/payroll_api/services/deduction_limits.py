"""Mt. 161. § szerinti levonási felső határ ellenőrzés.

A magyar Munka Törvénykönyve szigorúan korlátozza, hogy a havi nettó-bérből
mennyit lehet levonni:

  Mt. 161. § (2) bek.: "A munkabérből levonásnak (...) a (3) bekezdés szerinti
                       sorrendben, együttesen legfeljebb a munkabér ötven
                       százalékáig van helye."

  Speciális esetekben (Mt. 161. § (3) bek.) az egyes levonás-típusok külön
  felső határai:
    - gyermektartás:       max nettó 50%
    - egyéb letiltás:      max nettó 33%
    - bérelőleg + egyéb:   ezen belül 33%

  Tartásdíj együtt más levonással: max nettó 66% (Vht. 65/A. §).

Ez a modul:
  1. Számolja a havi nettó keretet
  2. A `pay_run_deduction` kalkulált összegeit ellenőrzi a kerethez képest
  3. Ha a tervezett levonás meghaladná a keretet, csonkolja vagy figyelmeztet
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


# A wage_code.code → kategória mapping a felső-határ-számoláshoz
DEDUCTION_CATEGORY = {
    "0900": "child_support",   # Gyermektartás (max 50%)
    "0909": "court_seizure",   # Letiltás (max 33%)
    "0901": "voluntary",       # Érdekképviseleti tagdíj (max 33%, együtt 50%-on belül)
    "0957": "wage_advance",    # Bérelőleg-visszafizetés (max 33%)
    "0902": "voluntary",       # Magán-egészségbiztosítás
    "0903": "voluntary",       # Önkéntes pénztár
}


# A felső-határok (a havi nettó-bér százalékában)
LIMITS = {
    "child_support":   Decimal("0.50"),  # 50% — gyermektartás
    "court_seizure":   Decimal("0.33"),  # 33% — bírósági letiltás
    "voluntary":       Decimal("0.33"),  # 33% — egyéb levonás
    "wage_advance":    Decimal("0.33"),  # 33% — bérelőleg
    "_total":          Decimal("0.50"),  # 50% — összes együtt
    "_total_with_child_support": Decimal("0.66"),  # 66% — tartásdíjjal együtt
}


@dataclass
class DeductionLimitCheckResult:
    """Egy ellenőrzés eredménye."""
    allowed: bool                      # belefér a keretbe?
    net_payable: Decimal               # a havi nettó (a keret-számolás alapja)
    requested_total: Decimal           # az igényelt összes levonás
    allowed_total: Decimal             # legfeljebb mennyi mehet
    truncation_amount: Decimal         # ha nem fér bele, mennyivel
    has_child_support: bool
    by_category: dict[str, Decimal]    # kategóriánkénti összegzés
    warnings: list[str]


@dataclass
class DeductionItem:
    """Egy levonás-tétel az ellenőrzéshez."""
    code: str                          # wage_code.code (0900, 0909, ...)
    amount: Decimal
    priority: int                      # 10=child support, 20=court, 50=advance, 80=voluntary


def check_deduction_limits(
    net_payable: Decimal,
    deductions: list[DeductionItem],
    family_allowance_credit_amount: Decimal = Decimal("0"),
    vht_min_net_exempt: Decimal = Decimal("0"),
) -> DeductionLimitCheckResult:
    """Ellenőrzi hogy a tervezett levonások beleférnek-e a Mt. 161. §
    szerinti keretbe.

    Két új Vht.-paraméter (2025. évi XVI. tv. + Vht. 74. § kiegészítés, 2025.07.01-i hatály):

      `family_allowance_credit_amount`: a havi családi kedvezmény nettó-értéke.
          Az új Vht. 74. § szerint a családi kedv. **mentes a letiltás alól**.
          A bérszámfejtő rendszer ezért a nettó-ből levonja ezt az összeget,
          és a maradékra (`levonási alap`) alkalmazza a Mt. 161. § keret-szabályokat.
          Csak **2025. június 30-át követően indult végrehajtásokra** alkalmazandó —
          a hívónak kell eldönteni a flag-et.

      `vht_min_net_exempt`: a Vht. új dinamikus mentesített összeg
          (min.bér 60% nettó értéke). 2025: 116 029 Ft, 2026: ~128 800 Ft (a hívó
          adja át — `TaxConstantKind.VHT_NET_EXEMPT_LIMIT`). A végrehajtás után
          a dolgozónak ennyi nettó MARADNIA kell a kifizetést.
          Csak végrehajtás-tartalmú levonásokra (gyermektartás, letiltás).

    Visszaad: ellenőrzés eredménye + figyelmeztetések.
    """
    by_category: dict[str, Decimal] = {}
    has_child_support = False

    for d in deductions:
        cat = DEDUCTION_CATEGORY.get(d.code, "voluntary")
        by_category[cat] = by_category.get(cat, Decimal("0")) + d.amount
        if cat == "child_support":
            has_child_support = True

    requested_total = sum(by_category.values(), Decimal("0"))

    # Vht. új-szabály (2025.07.01-től): a családi kedv. mentes a letiltás-alapból.
    # A levonási alap a nettó-ből a családi kedv. levonása után.
    levonasi_alap = max(Decimal("0"), net_payable - family_allowance_credit_amount)

    # Az össz-keret: 50% normál esetben, 66% ha gyermektartás is van.
    # A keretet a levonasi_alap-ra alkalmazzuk, nem a nettó-bérre.
    overall_limit_pct = (LIMITS["_total_with_child_support"] if has_child_support
                          else LIMITS["_total"])
    overall_limit_amount = (levonasi_alap * overall_limit_pct).quantize(Decimal("1"))

    # Vht. új-szabály: a végrehajtás után a dolgozónak legalább `vht_min_net_exempt`
    # nettó marad. Ezt csak akkor érvényesítjük, ha van végrehajtás-tartalmú
    # levonás (gyermektartás vagy bírósági letiltás).
    has_execution_deduction = has_child_support or "court_seizure" in by_category
    if vht_min_net_exempt > 0 and has_execution_deduction:
        vht_max_total = max(Decimal("0"), net_payable - vht_min_net_exempt)
        # Az össz-keret a kisebb a Mt. 161. § keret és a Vht. mentesített összeg között
        if vht_max_total < overall_limit_amount:
            overall_limit_amount = vht_max_total

    warnings: list[str] = []

    # Kategóriánkénti ellenőrzés
    for category, total in by_category.items():
        if category == "child_support":
            cat_limit_pct = LIMITS["child_support"]
        elif category == "court_seizure":
            cat_limit_pct = LIMITS["court_seizure"]
        elif category == "wage_advance":
            cat_limit_pct = LIMITS["wage_advance"]
        else:  # voluntary
            cat_limit_pct = LIMITS["voluntary"]

        # 2025/XVI tv. — a kategória-limit a levonási alapra (családi kedv. után),
        # nem a nettó bérre.
        cat_limit = (levonasi_alap * cat_limit_pct).quantize(Decimal("1"))
        if total > cat_limit:
            warnings.append(
                f"⚠ A '{category}' kategória összesen {total:,.0f} Ft, ami "
                f"meghaladja a {(cat_limit_pct*100):.0f}%-os Mt. 161. §-os "
                f"felső határt ({cat_limit:,.0f} Ft)".replace(",", " ")
            )

    # Össz-keret ellenőrzés
    truncation = Decimal("0")
    if requested_total > overall_limit_amount:
        truncation = requested_total - overall_limit_amount
        warnings.append(
            f"⚠ Az összes levonás {requested_total:,.0f} Ft, ami "
            f"meghaladja a {(overall_limit_pct*100):.0f}%-os "
            f"Mt. 161. § össz-felső határt ({overall_limit_amount:,.0f} Ft). "
            f"Csonkolás szükséges: {truncation:,.0f} Ft".replace(",", " ")
        )

    return DeductionLimitCheckResult(
        allowed=(truncation == 0 and len(warnings) == 0),
        net_payable=net_payable,
        requested_total=requested_total,
        allowed_total=overall_limit_amount,
        truncation_amount=truncation,
        has_child_support=has_child_support,
        by_category=by_category,
        warnings=warnings,
    )


def truncate_deductions_to_limit(
    net_payable: Decimal,
    deductions: list[DeductionItem],
    family_allowance_credit_amount: Decimal = Decimal("0"),
    vht_min_net_exempt: Decimal = Decimal("0"),
) -> tuple[list[DeductionItem], DeductionLimitCheckResult]:
    """Ha a levonások meghaladják a Mt. 161. § szerinti keretet, csonkolja
    őket prioritás-sorrendben. Két szintű ellenőrzés:

      1. **Egyedi kategória-limitek**:
         - Gyermektartás max nettó 50%
         - Bíróságilag elrendelt letiltás max nettó 33%
         - Bérelőleg max nettó 33%
         - Önkéntes (tagdíj, MEB stb.) max nettó 33%

      2. **Együttes limit**:
         - Csak letiltás+önkéntes esetén nettó 50%
         - Gyermektartás+bármi más esetén nettó 66%

    Sorrend (Mt. 161. § (3) bek.): magasabb prioritású tételek elöl
    (alacsonyabb priority-szám = magasabb prioritás).
      1. Gyermektartás (priority 10)
      2. Letiltás (priority 20)
      3. Bérelőleg (priority 50)
      4. Önkéntes (priority 80+)
    """
    check = check_deduction_limits(
        net_payable, deductions,
        family_allowance_credit_amount=family_allowance_credit_amount,
        vht_min_net_exempt=vht_min_net_exempt,
    )
    if check.allowed:
        return list(deductions), check

    # Prioritás-sorrendben — magas (alacsony szám) elöl
    ordered = sorted(deductions, key=lambda d: d.priority)

    # Levonási alap = nettó - családi kedv. (Vht. 74. §, 2025/XVI tv.)
    levonasi_alap = max(Decimal("0"), net_payable - family_allowance_credit_amount)

    overall_limit_pct = (LIMITS["_total_with_child_support"] if check.has_child_support
                          else LIMITS["_total"])
    overall_limit_amount = (levonasi_alap * overall_limit_pct).quantize(Decimal("1"))

    # Vht. új-szabály mentesítés: a végrehajtás után marad legalább `vht_min_net_exempt`
    has_execution = check.has_child_support or "court_seizure" in check.by_category
    if vht_min_net_exempt > 0 and has_execution:
        vht_max_total = max(Decimal("0"), net_payable - vht_min_net_exempt)
        if vht_max_total < overall_limit_amount:
            overall_limit_amount = vht_max_total

    # Kategóriánkénti felső-határok (a levonási alapra)
    cat_limits = {
        "child_support": (levonasi_alap * LIMITS["child_support"]).quantize(Decimal("1")),
        "court_seizure": (levonasi_alap * LIMITS["court_seizure"]).quantize(Decimal("1")),
        "wage_advance":  (levonasi_alap * LIMITS["wage_advance"]).quantize(Decimal("1")),
        "voluntary":     (levonasi_alap * LIMITS["voluntary"]).quantize(Decimal("1")),
    }
    cat_used: dict[str, Decimal] = {k: Decimal("0") for k in cat_limits}

    # Felülről lefelé töltjük az együttes "vödröt", ÉS a kategória-vödröket is
    overall_remaining = overall_limit_amount
    truncated: list[DeductionItem] = []

    for d in ordered:
        cat = DEDUCTION_CATEGORY.get(d.code, "voluntary")
        cat_remaining = cat_limits[cat] - cat_used[cat]

        # A tétel max-ja a két korlát közül a kisebb
        max_allowed = min(d.amount, cat_remaining, overall_remaining)
        max_allowed = max(Decimal("0"), max_allowed)

        truncated.append(DeductionItem(
            code=d.code,
            amount=max_allowed,
            priority=d.priority,
        ))
        cat_used[cat] += max_allowed
        overall_remaining -= max_allowed

    # Új ellenőrzés a csonkolás után
    new_check = check_deduction_limits(
        net_payable, truncated,
        family_allowance_credit_amount=family_allowance_credit_amount,
        vht_min_net_exempt=vht_min_net_exempt,
    )
    return truncated, new_check

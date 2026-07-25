"""Adószabály-interpreter (Fázis-0 SPIKE) egységtesztek — pure-function, DB NÉLKÜL.

Bizonyítja, hogy egy új adónem ADATBÓL (egy TaxRule) definiálható, és a pure
interpreter helyesen illeszti a vízesésbe: flat %, feltétel, sávos, képlet-láncolás,
cap/floor, kerekítés, nettó-hatás. Fut sima `pytest`-tel, Postgres nem kell.
"""
from decimal import Decimal

import pytest

from payroll_api.services.tax_rule_engine import (
    Affects,
    RateKind,
    TaxRule,
    evaluate_rules,
    safe_eval,
)


# 2026-os viszonyítás: min.bér 322 800 Ft.
CTX = {"gross": Decimal("500000"), "consolidated_tax_base": Decimal("500000")}
META_FO = {"employment_kind": "foglalkozas_fo"}


def test_kulonado_flat_percent_headline():
    """A mini-terv fő esete: 2% különadó az összevont adóalapra, főfoglalkozásnál,
    50 000 Ft plafonnal. Egyetlen adatsor, nulla motor-kód."""
    rule = TaxRule(
        code="KULONADO_2PCT", name="Különadó 2%",
        base_selector="consolidated_tax_base", rate_kind=RateKind.FLAT_PERCENT,
        rate_value=Decimal("2"), cap=Decimal("50000"),
        conditions={"employment_kind": "foglalkozas_fo"},
        order_index=55, output_name="kulonado",
    )
    r = evaluate_rules([rule], CTX, META_FO)
    assert r.outputs["kulonado"] == Decimal("10000")   # 500 000 * 2%
    assert r.net == Decimal("490000")                  # gross - különadó
    assert r.applied == ["KULONADO_2PCT"]


def test_condition_skips_for_part_time():
    """Ugyanaz a szabály mellékfoglalkozásnál KIMARAD (feltétel) — nem hibázik,
    csak nem alkalmazódik; a nettó változatlan."""
    rule = TaxRule(
        code="KULONADO_2PCT", name="Különadó 2%",
        base_selector="consolidated_tax_base", rate_kind=RateKind.FLAT_PERCENT,
        rate_value=Decimal("2"),
        conditions={"employment_kind": "foglalkozas_fo"},
        order_index=55, output_name="kulonado",
    )
    r = evaluate_rules([rule], CTX, {"employment_kind": "foglalkozas_mellek"})
    assert r.applied == []
    assert r.skipped == ["KULONADO_2PCT"]
    assert r.net == Decimal("500000")


def test_numeric_threshold_condition():
    """Numerikus küszöb: csak 300 000 feletti adóalapra alkalmazódik."""
    rule = TaxRule(
        code="SAVOS_FELETT", name="Küszöb feletti",
        base_selector="consolidated_tax_base", rate_kind=RateKind.FLAT_PERCENT,
        rate_value=Decimal("1"),
        conditions={"consolidated_tax_base__ge": 300000},
        order_index=10, output_name="kuszob",
    )
    below = evaluate_rules([rule], {"gross": Decimal("200000"),
                                    "consolidated_tax_base": Decimal("200000")}, {})
    assert below.applied == []
    above = evaluate_rules([rule], CTX, {})
    assert above.outputs["kuszob"] == Decimal("5000")


def test_tiered_progressive():
    """Sávos: 0..1M 15%, 1M felett 20%. 1,5M adóalapra 150 000 + 100 000 = 250 000."""
    rule = TaxRule(
        code="PROGRESSZIV", name="Sávos adó",
        base_selector="consolidated_tax_base", rate_kind=RateKind.TIERED,
        tiers=((Decimal("1000000"), Decimal("15")), (None, Decimal("20"))),
        order_index=20, output_name="savos", affects=Affects.INFORMATIONAL,
    )
    r = evaluate_rules([rule], {"gross": Decimal("1500000"),
                                "consolidated_tax_base": Decimal("1500000")}, {})
    assert r.outputs["savos"] == Decimal("250000")
    assert r.net == Decimal("1500000")  # informational -> nem mozgatja a nettót


def test_formula_references_earlier_output():
    """Képlet-szint + LÁNCOLÁS: egy későbbi szabály hivatkozik egy korábbi
    kimenetére. kiegeszito = min(kulonado * 2, 30000)."""
    rules = [
        TaxRule(code="KULONADO", name="Különadó", base_selector="consolidated_tax_base",
                rate_kind=RateKind.FLAT_PERCENT, rate_value=Decimal("2"),
                order_index=10, output_name="kulonado"),
        TaxRule(code="KIEG", name="Kiegészítő", base_selector="const:0",
                rate_kind=RateKind.FORMULA, formula="min(kulonado * 2, 30000)",
                order_index=20, output_name="kiegeszito"),
    ]
    r = evaluate_rules(rules, CTX, META_FO)
    assert r.outputs["kulonado"] == Decimal("10000")
    assert r.outputs["kiegeszito"] == Decimal("20000")   # min(20000, 30000)
    assert r.net == Decimal("470000")                    # 500000 - 10000 - 20000


def test_floor_and_rounding():
    """Floor (alsó korlát) + kerekítés 100-ra."""
    rule = TaxRule(
        code="FLOORED", name="Flooros", base_selector="const:1234",
        rate_kind=RateKind.FIXED_AMOUNT, rate_value=Decimal("1234"),
        floor=Decimal("2000"), rounds_to=Decimal("100"),
        order_index=1, output_name="f", affects=Affects.INFORMATIONAL,
    )
    r = evaluate_rules([rule], CTX, {})
    assert r.outputs["f"] == Decimal("2000")  # floor emel 2000-re, kerekítve marad


def test_ordering_determines_waterfall():
    """A sorrend (order_index) határozza meg a levonási láncot; a nettó a
    Σ(affects=net) levonás után áll elő."""
    rules = [
        TaxRule(code="B", name="B", base_selector="consolidated_tax_base",
                rate_kind=RateKind.FLAT_PERCENT, rate_value=Decimal("10"),
                order_index=2, output_name="b"),
        TaxRule(code="A", name="A", base_selector="consolidated_tax_base",
                rate_kind=RateKind.FLAT_PERCENT, rate_value=Decimal("5"),
                order_index=1, output_name="a"),
    ]
    r = evaluate_rules(rules, CTX, {})
    assert r.applied == ["A", "B"]                 # order_index szerint
    assert r.net == Decimal("425000")              # 500000 - 25000 - 50000


def test_phase1_additive_contract_over_payroll_result():
    """Fázis-1 szerződés: a szolgáltatás a MOTOR-EREDMÉNYRE építi a ctx-et
    (adóalap + nettó + konstansok), és az extra levonás = seeded_net − rr.net.
    Itt egy 500e/2gyerek/2026 eset motor-nettója (372 500) a kiindulás."""
    ctx = {
        "gross": Decimal("500000"),
        "consolidated_income": Decimal("500000"),
        "consolidated_tax_base": Decimal("500000"),
        "net": Decimal("372500"),          # a hardkódolt motor nettója
        "minimum_wage_gross": Decimal("290800"),
    }
    kulonado = TaxRule(
        code="KULONADO_2PCT", name="Különadó 2%",
        base_selector="consolidated_tax_base", rate_kind=RateKind.FLAT_PERCENT,
        rate_value=Decimal("2"), order_index=90, output_name="kulonado",
    )
    rr = evaluate_rules([kulonado], ctx, {"income_type": "monthly_salary"})
    extra_net_delta = Decimal(ctx["net"]) - rr.net
    assert rr.outputs["kulonado"] == Decimal("10000")   # 500 000 * 2%
    assert extra_net_delta == Decimal("10000")          # ennyivel csökken a nettó
    assert rr.net == Decimal("362500")                  # 372 500 − 10 000


def test_safe_eval_rejects_dangerous_input():
    """A képlet-nyelv sandboxolt: import/attribútum/hívás nem engedélyezett."""
    assert safe_eval("min(10, 20) + 5", {}) == Decimal("15")
    with pytest.raises(ValueError):
        safe_eval("__import__('os').system('x')", {})
    with pytest.raises(ValueError):
        safe_eval("(1).__class__", {})
    with pytest.raises(ValueError):
        safe_eval("unknown_name * 2", {})

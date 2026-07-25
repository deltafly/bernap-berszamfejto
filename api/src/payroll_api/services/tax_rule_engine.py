"""Adószabály-interpreter (Fázis-0 SPIKE) — adatvezérelt bérszámfejtő-vízesés.

Cél: bebizonyítani, hogy a jelenlegi hardkódolt levonási vízesés (payroll_engine.py)
kiváltható egy ADATBÓL definiált, sorrendezett szabály-listával, amit egy pure
interpreter értékel ki. Egy új adónem így egy adatsor + (bonyolultnál) egy képlet,
nem motor-kód.

Ez a modul SZÁNDÉKOSAN stdlib-only (dataclasses/decimal/enum/ast) — nincs DB/ORM/
FastAPI függés, így önmagában, adatbázis nélkül tesztelhető és futtatható, pontosan
mint a `PayrollEngine` pure magja. A DB-oldali betöltő (tax_rule tábla ->
list[TaxRule]) külön, későbbi fázis; a séma a sql/028_tax_rule_engine.sql-ben.

Fedettségi szintek (lásd a mini-tervet):
  1. flat_percent + cap/floor + feltételek + sorrend  -> az esetek zöme, kód nélkül
  2. tiered (sávos) + formula (kis biztonságos képlet)  -> "némi kód"
  3. egzotikus logika -> kód-plugin (nincs ebben a spike-ban)
"""
from __future__ import annotations

import ast
import operator
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Optional


class RateKind(str, Enum):
    FLAT_PERCENT = "flat_percent"      # base * rate_value %
    TIERED = "tiered"                  # sávos/progresszív a base-en
    FIXED_AMOUNT = "fixed_amount"      # fix összeg (base-független)
    FORMULA = "formula"               # kis biztonságos képlet


class Affects(str, Enum):
    NET = "net"                        # csökkenti a dolgozó nettóját
    EMPLOYER_COST = "employer_cost"    # munkáltatói teher (nem a nettóból)
    INFORMATIONAL = "informational"    # csak kimutatás, nem mozgat pénzt


@dataclass(frozen=True)
class TaxRule:
    """Egyetlen adószabály — ez felel meg egy tax_rule tábla-sornak."""
    code: str
    name: str
    base_selector: str                 # "consolidated_tax_base" | "named:x" | "sub:a-b" | "const:N"
    rate_kind: RateKind
    order_index: int
    output_name: str
    category: str = "tax"
    affects: Affects = Affects.NET
    rate_value: Optional[Decimal] = None           # flat_percent (%) vagy fixed_amount
    tiers: tuple = ()                              # ((limit|None, percent), ...) növekvő sávok
    formula: Optional[str] = None                  # ha rate_kind == FORMULA
    cap: Optional[Decimal] = None                  # eredmény felső korlát
    floor: Optional[Decimal] = None                # eredmény alsó korlát
    conditions: dict = field(default_factory=dict) # {"employment_kind": "...", "base__ge": 100000}
    rounds_to: Decimal = Decimal("1")


@dataclass
class RuleRunResult:
    outputs: dict          # output_name -> Decimal (minden alkalmazott szabály)
    net: Decimal           # záró nettó
    employer_cost: Decimal # munkáltatói teher összege
    applied: list          # a ténylegesen alkalmazott szabály-code-ok (sorrendben)
    skipped: list          # feltétel miatt kihagyott code-ok


# ---------------------------------------------------------------------------
# Biztonságos képlet-kiértékelő (a "formula" szinthez) — ast-whitelist, NEM eval.
# Csak: nevek (a namespace-ből, Decimal), számok, + - * /, unáris mínusz, min/max.
# ---------------------------------------------------------------------------
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub,
           ast.Mult: operator.mul, ast.Div: operator.truediv}
_FUNCS = {"min": min, "max": max}


def safe_eval(expr: str, namespace: dict) -> Decimal:
    """Kis, sandboxolt aritmetikai kifejezés Decimal-eredménnyel."""
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            return _to_dec(_BINOPS[type(node.op)](ev(node.left), ev(node.right)))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return Decimal(str(node.value))
        if isinstance(node, ast.Name):
            if node.id not in namespace:
                raise ValueError(f"Ismeretlen név a képletben: {node.id}")
            return _to_dec(namespace[node.id])
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in _FUNCS and not node.keywords:
            return _to_dec(_FUNCS[node.func.id](*[ev(a) for a in node.args]))
        raise ValueError(f"Nem engedélyezett kifejezés-elem: {ast.dump(node)}")

    return _to_dec(ev(tree))


def _to_dec(v) -> Decimal:
    return v if isinstance(v, Decimal) else Decimal(str(v))


# ---------------------------------------------------------------------------
# Az interpreter
# ---------------------------------------------------------------------------
def _resolve_base(selector: str, ctx: dict) -> Decimal:
    if selector.startswith("named:"):
        return _to_dec(ctx[selector[6:]])
    if selector.startswith("sub:"):
        a, b = selector[4:].split("-", 1)
        return _to_dec(ctx[a]) - _to_dec(ctx[b])
    if selector.startswith("const:"):
        return Decimal(selector[6:])
    return _to_dec(ctx[selector])


def _eval_tiered(base: Decimal, tiers: tuple) -> Decimal:
    """Sávos/progresszív: tiers = ((limit|None, pct), ...) növekvő; az utolsó
    limitje None (a plafon feletti rész)."""
    total, lower = Decimal(0), Decimal(0)
    for limit, pct in tiers:
        upper = base if limit is None else min(base, _to_dec(limit))
        if upper > lower:
            total += (upper - lower) * _to_dec(pct) / Decimal(100)
        lower = upper if limit is None else _to_dec(limit)
        if base <= lower:
            break
    return total


def _cond_ok(conditions: dict, ctx: dict, meta: dict) -> bool:
    for key, expected in conditions.items():
        for suf, op in (("__ge", operator.ge), ("__le", operator.le),
                        ("__gt", operator.gt), ("__lt", operator.lt)):
            if key.endswith(suf):
                name = key[: -len(suf)]
                if not op(_to_dec(ctx.get(name, meta.get(name, 0))), _to_dec(expected)):
                    return False
                break
        else:
            # egyenlőség: string meta VAGY numerikus ctx
            actual = meta[key] if key in meta else ctx.get(key)
            if actual != expected:
                return False
    return True


def _round_to(val: Decimal, unit: Decimal) -> Decimal:
    if unit == 0:
        return val
    return (val / unit).quantize(Decimal(1), rounding=ROUND_HALF_UP) * unit


def evaluate_rules(rules: list[TaxRule], ctx: dict, meta: Optional[dict] = None) -> RuleRunResult:
    """A vízesés kiértékelése. `ctx` a named kezdő-értékek (gross, adóalapok, a 44
    tax_constant), `meta` a nem-numerikus attribútumok (employment_kind, income_type…).

    Minden szabály eredménye bekerül a ctx-be az output_name néven, így a KÉSŐBBI
    szabályok (formula/base) hivatkozhatnak rá — ez a láncolás. A záró nettó =
    gross − Σ(affects=net)."""
    meta = meta or {}
    ctx = dict(ctx)
    ctx.setdefault("net", _to_dec(ctx.get("gross", 0)))
    outputs: dict = {}
    applied: list = []
    skipped: list = []
    employer_cost = Decimal(0)

    for rule in sorted(rules, key=lambda r: r.order_index):
        if not _cond_ok(rule.conditions, ctx, meta):
            skipped.append(rule.code)
            continue

        base = _resolve_base(rule.base_selector, ctx)
        if rule.rate_kind is RateKind.FLAT_PERCENT:
            raw = base * _to_dec(rule.rate_value) / Decimal(100)
        elif rule.rate_kind is RateKind.FIXED_AMOUNT:
            raw = _to_dec(rule.rate_value)
        elif rule.rate_kind is RateKind.TIERED:
            raw = _eval_tiered(base, rule.tiers)
        elif rule.rate_kind is RateKind.FORMULA:
            raw = safe_eval(rule.formula, {**ctx, "base": base})
        else:  # pragma: no cover
            raise ValueError(f"Ismeretlen rate_kind: {rule.rate_kind}")

        if rule.floor is not None and raw < rule.floor:
            raw = _to_dec(rule.floor)
        if rule.cap is not None and raw > rule.cap:
            raw = _to_dec(rule.cap)
        val = _round_to(raw, rule.rounds_to)

        outputs[rule.output_name] = val
        ctx[rule.output_name] = val
        applied.append(rule.code)
        if rule.affects is Affects.NET:
            ctx["net"] = _to_dec(ctx["net"]) - val
        elif rule.affects is Affects.EMPLOYER_COST:
            employer_cost += val

    return RuleRunResult(
        outputs=outputs,
        net=_to_dec(ctx["net"]),
        employer_cost=employer_cost,
        applied=applied,
        skipped=skipped,
    )

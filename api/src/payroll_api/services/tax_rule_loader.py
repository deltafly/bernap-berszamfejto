"""tax_rule DB-betöltő (Fázis-1) — a táblából a pure interpreter TaxRule-jaira.

A `load_tax_constants` mintájára: a megadott dátumra HATÁLYOS szabályok, tenant-
default (tenant_id IS NULL) + tenant-override (tenant_id = :tid) összefésülve,
ahol az override kódonként FELÜLÍRJA a defaultot. A JSONB tiers/conditions
mezőket a pure dataclass-alakra parse-oljuk.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.services.tax_rule_engine import Affects, RateKind, TaxRule


def _dec(v) -> Optional[Decimal]:
    return None if v is None else Decimal(str(v))


def _parse_tiers(raw) -> tuple:
    """JSONB [[limit|null, pct], ...] -> ((Decimal|None, Decimal), ...)."""
    if not raw:
        return ()
    out = []
    for limit, pct in raw:
        out.append((None if limit is None else Decimal(str(limit)), Decimal(str(pct))))
    return tuple(out)


def _row_to_rule(r) -> TaxRule:
    return TaxRule(
        code=r["code"],
        name=r["name"],
        category=r["category"],
        base_selector=r["base_selector"],
        rate_kind=RateKind(r["rate_kind"]),
        order_index=int(r["order_index"]),
        output_name=r["output_name"],
        affects=Affects(r["affects"]),
        rate_value=_dec(r["rate_value"]),
        tiers=_parse_tiers(r["tiers"]),
        formula=r["formula"],
        cap=_dec(r["cap"]),
        floor=_dec(r["floor"]),
        conditions=dict(r["conditions"] or {}),
        rounds_to=_dec(r["rounds_to"]) or Decimal("1"),
    )


async def load_tax_rules(
    session: AsyncSession, on_date: date, tenant_id: UUID
) -> list[TaxRule]:
    """A `tenant_id`-re az `on_date`-en hatályos adószabályok, order_index szerint.

    Kódonként a tenant-override nyer a rendszer-default felett (DISTINCT ON + a
    `tenant_id IS NOT NULL DESC` rendezés miatt), majd a legfrissebb valid_from.
    Üres lista, ha nincs egy sem -> a hívó ilyenkor NO-OP (a hardkódolt motor megy)."""
    rows = await session.execute(text("""
        SELECT DISTINCT ON (code)
               code, name, category, base_selector, rate_kind, rate_value,
               tiers, formula, cap, floor, conditions, order_index,
               output_name, affects, rounds_to
          FROM tax_rule
         WHERE valid_from <= :d
           AND (valid_to IS NULL OR valid_to > :d)
           AND (tenant_id = :tid OR tenant_id IS NULL)
         ORDER BY code, (tenant_id IS NOT NULL) DESC, valid_from DESC
    """), {"d": on_date, "tid": str(tenant_id)})
    rules = [_row_to_rule(r) for r in rows.mappings()]
    rules.sort(key=lambda r: r.order_index)
    return rules

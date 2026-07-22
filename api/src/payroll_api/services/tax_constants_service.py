"""Tax-constants kezelő szolgáltatás — rendszer-default + tenant-override.

A **felelősség-megosztás-elve** alapján:

  - A `tax_constants` rendszer-szintű "hivatalos default"-okat tartalmaz, amiket
    a fejlesztő/szakértő tölt be a friss jogszabály-szöveg alapján.

  - Egy tenant felhasználója felülírhatja ezeket tenant-szinten, **kötelező
    indoklással** (audit-naplózva). A felülírás után a bérszámfejtés a felülírt
    értéket fogja használni.

  - A "reset to default" törlés helyett **soft-delete** (`cleared_at` /
    `cleared_by` / `cleared_reason`) — az audit-trail megőrizve.

Ez a service:

  - `load_constants_for_tenant(tenant_id, valid_for_date)` — összes hatályos
    érték a tenant-re; tartalmaz `is_overridden` flag-et és audit-mezőket
  - `create_override(...)` — új felülírás (kötelező indoklással)
  - `clear_override(...)` — visszaállítás a rendszer-default-ra (soft-delete)
  - `to_tax_constants(...)` — kompakt `TaxConstants` objektum az engine-nek

A betöltés-logika: a `tenant_tax_constant_override` tábla (cleared_at IS NULL)
első; ha nincs override, a `tax_constants` rendszer-default kerül használatra.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from .payroll_engine import TaxConstantKind, TaxConstants


@dataclass
class TaxConstantView:
    """Egyetlen tax-constant a felhasználó-felület számára (lista-megjelenítés)."""
    kind: str
    valid_from: date
    valid_to: Optional[date]
    system_default_value: Decimal
    effective_value: Decimal
    is_overridden: bool
    # Override-specifikus mezők (csak ha overridden)
    override_id: Optional[UUID] = None
    override_reason: Optional[str] = None
    override_created_by_email: Optional[str] = None
    override_created_at: Optional[datetime] = None


@dataclass
class TaxConstantAuditEntry:
    """Egy audit-log-bejegyzés az override-okról."""
    id: UUID
    kind: str
    valid_from: date
    value_numeric: Decimal
    reason: str
    created_by_email: str
    created_at: datetime
    cleared_at: Optional[datetime] = None
    cleared_by_email: Optional[str] = None
    cleared_reason: Optional[str] = None


async def list_constants_for_tenant(
    conn: AsyncConnection,
    tenant_id: UUID,
    as_of: date,
) -> list[TaxConstantView]:
    """Listáz minden hatályos tax-constant-ot a tenant-re, override-okkal együtt.

    A `valid_from <= as_of <= valid_to-or-NULL` szabály alkalmazva minden sorra.
    """
    # 1. Rendszer-default-ok
    defaults_q = text("""
        SELECT kind::text, valid_from, valid_to, value_numeric
          FROM tax_constants
         WHERE valid_from <= :as_of
           AND (valid_to IS NULL OR valid_to >= :as_of)
         ORDER BY kind, valid_from
    """)
    defaults = (await conn.execute(defaults_q, {"as_of": as_of})).mappings().all()

    # 2. Tenant-override-ok (a hatályos, nem-törölt)
    overrides_q = text("""
        SELECT o.id, o.kind, o.valid_from, o.valid_to, o.value_numeric,
               o.reason, o.created_at, u.email AS created_by_email
          FROM tenant_tax_constant_override o
          JOIN app_user u ON u.id = o.created_by
         WHERE o.tenant_id = :tenant_id
           AND o.cleared_at IS NULL
           AND o.valid_from <= :as_of
           AND (o.valid_to IS NULL OR o.valid_to >= :as_of)
    """)
    override_rows = (await conn.execute(
        overrides_q, {"tenant_id": str(tenant_id), "as_of": as_of}
    )).mappings().all()
    overrides_by_kind: dict[str, dict] = {r["kind"]: dict(r) for r in override_rows}

    result: list[TaxConstantView] = []
    for d in defaults:
        kind = d["kind"]
        ov = overrides_by_kind.get(kind)
        if ov:
            result.append(TaxConstantView(
                kind=kind,
                valid_from=d["valid_from"],
                valid_to=d["valid_to"],
                system_default_value=d["value_numeric"],
                effective_value=ov["value_numeric"],
                is_overridden=True,
                override_id=ov["id"],
                override_reason=ov["reason"],
                override_created_by_email=ov["created_by_email"],
                override_created_at=ov["created_at"],
            ))
        else:
            result.append(TaxConstantView(
                kind=kind,
                valid_from=d["valid_from"],
                valid_to=d["valid_to"],
                system_default_value=d["value_numeric"],
                effective_value=d["value_numeric"],
                is_overridden=False,
            ))
    return result


async def load_tax_constants_for_engine(
    conn: AsyncConnection,
    tenant_id: UUID,
    as_of: date,
) -> TaxConstants:
    """A bérszámfejtő motor-hoz előkészíti a `TaxConstants` objektumot.

    A override-okat figyelembe veszi, fallback-el a rendszer-default-ra.
    """
    views = await list_constants_for_tenant(conn, tenant_id, as_of)
    values: dict[TaxConstantKind, Decimal] = {}
    for v in views:
        try:
            kind_enum = TaxConstantKind(v.kind)
        except ValueError:
            # A DB-ben olyan kind szerepel, ami a Python enum-ban még nincs —
            # csendben kihagyjuk (forward-compat)
            continue
        values[kind_enum] = v.effective_value
    return TaxConstants(valid_for=as_of, values=values)


async def create_override(
    conn: AsyncConnection,
    tenant_id: UUID,
    kind: str,
    valid_from: date,
    valid_to: Optional[date],
    value_numeric: Decimal,
    reason: str,
    created_by: UUID,
) -> UUID:
    """Új felülírás (vagy meglévő frissítése).

    Ha a tenant-re már létezik aktív override ezzel a `(kind, valid_from)` párral,
    azt **soft-delete-eljük** (cleared_at), és új sort szúrunk be — így az
    audit-trail teljes.

    A `reason` KÖTELEZŐ, ha hiányzik / üres → ValueError.
    """
    if not reason or not reason.strip():
        raise ValueError(
            "Override-indoklás (reason) kötelező — a felelősség-megosztás miatt "
            "minden módosítás auditálva van."
        )

    # 1. Bármely aktív override soft-delete-elése ugyanezzel a (tenant, kind, valid_from)
    await conn.execute(text("""
        UPDATE tenant_tax_constant_override
           SET cleared_at = now(),
               cleared_by = :user_id,
               cleared_reason = 'Felülírva új override-bal: ' || :new_reason
         WHERE tenant_id = :tenant_id
           AND kind = :kind
           AND valid_from = :valid_from
           AND cleared_at IS NULL
    """), {
        "tenant_id": str(tenant_id),
        "kind": kind,
        "valid_from": valid_from,
        "user_id": str(created_by),
        "new_reason": reason[:100],
    })

    # 2. Új sor beszúrása
    result = await conn.execute(text("""
        INSERT INTO tenant_tax_constant_override
            (tenant_id, kind, valid_from, valid_to, value_numeric, reason, created_by)
        VALUES (:tenant_id, :kind, :valid_from, :valid_to, :value, :reason, :user_id)
        RETURNING id
    """), {
        "tenant_id": str(tenant_id),
        "kind": kind,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "value": value_numeric,
        "reason": reason,
        "user_id": str(created_by),
    })
    row = result.first()
    if row is None:
        raise RuntimeError("INSERT nem adott vissza ID-t — adatbázis-hiba.")
    return row[0]


async def clear_override(
    conn: AsyncConnection,
    tenant_id: UUID,
    kind: str,
    valid_from: date,
    cleared_by: UUID,
    cleared_reason: str,
) -> bool:
    """Reset-to-default: a megadott override-ot soft-delete-eli.

    Returns True ha történt törlés, False ha nem volt mit törölni.
    """
    if not cleared_reason or not cleared_reason.strip():
        raise ValueError(
            "Clear-indoklás (cleared_reason) kötelező — minden módosítás "
            "auditálva van."
        )

    result = await conn.execute(text("""
        UPDATE tenant_tax_constant_override
           SET cleared_at = now(),
               cleared_by = :user_id,
               cleared_reason = :reason
         WHERE tenant_id = :tenant_id
           AND kind = :kind
           AND valid_from = :valid_from
           AND cleared_at IS NULL
    """), {
        "tenant_id": str(tenant_id),
        "kind": kind,
        "valid_from": valid_from,
        "user_id": str(cleared_by),
        "reason": cleared_reason,
    })
    return result.rowcount > 0


async def list_audit_log(
    conn: AsyncConnection,
    tenant_id: UUID,
    kind: Optional[str] = None,
    limit: int = 100,
) -> list[TaxConstantAuditEntry]:
    """Audit-log lista — minden override (aktív + clear-elt) a tenant-re."""
    where_kind = " AND o.kind = :kind " if kind else ""
    q = text(f"""
        SELECT o.id, o.kind, o.valid_from, o.value_numeric,
               o.reason, o.created_at,
               u_c.email AS created_by_email,
               o.cleared_at, o.cleared_reason,
               u_x.email AS cleared_by_email
          FROM tenant_tax_constant_override o
          JOIN app_user u_c ON u_c.id = o.created_by
          LEFT JOIN app_user u_x ON u_x.id = o.cleared_by
         WHERE o.tenant_id = :tenant_id
           {where_kind}
         ORDER BY o.created_at DESC
         LIMIT :limit
    """)
    params = {"tenant_id": str(tenant_id), "limit": limit}
    if kind:
        params["kind"] = kind
    rows = (await conn.execute(q, params)).mappings().all()
    return [
        TaxConstantAuditEntry(
            id=r["id"],
            kind=r["kind"],
            valid_from=r["valid_from"],
            value_numeric=r["value_numeric"],
            reason=r["reason"],
            created_by_email=r["created_by_email"],
            created_at=r["created_at"],
            cleared_at=r["cleared_at"],
            cleared_by_email=r["cleared_by_email"],
            cleared_reason=r["cleared_reason"],
        ) for r in rows
    ]


# ============================================================================
# In-memory helper az engine-tesztekhez (DB nélkül)
# ============================================================================

def apply_override_in_memory(
    base: TaxConstants,
    kind: TaxConstantKind,
    new_value: Decimal,
) -> TaxConstants:
    """Egyszerű felülíró memóriabeli `TaxConstants`-objektumra (DB-mentes
    tesztelés céljából). A tényleges production-loader a DB-t használja.
    """
    new_values = dict(base.values)
    new_values[kind] = new_value
    return TaxConstants(valid_for=base.valid_for, values=new_values)


# Ki-exportálható (csak Sequence típus-hint-hez szükséges import miatt)
__all__ = [
    "TaxConstantView",
    "TaxConstantAuditEntry",
    "list_constants_for_tenant",
    "load_tax_constants_for_engine",
    "create_override",
    "clear_override",
    "list_audit_log",
    "apply_override_in_memory",
    "Sequence",
]

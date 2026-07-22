"""Tax-constants override-aware loader DB-mentes tesztjei.

A teljes DB-flow (REST + RLS + audit) integration-tesztet igényel Docker-Postgres
környezetben. Itt csak a pure-funkcionális `apply_override_in_memory` helper-t
és a `TaxConstantView` dataclass-t teszteljük."""
from datetime import date
from decimal import Decimal

from payroll_api.services.payroll_engine import TaxConstantKind, TaxConstants
from payroll_api.services.tax_constants_service import (
    TaxConstantView,
    apply_override_in_memory,
)


def test_apply_override_replaces_one_value():
    """`apply_override_in_memory` egy mezőt cserél, a többi marad."""
    base = TaxConstants(
        valid_for=date(2026, 1, 1),
        values={
            TaxConstantKind.TAX_ADVANCE_RATE_PERCENT: Decimal("15"),
            TaxConstantKind.SZOCHO_RATE_PERCENT: Decimal("13"),
        },
    )
    updated = apply_override_in_memory(
        base,
        TaxConstantKind.SZOCHO_RATE_PERCENT,
        Decimal("12"),
    )

    # Új érték
    assert updated.values[TaxConstantKind.SZOCHO_RATE_PERCENT] == Decimal("12")
    # Régi érték érintetlen
    assert updated.values[TaxConstantKind.TAX_ADVANCE_RATE_PERCENT] == Decimal("15")
    # `valid_for` változatlan
    assert updated.valid_for == date(2026, 1, 1)
    # Az eredeti `base` immutable maradt
    assert base.values[TaxConstantKind.SZOCHO_RATE_PERCENT] == Decimal("13")


def test_apply_override_adds_new_kind_if_not_present():
    """Ha a kind nincs a `base`-ben, az override felveszi."""
    base = TaxConstants(
        valid_for=date(2026, 1, 1),
        values={TaxConstantKind.TAX_ADVANCE_RATE_PERCENT: Decimal("15")},
    )
    updated = apply_override_in_memory(
        base,
        TaxConstantKind.MOTHERLY_YEARLY_SZOCHO_CAP,
        Decimal("34356720"),
    )
    assert updated.values[TaxConstantKind.MOTHERLY_YEARLY_SZOCHO_CAP] == Decimal("34356720")


def test_tax_constant_view_dataclass_fields():
    """Sanity: a `TaxConstantView` minden mező-szerkezete megvan a UI-számára."""
    v = TaxConstantView(
        kind="szocho_rate_percent",
        valid_from=date(2026, 1, 1),
        valid_to=date(2026, 12, 31),
        system_default_value=Decimal("13"),
        effective_value=Decimal("12"),
        is_overridden=True,
        override_reason="NAV-tájékoztató szerint 2026.06.01-től 12%",
    )
    assert v.kind == "szocho_rate_percent"
    assert v.is_overridden is True
    assert v.effective_value != v.system_default_value

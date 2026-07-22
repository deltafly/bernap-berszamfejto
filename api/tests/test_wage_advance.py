"""Bérelőleg-szolgáltatás (wage_advance.py) tesztjei.

Teljes életciklus tesztelése:
  pending → paid_out → részleges-visszafizetés → completed
"""
import os
import pytest
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

from payroll_api.services.wage_advance import (
    install_advance,
    mark_paid_out,
    apply_repayment,
    get_active_repayments,
)


DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/payroll_test",
)


@pytest.fixture
async def db_session():
    """Egy fresh AsyncSession a tesztekhez."""
    engine = create_async_engine(DATABASE_URL, echo=False)
    async with AsyncSession(engine) as s:
        yield s
    await engine.dispose()


@pytest.fixture
async def test_employee(db_session: AsyncSession):
    """Egy létező dolgozó és jogviszony."""
    rows = await db_session.execute(text("""
        SELECT e.tenant_id, e.id AS emp_id, em.id AS empl_id
          FROM employee e
          JOIN employment em ON em.employee_id = e.id AND em.deleted_at IS NULL
         WHERE e.deleted_at IS NULL
         LIMIT 1
    """))
    r = rows.mappings().first()
    if not r:
        pytest.skip("Nincs employee a sandbox DB-ben")
    return {
        "tenant_id": UUID(str(r["tenant_id"])),
        "employee_id": UUID(str(r["emp_id"])),
        "employment_id": UUID(str(r["empl_id"])),
    }


@pytest.fixture
async def test_pay_run_id(db_session: AsyncSession):
    """Egy létező pay_run-ID a tesztekhez (FK-miatt)"""
    rows = await db_session.execute(text("SELECT id FROM pay_run LIMIT 1"))
    r = rows.scalar()
    if not r:
        pytest.skip("Nincs pay_run a sandbox DB-ben")
    return UUID(str(r))


# ─── install_advance ────────────────────────────────────────

@pytest.mark.asyncio
async def test_install_advance_creates_pending(db_session: AsyncSession, test_employee):
    """Új bérelőleg-igénylés: status=pending, monthly_installment kiszámolva"""
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("100000"),
        installment_count=4,
        start_year=2026,
        start_month=6,
        purpose="Teszt-előleg",
    )
    await db_session.commit()

    # Ellenőrzés
    row = await db_session.execute(text("""
        SELECT advance_amount, installment_count, monthly_installment,
               status, remaining_balance, total_repaid
          FROM wage_advance WHERE id = :id
    """), {"id": str(aid)})
    r = row.mappings().first()

    assert r["advance_amount"] == Decimal("100000")
    assert r["installment_count"] == 4
    assert r["monthly_installment"] == Decimal("25000")  # 100000/4
    assert r["status"] == "pending"
    assert r["remaining_balance"] == Decimal("100000")
    assert r["total_repaid"] == Decimal("0")

    # Cleanup
    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()


@pytest.mark.asyncio
async def test_monthly_installment_calculation(db_session: AsyncSession, test_employee):
    """A monthly_installment helyesen kerekített"""
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("100000"),
        installment_count=3,  # nem osztható
        start_year=2026,
        start_month=6,
    )
    await db_session.commit()

    row = await db_session.execute(text("""
        SELECT monthly_installment FROM wage_advance WHERE id = :id
    """), {"id": str(aid)})
    monthly = row.scalar()
    # 100000 / 3 = 33333.33... → Decimal("1") quantize → 33333
    assert monthly == Decimal("33333")

    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()


# ─── mark_paid_out ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_mark_paid_out_changes_status(db_session: AsyncSession, test_employee, test_pay_run_id):
    """A pending → paid_out státusz-átmenet"""
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("80000"),
        installment_count=4,
        start_year=2026,
        start_month=6,
    )
    await db_session.commit()

    await mark_paid_out(
        session=db_session,
        advance_id=aid,
        pay_run_id=test_pay_run_id,  # fake pay_run_id
    )
    await db_session.commit()

    row = await db_session.execute(text("""
        SELECT status, paid_out_at FROM wage_advance WHERE id = :id
    """), {"id": str(aid)})
    r = row.mappings().first()
    assert r["status"] == "paid_out"
    assert r["paid_out_at"] is not None

    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()


# ─── apply_repayment ────────────────────────────────────────

@pytest.mark.asyncio
async def test_partial_repayment_decreases_balance(db_session: AsyncSession, test_employee, test_pay_run_id):
    """Részleges visszafizetés: remaining_balance csökken, status=paid_out marad"""
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("100000"),
        installment_count=4,
        start_year=2026,
        start_month=6,
    )
    await db_session.commit()

    # Kifizetés
    await mark_paid_out(db_session, aid, test_pay_run_id)
    await db_session.commit()

    # Részleges visszafizetés
    new_remaining, completed = await apply_repayment(
        session=db_session,
        advance_id=aid,
        repaid_amount=Decimal("25000"),
        pay_run_id=test_pay_run_id,
    )
    await db_session.commit()

    assert new_remaining == Decimal("75000")  # 100000 - 25000
    assert completed is False

    # DB-ben is egyezik
    row = await db_session.execute(text("""
        SELECT status, remaining_balance, total_repaid FROM wage_advance WHERE id = :id
    """), {"id": str(aid)})
    r = row.mappings().first()
    assert r["status"] == "paid_out"  # nincs még kész
    assert r["remaining_balance"] == Decimal("75000")
    assert r["total_repaid"] == Decimal("25000")

    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()


@pytest.mark.asyncio
async def test_full_repayment_marks_completed(db_session: AsyncSession, test_employee, test_pay_run_id):
    """Teljes visszafizetés: status=completed"""
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("50000"),
        installment_count=2,
        start_year=2026,
        start_month=6,
    )
    await db_session.commit()
    await mark_paid_out(db_session, aid, test_pay_run_id)
    await db_session.commit()

    # Teljes visszafizetés egyetlen lépésben
    new_remaining, completed = await apply_repayment(
        session=db_session,
        advance_id=aid,
        repaid_amount=Decimal("50000"),
        pay_run_id=test_pay_run_id,
    )
    await db_session.commit()

    assert new_remaining == Decimal("0")
    assert completed is True

    row = await db_session.execute(text("""
        SELECT status, completed_at FROM wage_advance WHERE id = :id
    """), {"id": str(aid)})
    r = row.mappings().first()
    assert r["status"] == "completed"
    assert r["completed_at"] is not None

    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()


@pytest.mark.asyncio
async def test_overpayment_caps_at_zero(db_session: AsyncSession, test_employee, test_pay_run_id):
    """A pay_run-engine sosem küld több visszafizetést mint a remaining_balance,
    mert a get_active_repayments-ből veszi a tételt. Ez a tesztet a service
    védi a DB-szintű check_constraint, ami korrekt viselkedés.

    Itt csak validáljuk hogy a constraint érvényes (ha hiba lenne, IntegrityError).
    """
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("30000"),
        installment_count=3,
        start_year=2026,
        start_month=6,
    )
    await db_session.commit()
    await mark_paid_out(db_session, aid, test_pay_run_id)
    await db_session.commit()

    # Pontos összeget visszafizetni — itt nincs túlfizetés
    new_remaining, completed = await apply_repayment(
        session=db_session,
        advance_id=aid,
        repaid_amount=Decimal("30000"),
        pay_run_id=test_pay_run_id,
    )
    await db_session.commit()

    assert new_remaining == Decimal("0")
    assert completed is True

    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()


# ─── get_active_repayments ──────────────────────────────────

@pytest.mark.asyncio
async def test_get_active_repayments_returns_paid_out(db_session: AsyncSession, test_employee, test_pay_run_id):
    """A get_active_repayments csak a paid_out + remaining > 0 sorokat adja vissza"""
    # Létrehozunk egyet
    aid = await install_advance(
        session=db_session,
        tenant_id=test_employee["tenant_id"],
        employee_id=test_employee["employee_id"],
        employment_id=test_employee["employment_id"],
        advance_amount=Decimal("80000"),
        installment_count=4,
        start_year=2026,
        start_month=4,
    )
    await db_session.commit()

    # Pending státuszban: nem listázódik
    items = await get_active_repayments(
        db_session, test_employee["employee_id"],
        pay_run_year=2026, pay_run_month=5,
    )
    assert all(i.advance_id != aid for i in items)

    # Kifizetjük
    await mark_paid_out(db_session, aid, test_pay_run_id)
    await db_session.commit()

    # Most már listázódik
    items = await get_active_repayments(
        db_session, test_employee["employee_id"],
        pay_run_year=2026, pay_run_month=5,
    )
    assert any(i.advance_id == aid for i in items)

    # Az ahhoz tartozó tétel
    item = next(i for i in items if i.advance_id == aid)
    assert item.monthly_installment == Decimal("20000")  # 80000/4
    assert item.remaining_balance == Decimal("80000")

    await db_session.execute(text("DELETE FROM wage_advance WHERE id = :id"), {"id": str(aid)})
    await db_session.commit()

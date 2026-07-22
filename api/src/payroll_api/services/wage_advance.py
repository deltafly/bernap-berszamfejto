"""Bérelőleg-követés szolgáltatás.

Egy bérelőleg-igénylés életciklusa:
  1. pending → igénylés benyújtva
  2. paid_out → fizetésnapon kifizetve, megkezdődik a visszavásárlás
  3. completed → teljes visszafizetve

A pay_run-onkénti levonás:
  - A wage_advance.monthly_installment automatikusan levonódik a nettóból
  - Mt. 161. § szerint max nettó 33%-a lehet
  - Ha az adott hónapban nem férne be → csonkolva, a maradék áthelyeződik
    a következő hónapra
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class WageAdvanceRepaymentItem:
    advance_id: UUID
    monthly_installment: Decimal
    remaining_balance: Decimal


async def get_active_repayments(
    session: AsyncSession,
    employee_id: UUID,
    pay_run_year: int,
    pay_run_month: int,
) -> list[WageAdvanceRepaymentItem]:
    """A pay_run hónapjára esedékes bérelőleg-visszafizetéseket adja vissza.

    Csak azok aktívak amelyek:
      - status = paid_out
      - start_repayment_year/month <= pay_run_year/month
      - remaining_balance > 0
    """
    rows = await session.execute(text("""
        SELECT id, monthly_installment, remaining_balance
          FROM wage_advance
         WHERE employee_id = :eid
           AND status = 'paid_out'
           AND remaining_balance > 0
           AND (start_repayment_year < :y OR
                (start_repayment_year = :y AND start_repayment_month <= :m))
         ORDER BY paid_out_at  -- régebbi igénylés priori
    """), {"eid": str(employee_id), "y": pay_run_year, "m": pay_run_month})

    return [
        WageAdvanceRepaymentItem(
            advance_id=UUID(str(r["id"])),
            monthly_installment=Decimal(str(r["monthly_installment"])),
            remaining_balance=Decimal(str(r["remaining_balance"])),
        )
        for r in rows.mappings()
    ]


async def apply_repayment(
    session: AsyncSession,
    advance_id: UUID,
    repaid_amount: Decimal,
    pay_run_id: UUID,
) -> tuple[Decimal, bool]:
    """Egy bérelőleg-visszafizetést alkalmaz (csökkenti a remaining_balance-t).

    Returns: (új remaining_balance, completed?)
    """
    # Kiolvas
    row = await session.execute(text("""
        SELECT remaining_balance, advance_amount, total_repaid
          FROM wage_advance WHERE id = :id
    """), {"id": str(advance_id)})
    cur = row.mappings().first()
    if not cur:
        raise ValueError(f"wage_advance nem található: {advance_id}")

    remaining = Decimal(str(cur["remaining_balance"]))
    new_remaining = max(remaining - repaid_amount, Decimal("0"))
    new_repaid = Decimal(str(cur["total_repaid"])) + repaid_amount
    completed = new_remaining == 0

    await session.execute(text("""
        UPDATE wage_advance
           SET remaining_balance = :rem,
               total_repaid = :tr,
               status = CASE WHEN :is_completed THEN 'completed'::wage_advance_status
                             ELSE status END,
               completed_at = CASE WHEN :is_completed THEN now() ELSE completed_at END,
               updated_at = now()
         WHERE id = :id
    """), {
        "rem": new_remaining,
        "tr": new_repaid,
        "is_completed": completed,
        "id": str(advance_id),
    })

    return new_remaining, completed


async def install_advance(
    session: AsyncSession,
    tenant_id: UUID,
    employee_id: UUID,
    employment_id: UUID,
    advance_amount: Decimal,
    installment_count: int,
    start_year: int,
    start_month: int,
    purpose: str = "",
) -> UUID:
    """Új bérelőleg-igénylés rögzítése (status=pending)."""
    monthly = (advance_amount / installment_count).quantize(Decimal("1"))
    row = await session.execute(text("""
        INSERT INTO wage_advance (
          tenant_id, employee_id, employment_id,
          advance_amount, purpose, request_date,
          installment_count, monthly_installment,
          start_repayment_year, start_repayment_month,
          status, remaining_balance
        ) VALUES (
          :tid, :eid, :emid,
          :amount, :purpose, CURRENT_DATE,
          :ic, :mi,
          :sy, :sm,
          'pending', :amount
        )
        RETURNING id
    """), {
        "tid": str(tenant_id), "eid": str(employee_id), "emid": str(employment_id),
        "amount": advance_amount, "purpose": purpose,
        "ic": installment_count, "mi": monthly,
        "sy": start_year, "sm": start_month,
    })
    return UUID(str(row.scalar()))


async def mark_paid_out(
    session: AsyncSession,
    advance_id: UUID,
    pay_run_id: UUID,
) -> None:
    """A bérelőleget kifizettük → státusz `paid_out`."""
    await session.execute(text("""
        UPDATE wage_advance
           SET status = 'paid_out',
               paid_out_at = now(),
               paid_out_pay_run_id = :prid,
               updated_at = now()
         WHERE id = :id AND status = 'pending'
    """), {"id": str(advance_id), "prid": str(pay_run_id)})

"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-09
"""
from pathlib import Path

from alembic import op


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """A 001_initial_schema.sql tartalmát futtatja egy lépésben.

    A fájlt a projekt gyökerében lévő `db/` mappában keressük (vagy az
    alembic szülőkönyvtárában).
    """
    sql_path = Path(__file__).resolve().parents[2] / "db" / "001_initial_schema.sql"
    if not sql_path.exists():
        # Fallback: keresd a workdir-ben
        sql_path = Path("/home/claude/workdir/001_initial_schema.sql")
    sql = sql_path.read_text(encoding="utf-8")
    # Az alembic statement-batchere nem kezeli jól a multi-statement SQL-t,
    # ezért közvetlen exec-uvalva
    op.get_bind().exec_driver_sql(sql)


def downgrade() -> None:
    """Teljes drop — csak dev-ben!"""
    op.execute("""
        DROP SCHEMA public CASCADE;
        CREATE SCHEMA public;
    """)

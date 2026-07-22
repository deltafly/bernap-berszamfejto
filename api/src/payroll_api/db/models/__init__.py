"""SQLAlchemy ORM modellek — kulcs entitások a Phase 1-2 API-hoz.

A teljes 42 táblás séma a `001_initial_schema.sql`-ben van; itt csak azok a
modellek vannak, amikre az API direkt query-zik. A többi táblát később
adjuk hozzá szükség szerint (vagy raw SQL-lel érjük el).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _pg_enum(name: str, *values: str) -> Enum:
    """A DB-ben már létező natív PG-enumhoz köt (a migráció hozza létre).

    String-ként mappelve az ORM VARCHAR-t küldene → asyncpg
    DatatypeMismatchError beszúráskor, ill. „operator does not exist:
    <enum> = character varying" enum-oszlopra szűréskor.
    """
    return Enum(*values, name=name, native_enum=True, create_type=False)


# ----------------------------------------------------------------------------
# Tenant + Auth
# ----------------------------------------------------------------------------

class Tenant(Base):
    __tablename__ = "tenant"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(
        _pg_enum("tenant_kind", "direct_company", "accounting_office"), nullable=False)
    subscription_tier: Mapped[str] = mapped_column(
        _pg_enum("subscription_tier", "free", "starter", "pro", "enterprise"),
        default="free")
    subscription_active_until: Mapped[Optional[date]] = mapped_column(Date)
    max_employees: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("tenant.id"), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(200))
    phone_e164: Mapped[Optional[str]] = mapped_column(String(20))
    password_hash: Mapped[Optional[str]] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    language: Mapped[str] = mapped_column(
        _pg_enum("language", "hu", "en"), default="hu")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class UserRole(Base):
    __tablename__ = "user_role"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("app_user.id"), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("tenant.id"), nullable=False)
    company_id: Mapped[Optional[UUID]] = mapped_column(PgUUID)
    role: Mapped[str] = mapped_column(
        _pg_enum("app_role", "super_admin", "tenant_admin", "hr_manager",
                 "accountant", "manager", "employee"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


# ----------------------------------------------------------------------------
# Master data
# ----------------------------------------------------------------------------

class Company(Base):
    __tablename__ = "company"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("tenant.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_number: Mapped[Optional[str]] = mapped_column(String(13))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Employee(Base):
    __tablename__ = "employee"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("tenant.id"), nullable=False)
    company_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("company.id"), nullable=False)
    user_id: Mapped[Optional[UUID]] = mapped_column(PgUUID, ForeignKey("app_user.id"))
    personnel_number: Mapped[Optional[str]] = mapped_column(String(20))
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    birth_date: Mapped[Optional[date]] = mapped_column(Date)
    # A DB-ben 'gender' natív PG-enum (sql/001: CREATE TYPE gender AS ENUM
    # ('male','female')). String(10)-ként a beszúrás VARCHAR-t küld →
    # asyncpg DatatypeMismatchError. A meglévő enumhoz kötjük (create_type
    # =False, mert a migráció már létrehozta).
    gender: Mapped[Optional[str]] = mapped_column(
        Enum("male", "female", name="gender", native_enum=True, create_type=False)
    )
    tax_id: Mapped[Optional[str]] = mapped_column(String(10))
    social_security_id: Mapped[Optional[str]] = mapped_column(String(11))
    email: Mapped[Optional[str]] = mapped_column(String(200))
    phone_e164: Mapped[Optional[str]] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    employments: Mapped[list[Employment]] = relationship(
        back_populates="employee", cascade="all, delete-orphan"
    )


class Employment(Base):
    __tablename__ = "employment"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, nullable=False)
    employee_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("employee.id"), nullable=False)
    kind: Mapped[str] = mapped_column(
        _pg_enum("employment_kind", "foglalkozas_fo", "foglalkozas_resz",
                 "foglalkozas_mellek", "nyugdijas_alkalmazott", "megbizas",
                 "tag", "egyeni_vallalkozo", "eva_vallalkozo", "kieg_tev",
                 "mellek_36ora", "ekho_15", "ekho_111", "alkalmi_munka",
                 "egyszerusitett_foglalkoztatas"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    income_type: Mapped[str] = mapped_column(
        _pg_enum("income_type", "monthly_salary", "hourly_wage",
                 "entrepreneur_withdrawal"), nullable=False)
    weekly_hours: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    agreed_wage: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    apply_minimum_wage: Mapped[bool] = mapped_column(Boolean, default=True)
    pay_via_transfer: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    employee: Mapped[Employee] = relationship(back_populates="employments")


# ----------------------------------------------------------------------------
# Time & attendance
# ----------------------------------------------------------------------------

class TimeEntry(Base):
    __tablename__ = "time_entry"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, nullable=False)
    employee_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("employee.id"), nullable=False)
    direction: Mapped[str] = mapped_column(
        _pg_enum("time_entry_direction", "clock_in", "clock_out"), nullable=False)
    kind: Mapped[str] = mapped_column(
        _pg_enum("time_entry_kind", "mobile_nfc", "mobile_qr", "mobile_manual",
                 "web_admin_manual", "system_inferred", "correction"),
        nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    device_id: Mapped[Optional[str]] = mapped_column(String(100))
    gps_lat: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 6))
    gps_lng: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 6))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[UUID]] = mapped_column(PgUUID)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


# ----------------------------------------------------------------------------
# Time-off
# ----------------------------------------------------------------------------

class TimeOffRequest(Base):
    __tablename__ = "time_off_request"

    id: Mapped[UUID] = mapped_column(PgUUID, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PgUUID, nullable=False)
    employee_id: Mapped[UUID] = mapped_column(PgUUID, ForeignKey("employee.id"), nullable=False)
    time_off_type_id: Mapped[UUID] = mapped_column(PgUUID, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    working_days_count: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    state: Mapped[str] = mapped_column(
        _pg_enum("time_off_request_state", "draft", "submitted", "approved",
                 "rejected", "cancelled", "cancellation_requested"),
        default="draft", nullable=False)
    requested_by_user_id: Mapped[Optional[UUID]] = mapped_column(PgUUID)
    requested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    decided_by_user_id: Mapped[Optional[UUID]] = mapped_column(PgUUID)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))

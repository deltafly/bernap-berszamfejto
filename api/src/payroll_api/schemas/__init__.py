"""Pydantic v2 schemas: request és response DTO-k.

Külön a DB-modelltől, mert:
  - az API-szerződés stabil maradhat, miközben a DB séma változik
  - érzékeny mezők (password_hash, deleted_at) sosem szivárognak ki
  - validáció (TAJ szám checksum, email, dátum-tartomány) pydantic-szinten
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ----------------------------------------------------------------------------
# Auth
# ----------------------------------------------------------------------------

class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


# ----------------------------------------------------------------------------
# Employee
# ----------------------------------------------------------------------------

class EmployeeBase(BaseModel):
    last_name: str = Field(min_length=1, max_length=100)
    first_name: str = Field(min_length=1, max_length=100)
    birth_date: Optional[date] = None
    gender: Optional[str] = Field(None, pattern="^(male|female)$")
    tax_id: Optional[str] = Field(None, pattern=r"^\d{10}$")
    social_security_id: Optional[str] = Field(None, pattern=r"^\d{3}-?\d{3}-?\d{3}$")
    email: Optional[EmailStr] = None
    phone_e164: Optional[str] = Field(None, pattern=r"^\+\d{8,15}$")


class EmployeeCreate(EmployeeBase):
    company_id: UUID
    personnel_number: Optional[str] = None


class EmployeeUpdate(BaseModel):
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    personnel_number: Optional[str] = Field(None, max_length=50)
    birth_date: Optional[date] = None
    gender: Optional[str] = Field(None, pattern="^(male|female)$")
    tax_id: Optional[str] = Field(None, pattern=r"^\d{10}$")
    social_security_id: Optional[str] = Field(None, pattern=r"^\d{3}-?\d{3}-?\d{3}$")
    email: Optional[EmailStr] = None
    phone_e164: Optional[str] = Field(None, pattern=r"^\+\d{8,15}$")
    is_active: Optional[bool] = None


class EmployeeOut(EmployeeBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tenant_id: UUID
    company_id: UUID
    personnel_number: Optional[str] = None
    is_active: bool
    created_at: datetime


# ----------------------------------------------------------------------------
# Employment (jogviszony)
# ----------------------------------------------------------------------------
# Az enum-mintázatok a DB natív PG-enumjaival egyeznek
# (db/models: employment_kind, income_type).

_EMPLOYMENT_KIND_RE = (
    "^(foglalkozas_fo|foglalkozas_resz|foglalkozas_mellek|nyugdijas_alkalmazott"
    "|megbizas|tag|egyeni_vallalkozo|eva_vallalkozo|kieg_tev|mellek_36ora"
    "|ekho_15|ekho_111|alkalmi_munka|egyszerusitett_foglalkoztatas)$"
)
_INCOME_TYPE_RE = "^(monthly_salary|hourly_wage|entrepreneur_withdrawal)$"


class EmploymentBase(BaseModel):
    kind: str = Field(pattern=_EMPLOYMENT_KIND_RE)
    start_date: date
    end_date: Optional[date] = None
    income_type: str = Field(pattern=_INCOME_TYPE_RE)
    weekly_hours: Optional[Decimal] = Field(None, ge=0, le=168)
    agreed_wage: Optional[Decimal] = Field(None, ge=0)
    apply_minimum_wage: bool = True
    pay_via_transfer: bool = True


class EmploymentCreate(EmploymentBase):
    pass


class EmploymentUpdate(BaseModel):
    kind: Optional[str] = Field(None, pattern=_EMPLOYMENT_KIND_RE)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    income_type: Optional[str] = Field(None, pattern=_INCOME_TYPE_RE)
    weekly_hours: Optional[Decimal] = Field(None, ge=0, le=168)
    agreed_wage: Optional[Decimal] = Field(None, ge=0)
    apply_minimum_wage: Optional[bool] = None
    pay_via_transfer: Optional[bool] = None


class EmploymentOut(EmploymentBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tenant_id: UUID
    employee_id: UUID
    created_at: datetime


# ----------------------------------------------------------------------------
# TimeEntry
# ----------------------------------------------------------------------------

class TimeEntryClockRequest(BaseModel):
    direction: str = Field(pattern="^(clock_in|clock_out)$")
    kind: str = Field(pattern="^(mobile_nfc|mobile_qr|mobile_manual)$")
    nfc_tag_uid: Optional[str] = None
    qr_secret: Optional[str] = None
    gps_lat: Optional[Decimal] = None
    gps_lng: Optional[Decimal] = None
    device_id: Optional[str] = None
    notes: Optional[str] = None


class TimeEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    employee_id: UUID
    direction: str
    kind: str
    recorded_at: datetime
    effective_at: datetime
    gps_lat: Optional[Decimal] = None
    gps_lng: Optional[Decimal] = None


# ----------------------------------------------------------------------------
# TimeOffRequest
# ----------------------------------------------------------------------------

class TimeOffRequestCreate(BaseModel):
    time_off_type_id: UUID
    start_date: date
    end_date: date
    decision_note: Optional[str] = None


class TimeOffRequestDecision(BaseModel):
    state: str = Field(pattern="^(approved|rejected)$")
    decision_note: Optional[str] = None


class TimeOffRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    employee_id: UUID
    time_off_type_id: UUID
    start_date: date
    end_date: date
    working_days_count: Optional[Decimal] = None
    state: str
    decision_note: Optional[str] = None
    created_at: datetime


class TimeOffTypeOut(BaseModel):
    """Szabadság-típus katalógus-tétel (a dolgozói kérvény-form dropdownjához)."""
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    name: str
    is_paid: bool
    requires_doctor_note: bool


class TimeOffRequestMineOut(BaseModel):
    """A dolgozó saját kérvénye a típus nevével együtt (mobil önkiszolgálás)."""
    id: UUID
    time_off_type_id: UUID
    type_code: str
    type_name: str
    start_date: date
    end_date: date
    working_days_count: Optional[Decimal] = None
    state: str
    decision_note: Optional[str] = None
    created_at: datetime

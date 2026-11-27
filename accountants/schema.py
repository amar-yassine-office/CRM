from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from ninja import Schema
from pydantic import Field


# ---------- AccountingFirm Schemas ----------

class AccountingFirmCreateSchema(Schema):
    name: str = Field(..., max_length=255)
    legal_name: str = ""
    firm_code: str = Field(..., max_length=32)
    registration_number: str = ""
    tax_id: str = ""
    email: str = ""
    phone: str = ""
    website: str = ""
    country: str = ""
    city: str = ""
    address: str = ""
    status: str = "active"
    parent_firm_id: Optional[int] = None
    notes: str = ""
    is_active: bool = True


class AccountingFirmUpdateSchema(Schema):
    name: Optional[str] = None
    legal_name: Optional[str] = None
    registration_number: Optional[str] = None
    tax_id: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    status: Optional[str] = None
    parent_firm_id: Optional[int] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class AccountingFirmOutSchema(Schema):
    id: int
    name: str
    legal_name: str
    firm_code: str
    registration_number: str
    tax_id: str
    email: str
    phone: str
    website: str
    country: str
    city: str
    address: str
    status: str
    parent_firm_id: Optional[int] = None
    notes: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------- Accountant Schemas ----------

class AccountantCreateSchema(Schema):
    user_id: Optional[int] = None
    firm_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    employee_code: str = Field(..., max_length=32)
    first_name: str = Field(..., max_length=120)
    last_name: str = Field(..., max_length=120)
    job_title: str = ""
    license_number: str = ""
    employment_type: str = "internal"
    specialization: str = "general_ledger"
    email: str
    phone: str = ""
    hourly_rate: Optional[Decimal] = None
    currency: str = Field(default="USD", max_length=3)
    is_primary: bool = False
    is_active: bool = True
    notes: str = ""


class AccountantUpdateSchema(Schema):
    user_id: Optional[int] = None
    firm_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    job_title: Optional[str] = None
    license_number: Optional[str] = None
    employment_type: Optional[str] = None
    specialization: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    hourly_rate: Optional[Decimal] = None
    currency: Optional[str] = None
    is_primary: Optional[bool] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class AccountantOutSchema(Schema):
    id: int
    full_name: str
    user_id: Optional[int] = None
    firm_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    employee_code: str
    first_name: str
    last_name: str
    job_title: str
    license_number: str
    employment_type: str
    specialization: str
    email: str
    phone: str
    hourly_rate: Optional[Decimal] = None
    currency: str
    is_primary: bool
    is_active: bool
    notes: str
    created_at: datetime
    updated_at: datetime


# ---------- AccountantAssignment Schemas ----------

class AssignmentCreateSchema(Schema):
    accountant_id: int
    role: str = "lead"
    app_label: str
    model_name: str
    object_id: int
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: str = ""


class AssignmentOutSchema(Schema):
    id: int
    accountant_id: int
    accountant_name: str
    role: str
    content_type_id: int
    model_name: str
    object_id: int
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: bool
    notes: str
    created_at: datetime
    updated_at: datetime


# ---------- Summary & Maintenance Schemas ----------

class AccountantsSummarySchema(Schema):
    total_firms: int
    active_firms: int
    total_accountants: int
    active_accountants: int
    internal_count: int
    external_count: int
    active_assignments: int
    expired_pending_review: int
    computed_at: str


class MaintenanceDispatchSchema(Schema):
    expire_task_id: str
    audit_task_id: str
    refresh_task_id: str


class ErrorSchema(Schema):
    detail: str
# FILE: app/schemas.py
from datetime import date
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, field_validator

class LoginRequest(BaseModel):
    username: str
    password: str

class SiteCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    location: str = Field(..., min_length=2, max_length=150)
    status: Literal["active", "completed"] = "active"
    start_date: date

class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    site_id: int

class EmployeeCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    national_id: str = Field(..., min_length=5, max_length=30)
    phone: str = Field(..., min_length=7, max_length=30)
    job_role: str = Field(..., min_length=2, max_length=80)
    department_id: int
    site_id: int
    daily_wage_rate: float = Field(..., gt=0)
    date_joined: date

class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    phone: Optional[str] = Field(None, min_length=7, max_length=30)
    job_role: Optional[str] = Field(None, min_length=2, max_length=80)
    department_id: Optional[int] = None
    site_id: Optional[int] = None
    daily_wage_rate: Optional[float] = Field(None, gt=0)
    effective_from: Optional[date] = None

class AttendanceItem(BaseModel):
    employee_id: int
    status: Literal["Present", "Half-day", "Absent"]
    overtime_hours: float = Field(0.0, ge=0, le=16)
    notes: Optional[str] = Field(None, max_length=255)

class AttendanceBulkSubmit(BaseModel):
    site_id: int
    date: date
    overtime_multiplier: float = Field(1.5, ge=1.0, le=3.0)
    records: List[AttendanceItem]

    @field_validator("date")
    @classmethod
    def no_future_attendance(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Attendance cannot be recorded for a future date.")
        return v

class MaterialCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    unit: Literal["bags", "tonnes", "pieces", "litres", "metres", "cubic metres"]
    site_id: int
    quantity_in_stock: float = Field(0.0, ge=0)
    reorder_level: float = Field(..., ge=0)
    unit_cost: Optional[float] = Field(None, ge=0)

class MaterialTxCreate(BaseModel):
    material_id: int
    type: Literal["received", "issued", "returned"]
    quantity: float = Field(..., gt=0)
    date: date
    recipient_or_dept: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = Field(None, max_length=255)

    @field_validator("date")
    @classmethod
    def no_future_stock_date(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Stock transaction date cannot be in the future.")
        return v

# FILE: app/models.py
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, ForeignKey,
    UniqueConstraint, Text, Table
)
from sqlalchemy.orm import relationship
from app.database import Base

user_site_access = Table(
    "user_site_access",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("site_id", Integer, ForeignKey("sites.id", ondelete="CASCADE"), primary_key=True),
)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(60), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)  # "admin" or "site_manager"
    created_at = Column(DateTime, default=datetime.utcnow)

    assigned_sites = relationship("Site", secondary=user_site_access, back_populates="managers")

class Site(Base):
    __tablename__ = "sites"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, unique=True)
    location = Column(String(150), nullable=False)
    status = Column(String(20), nullable=False, default="active")
    start_date = Column(Date, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    departments = relationship("Department", back_populates="site", cascade="all, delete-orphan")
    employees = relationship("Employee", back_populates="site")
    materials = relationship("Material", back_populates="site")
    managers = relationship("User", secondary=user_site_access, back_populates="assigned_sites")

class Department(Base):
    __tablename__ = "departments"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (UniqueConstraint("name", "site_id", name="uq_dept_per_site"),)

    site = relationship("Site", back_populates="departments")
    employees = relationship("Employee", back_populates="department")

class Employee(Base):
    __tablename__ = "employees"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False, index=True)
    national_id = Column(String(30), unique=True, nullable=False, index=True)
    phone = Column(String(30), nullable=False)
    job_role = Column(String(80), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=False)
    daily_wage_rate = Column(Float, nullable=False)
    date_joined = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, default="active")
    removed_at = Column(DateTime, nullable=True)

    site = relationship("Site", back_populates="employees")
    department = relationship("Department", back_populates="employees")
    wage_history = relationship("WageHistory", back_populates="employee", order_by="WageHistory.effective_from.desc()")
    attendance_records = relationship("Attendance", back_populates="employee")

class WageHistory(Base):
    __tablename__ = "wage_history"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    daily_wage_rate = Column(Float, nullable=False)
    effective_from = Column(Date, nullable=False)
    changed_by = Column(String(60), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    employee = relationship("Employee", back_populates="wage_history")

class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    date = Column(Date, nullable=False, index=True)
    status = Column(String(20), nullable=False)
    overtime_hours = Column(Float, nullable=False, default=0.0)
    daily_rate_snapshot = Column(Float, nullable=False)
    overtime_multiplier = Column(Float, nullable=False, default=1.5)
    notes = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint("employee_id", "date", name="uq_employee_daily_attendance"),)

    employee = relationship("Employee", back_populates="attendance_records")

class Material(Base):
    __tablename__ = "materials"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    unit = Column(String(30), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False)
    quantity_in_stock = Column(Float, nullable=False, default=0.0)
    reorder_level = Column(Float, nullable=False, default=10.0)
    unit_cost = Column(Float, nullable=True)

    __table_args__ = (UniqueConstraint("name", "site_id", name="uq_material_per_site"),)

    site = relationship("Site", back_populates="materials")
    transactions = relationship("MaterialTransaction", back_populates="material", order_by="MaterialTransaction.date.desc()")

class MaterialTransaction(Base):
    __tablename__ = "material_transactions"
    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False)
    type = Column(String(20), nullable=False)
    quantity = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    date = Column(Date, nullable=False, index=True)
    recipient_or_dept = Column(String(120), nullable=True)
    notes = Column(String(255), nullable=True)
    recorded_by = Column(String(60), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    material = relationship("Material", back_populates="transactions")

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(60), nullable=False)
    action = Column(String(80), nullable=False)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=False)
    details = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

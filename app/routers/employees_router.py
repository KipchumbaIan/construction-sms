# FILE: app/routers/employees_router.py
from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Employee, Department, WageHistory, User
from app.schemas import EmployeeCreate, EmployeeUpdate
from app.auth import get_current_user, get_accessible_site_ids, verify_site_access
from app.audit import log_audit

router = APIRouter(prefix="/api/employees", tags=["Employees"])

@router.get("")
def list_employees(
    site_id: Optional[int] = None,
    department_id: Optional[int] = None,
    search: Optional[str] = None,
    include_removed: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_sites = get_accessible_site_ids(user, db)
    q = db.query(Employee).filter(Employee.site_id.in_(allowed_sites))

    if not include_removed:
        q = q.filter(Employee.status == "active")
    if site_id:
        verify_site_access(user, site_id, db)
        q = q.filter(Employee.site_id == site_id)
    if department_id:
        q = q.filter(Employee.department_id == department_id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((Employee.full_name.ilike(term)) | (Employee.national_id.ilike(term)))

    employees = q.order_by(Employee.full_name.asc()).all()
    return [
        {
            "id": e.id,
            "full_name": e.full_name,
            "national_id": e.national_id,
            "phone": e.phone,
            "job_role": e.job_role,
            "department_id": e.department_id,
            "department_name": e.department.name if e.department else "",
            "site_id": e.site_id,
            "site_name": e.site.name if e.site else "",
            "daily_wage_rate": e.daily_wage_rate,
            "date_joined": e.date_joined.isoformat(),
            "status": e.status,
        }
        for e in employees
    ]

@router.post("")
def create_employee(payload: EmployeeCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    verify_site_access(user, payload.site_id, db)
    dept = db.query(Department).filter(Department.id == payload.department_id, Department.site_id == payload.site_id).first()
    if not dept:
        raise HTTPException(status_code=400, detail="Department does not belong to selected site")
    if db.query(Employee).filter(Employee.national_id == payload.national_id).first():
        raise HTTPException(status_code=400, detail="Employee with this National ID already exists")

    emp = Employee(**payload.model_dump())
    db.add(emp)
    db.flush()

    db.add(WageHistory(
        employee_id=emp.id,
        daily_wage_rate=emp.daily_wage_rate,
        effective_from=emp.date_joined,
        changed_by=user.username,
    ))
    log_audit(db, user.username, "EMPLOYEE_CREATED", "employee", emp.id, f"Added {emp.full_name} at KES {emp.daily_wage_rate:,.0f}/day")
    db.commit()
    return {"id": emp.id, "full_name": emp.full_name}

@router.patch("/{employee_id}")
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    verify_site_access(user, emp.site_id, db)

    if payload.site_id and payload.site_id != emp.site_id:
        verify_site_access(user, payload.site_id, db)
        log_audit(db, user.username, "EMPLOYEE_TRANSFER", "employee", emp.id, f"Transferred {emp.full_name} to site ID {payload.site_id}")
        emp.site_id = payload.site_id

    if payload.department_id:
        dept = db.query(Department).filter(Department.id == payload.department_id, Department.site_id == emp.site_id).first()
        if not dept:
            raise HTTPException(status_code=400, detail="Department must belong to the employee's assigned site")
        emp.department_id = payload.department_id

    if payload.full_name is not None:
        emp.full_name = payload.full_name
    if payload.phone is not None:
        emp.phone = payload.phone
    if payload.job_role is not None:
        emp.job_role = payload.job_role

    if payload.daily_wage_rate is not None and payload.daily_wage_rate != emp.daily_wage_rate:
        eff_date = payload.effective_from or date.today()
        old_rate = emp.daily_wage_rate
        emp.daily_wage_rate = payload.daily_wage_rate
        db.add(WageHistory(
            employee_id=emp.id,
            daily_wage_rate=payload.daily_wage_rate,
            effective_from=eff_date,
            changed_by=user.username,
        ))
        log_audit(
            db, user.username, "WAGE_UPDATED", "employee", emp.id,
            f"{emp.full_name}: KES {old_rate:,.0f} -> KES {payload.daily_wage_rate:,.0f} effective {eff_date}"
        )

    db.commit()
    return {"status": "updated", "id": emp.id}

@router.delete("/{employee_id}")
def soft_delete_employee(employee_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    verify_site_access(user, emp.site_id, db)

    emp.status = "removed"
    emp.removed_at = datetime.utcnow()
    log_audit(db, user.username, "EMPLOYEE_REMOVED", "employee", emp.id, f"Soft-deleted {emp.full_name}")
    db.commit()
    return {"status": "removed", "id": emp.id}

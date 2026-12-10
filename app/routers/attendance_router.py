# FILE: app/routers/attendance_router.py
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Employee, Attendance, WageHistory, User
from app.schemas import AttendanceBulkSubmit
from app.auth import get_current_user, verify_site_access
from app.audit import log_audit

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])

def get_effective_wage(employee: Employee, target_date: date, db: Session) -> float:
    history = (
        db.query(WageHistory)
        .filter(WageHistory.employee_id == employee.id, WageHistory.effective_from <= target_date)
        .order_by(WageHistory.effective_from.desc(), WageHistory.id.desc())
        .first()
    )
    return history.daily_wage_rate if history else employee.daily_wage_rate

@router.get("/sheet")
def get_daily_sheet(
    site_id: int,
    sheet_date: date,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_site_access(user, site_id, db)
    if sheet_date > date.today():
        raise HTTPException(status_code=400, detail="Cannot load attendance sheet for a future date")

    existing_records = (
        db.query(Attendance)
        .filter(Attendance.site_id == site_id, Attendance.date == sheet_date)
        .all()
    )
    existing_map = {r.employee_id: r for r in existing_records}

    active_emps = (
        db.query(Employee)
        .filter(Employee.site_id == site_id, Employee.status == "active")
        .order_by(Employee.full_name.asc())
        .all()
    )

    emp_ids = {e.id for e in active_emps}
    all_emps = list(active_emps)
    for rec in existing_records:
        if rec.employee_id not in emp_ids:
            all_emps.append(rec.employee)

    rows = []
    for emp in all_emps:
        rec = existing_map.get(emp.id)
        rows.append({
            "employee_id": emp.id,
            "full_name": emp.full_name,
            "job_role": emp.job_role,
            "department_name": emp.department.name if emp.department else "",
            "daily_wage_rate": rec.daily_rate_snapshot if rec else get_effective_wage(emp, sheet_date, db),
            "status": rec.status if rec else "Present",
            "overtime_hours": rec.overtime_hours if rec else 0.0,
            "notes": rec.notes if rec else "",
            "is_saved": rec is not None,
        })

    return {"site_id": site_id, "date": sheet_date.isoformat(), "employees": rows}

@router.post("/sheet")
def save_daily_sheet(
    payload: AttendanceBulkSubmit,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_site_access(user, payload.site_id, db)
    created_count = 0
    updated_count = 0

    for item in payload.records:
        emp = db.query(Employee).filter(Employee.id == item.employee_id).first()
        if not emp:
            continue

        existing = (
            db.query(Attendance)
            .filter(Attendance.employee_id == emp.id, Attendance.date == payload.date)
            .first()
        )
        effective_rate = get_effective_wage(emp, payload.date, db)

        if existing:
            if (
                existing.status != item.status
                or existing.overtime_hours != item.overtime_hours
                or (existing.notes or "") != (item.notes or "")
            ):
                log_audit(
                    db, user.username, "ATTENDANCE_EDITED", "attendance", existing.id,
                    f"{emp.full_name} ({payload.date}): {existing.status}/{existing.overtime_hours}h -> {item.status}/{item.overtime_hours}h"
                )
                updated_count += 1
            existing.status = item.status
            existing.overtime_hours = item.overtime_hours if item.status != "Absent" else 0.0
            existing.overtime_multiplier = payload.overtime_multiplier
            existing.notes = item.notes
        else:
            rec = Attendance(
                employee_id=emp.id,
                site_id=payload.site_id,
                department_id=emp.department_id,
                date=payload.date,
                status=item.status,
                overtime_hours=item.overtime_hours if item.status != "Absent" else 0.0,
                daily_rate_snapshot=effective_rate,
                overtime_multiplier=payload.overtime_multiplier,
                notes=item.notes,
            )
            db.add(rec)
            created_count += 1

    db.commit()
    return {"message": "Attendance saved", "created": created_count, "updated": updated_count}

from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import get_db, Base
from app.models import (
    Site,
    Department,
    Employee,
    Attendance,
    Material,
    User,
    AuditLog,
)
from app.schemas import SiteCreate, DepartmentCreate
from app.auth import get_current_user, require_admin, get_accessible_site_ids, verify_site_access
from app.audit import log_audit
from app.routers.payroll_router import compute_record_pay

router = APIRouter(prefix="/api/sites", tags=["Sites & Dashboard"])

@router.get("")
def list_sites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    site_ids = get_accessible_site_ids(user, db)
    sites = db.query(Site).filter(Site.id.in_(site_ids)).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "location": s.location,
            "status": s.status,
            "start_date": s.start_date.isoformat(),
            "departments": [{"id": d.id, "name": d.name} for d in s.departments],
        }
        for s in sites
    ]

@router.post("")
def create_site(payload: SiteCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(Site).filter(Site.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Site name already exists")
    site = Site(**payload.model_dump())
    db.add(site)
    db.flush()
    db.add(Department(name="General", site_id=site.id))
    log_audit(db, user.username, "SITE_CREATED", "site", site.id, f"Added site {site.name} ({site.location})")
    db.commit()
    db.refresh(site)
    return {"id": site.id, "name": site.name}

@router.delete("/{site_id}")
def delete_site(site_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    site_name = site.name
    emp_ids = [row[0] for row in db.query(Employee.id).filter(Employee.site_id == site_id).all()]
    mat_ids = [row[0] for row in db.query(Material.id).filter(Material.site_id == site_id).all()]
    dept_ids = [row[0] for row in db.query(Department.id).filter(Department.site_id == site_id).all()]

    # Detach site from any site managers via ORM relationship
    for u in db.query(User).all():
        if hasattr(u, "assigned_sites") and site in u.assigned_sites:
            u.assigned_sites.remove(site)
    db.flush()

    # Delete rows in reverse dependency order across all SQLAlchemy tables
    for table in reversed(Base.metadata.sorted_tables):
        if table.name == Site.__tablename__:
            continue
        for col in table.columns:
            fk_targets = {fk.column.table.name for fk in col.foreign_keys}
            if Employee.__tablename__ in fk_targets and emp_ids:
                db.execute(table.delete().where(col.in_(emp_ids)))
            elif Material.__tablename__ in fk_targets and mat_ids:
                db.execute(table.delete().where(col.in_(mat_ids)))
            elif Department.__tablename__ in fk_targets and dept_ids:
                db.execute(table.delete().where(col.in_(dept_ids)))
            elif Site.__tablename__ in fk_targets:
                db.execute(table.delete().where(col == site_id))

    db.execute(Site.__table__.delete().where(Site.__table__.c.id == site_id))
    log_audit(db, user.username, "SITE_REMOVED", "site", site_id, f"Deleted site {site_name} and all linked records")
    db.commit()
    return {"status": "removed", "id": site_id}

@router.post("/departments")
def create_department(payload: DepartmentCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    verify_site_access(user, payload.site_id, db)
    dept = Department(**payload.model_dump())
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return {"id": dept.id, "name": dept.name, "site_id": dept.site_id}

@router.get("/dashboard/summary")
def dashboard_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    site_ids = get_accessible_site_ids(user, db)
    sites = db.query(Site).filter(Site.id.in_(site_ids)).all()
    today = date.today()
    month_start = today.replace(day=1)

    cards = []
    for s in sites:
        active_emp_count = (
            db.query(Employee)
            .filter(Employee.site_id == s.id, Employee.status == "active")
            .count()
        )
        today_att = db.query(Attendance).filter(Attendance.site_id == s.id, Attendance.date == today).all()
        present_today = sum(1 for a in today_att if a.status in ("Present", "Half-day"))

        period_att = (
            db.query(Attendance)
            .filter(Attendance.site_id == s.id, Attendance.date >= month_start, Attendance.date <= today)
            .all()
        )
        wages_payable = round(sum(compute_record_pay(a)["total_pay"] for a in period_att), 2)

        low_stock_items = (
            db.query(Material)
            .filter(Material.site_id == s.id, Material.quantity_in_stock <= Material.reorder_level)
            .all()
        )

        cards.append({
            "site_id": s.id,
            "site_name": s.name,
            "location": s.location,
            "status": s.status,
            "active_employees": active_emp_count,
            "present_today": present_today,
            "marked_today": len(today_att),
            "wages_payable_mtd": wages_payable,
            "low_stock_count": len(low_stock_items),
            "low_stock_names": [f"{m.name} ({m.quantity_in_stock} {m.unit})" for m in low_stock_items],
        })

    recent_audits = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10).all()
    return {
        "date": today.isoformat(),
        "period_start": month_start.isoformat(),
        "sites": cards,
        "audit_logs": [
            {
                "actor": a.actor,
                "action": a.action,
                "details": a.details,
                "timestamp": a.timestamp.strftime("%Y-%m-%d %H:%M"),
            }
            for a in recent_audits
        ],
    }

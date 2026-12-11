from datetime import date
from sqlalchemy.orm import Session
from app.models import User, Site, Department, Employee, WageHistory, Attendance, Material
from app.auth import hash_password

def _sync_admin_name(db: Session):
    admin_user = db.query(User).filter(User.username == "admin").first()
    if admin_user and admin_user.full_name != "Ian Kipchumba (Director)":
        admin_user.full_name = "Ian Kipchumba (Director)"
        db.commit()

def seed_initial_data(db: Session):
    _sync_admin_name(db)
    if db.query(User).count() > 0:
        return

    admin = User(
        username="admin",
        full_name="Ian Kipchumba (Director)",
        password_hash=hash_password("admin123"),
        role="admin",
    )
    manager = User(
        username="manager_nairobi",
        full_name="Site Manager Nairobi",
        password_hash=hash_password("manager123"),
        role="site_manager",
    )
    db.add_all([admin, manager])
    db.flush()

    site1 = Site(
        name="Kilimani Towers",
        location="Kilimani, Nairobi",
        status="active",
        start_date=date(2026, 1, 10),
    )
    site2 = Site(
        name="Westlands Commercial Hub",
        location="Westlands, Nairobi",
        status="active",
        start_date=date(2026, 2, 1),
    )
    db.add_all([site1, site2])
    db.flush()

    manager.assigned_sites.append(site1)

    d1_gen = Department(name="General", site_id=site1.id)
    d1_mas = Department(name="Masonry", site_id=site1.id)
    d1_ele = Department(name="Electrical", site_id=site1.id)
    d2_gen = Department(name="General", site_id=site2.id)
    d2_plu = Department(name="Plumbing", site_id=site2.id)
    db.add_all([d1_gen, d1_mas, d1_ele, d2_gen, d2_plu])
    db.flush()

    workers = [
        Employee(
            full_name="Samuel Kamau",
            national_id="28451902",
            phone="+254712001101",
            job_role="Master Mason",
            daily_wage_rate=1800.0,
            date_joined=date(2026, 1, 12),
            status="active",
            site_id=site1.id,
            department_id=d1_mas.id,
        ),
        Employee(
            full_name="Peter Otieno",
            national_id="31984721",
            phone="+254722001102",
            job_role="Electrician",
            daily_wage_rate=2000.0,
            date_joined=date(2026, 1, 15),
            status="active",
            site_id=site1.id,
            department_id=d1_ele.id,
        ),
        Employee(
            full_name="Faith Njeri",
            national_id="34019283",
            phone="+254733001103",
            job_role="Site Clerk",
            daily_wage_rate=1500.0,
            date_joined=date(2026, 1, 15),
            status="active",
            site_id=site1.id,
            department_id=d1_gen.id,
        ),
        Employee(
            full_name="Hassan Mohamed",
            national_id="29765432",
            phone="+254711002201",
            job_role="Plumber",
            daily_wage_rate=1750.0,
            date_joined=date(2026, 2, 3),
            status="active",
            site_id=site2.id,
            department_id=d2_plu.id,
        ),
    ]
    db.add_all(workers)
    db.flush()

    for w in workers:
        db.add(
            WageHistory(
                employee_id=w.id,
                daily_wage_rate=w.daily_wage_rate,
                effective_from=w.date_joined,
                changed_by="admin",
                reason="Initial onboarding rate",
            )
        )

    today = date.today()
    db.add_all([
        Attendance(
            employee_id=workers[0].id,
            site_id=site1.id,
            date=today,
            status="Present",
            overtime_hours=2.0,
            overtime_multiplier=1.5,
            daily_wage_snapshot=workers[0].daily_wage_rate,
            notes="Slab alignment",
        ),
        Attendance(
            employee_id=workers[1].id,
            site_id=site1.id,
            date=today,
            status="Present",
            overtime_hours=0.0,
            overtime_multiplier=1.5,
            daily_wage_snapshot=workers[1].daily_wage_rate,
            notes="Conduit wiring",
        ),
    ])

    db.add_all([
        Material(
            name="Bamburi Power Plus Cement (50kg)",
            unit="bags",
            quantity_in_stock=18,
            reorder_level=25,
            site_id=site1.id,
        ),
        Material(
            name="Y12 High-Tensile Steel Rebar",
            unit="bars",
            quantity_in_stock=120,
            reorder_level=50,
            site_id=site1.id,
        ),
        Material(
            name="PPR Water Pipe (25mm)",
            unit="lengths",
            quantity_in_stock=12,
            reorder_level=20,
            site_id=site2.id,
        ),
    ])

    db.commit()
    _sync_admin_name(db)

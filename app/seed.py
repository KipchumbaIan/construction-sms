# FILE: app/seed.py
from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models import User, Site, Department, Employee, WageHistory, Attendance, Material, MaterialTransaction
from app.auth import hash_password

def seed_initial_data(db: Session):
    if db.query(User).first():
        return

    today = date.today()
    s1 = Site(name="Kilimani Heights Apartments", location="Argwings Kodhek Rd, Nairobi", status="active", start_date=today - timedelta(days=90))
    s2 = Site(name="Eldoret Logistics Hub", location="Uganda Road, Eldoret", status="active", start_date=today - timedelta(days=45))
    db.add_all([s1, s2])
    db.flush()

    admin = User(username="admin", full_name="Ian Kipchumba (Director)", password_hash=hash_password("admin123"), role="admin")
    manager1 = User(username="manager_nairobi", full_name="David Ochieng (Site Eng.)", password_hash=hash_password("site123"), role="site_manager", assigned_sites=[s1])
    db.add_all([admin, manager1])

    d_masonry1 = Department(name="Masonry", site_id=s1.id)
    d_elec1 = Department(name="Electrical", site_id=s1.id)
    d_plumb1 = Department(name="Plumbing", site_id=s1.id)
    d_masonry2 = Department(name="Masonry", site_id=s2.id)
    d_steel2 = Department(name="Steel Fixing", site_id=s2.id)
    db.add_all([d_masonry1, d_elec1, d_plumb1, d_masonry2, d_steel2])
    db.flush()

    sample_staff = [
        ("Peter Kamau", "29481022", "0712345601", "Lead Mason", d_masonry1.id, s1.id, 1800.0),
        ("John Mwangi", "31094811", "0712345602", "Mason", d_masonry1.id, s1.id, 1500.0),
        ("Kevin Otieno", "33920184", "0712345603", "Casual Helper", d_masonry1.id, s1.id, 900.0),
        ("Samuel Kiprop", "28471920", "0712345604", "Site Electrician", d_elec1.id, s1.id, 2000.0),
        ("Mercy Njeri", "34819201", "0712345605", "Assistant Electrician", d_elec1.id, s1.id, 1300.0),
        ("Brian Mutua", "30192837", "0712345606", "Plumber", d_plumb1.id, s1.id, 1700.0),
        ("Dennis Kiptoo", "32918273", "0712345607", "Plumbing Casual", d_plumb1.id, s1.id, 900.0),
        ("Joseph Cheruiyot", "27192834", "0712345608", "Foreman Mason", d_masonry2.id, s2.id, 1900.0),
        ("Collins Barasa", "35192831", "0712345609", "Steel Fixer", d_steel2.id, s2.id, 1650.0),
        ("Faith Chebet", "36019283", "0712345610", "Store & Casual", d_steel2.id, s2.id, 1000.0),
    ]

    employees = []
    for name, nid, phone, role, dept_id, site_id, rate in sample_staff:
        emp = Employee(
            full_name=name, national_id=nid, phone=phone, job_role=role,
            department_id=dept_id, site_id=site_id, daily_wage_rate=rate,
            date_joined=today - timedelta(days=30), status="active"
        )
        db.add(emp)
        db.flush()
        db.add(WageHistory(employee_id=emp.id, daily_wage_rate=rate, effective_from=emp.date_joined, changed_by="system"))
        employees.append(emp)

    for offset in [2, 1]:
        att_date = today - timedelta(days=offset)
        for idx, emp in enumerate(employees):
            status = "Absent" if idx == 2 and offset == 1 else ("Half-day" if idx == 4 and offset == 2 else "Present")
            ot = 2.0 if idx in (0, 3) and status == "Present" else 0.0
            db.add(Attendance(
                employee_id=emp.id, site_id=emp.site_id, department_id=emp.department_id,
                date=att_date, status=status, overtime_hours=ot,
                daily_rate_snapshot=emp.daily_wage_rate, overtime_multiplier=1.5
            ))

    m1 = Material(name="Bamburi Nguvu Cement (50kg)", unit="bags", site_id=s1.id, quantity_in_stock=42, reorder_level=50, unit_cost=820.0)
    m2 = Material(name="D12 Deformed Steel Bars", unit="pieces", site_id=s1.id, quantity_in_stock=140, reorder_level=40, unit_cost=1350.0)
    m3 = Material(name="River Sand", unit="tonnes", site_id=s2.id, quantity_in_stock=18, reorder_level=10, unit_cost=2400.0)
    db.add_all([m1, m2, m3])
    db.flush()

    db.add_all([
        MaterialTransaction(material_id=m1.id, type="received", quantity=100, balance_after=100, date=today - timedelta(days=5), recipient_or_dept="Supplier Delivery", recorded_by="admin"),
        MaterialTransaction(material_id=m1.id, type="issued", quantity=58, balance_after=42, date=today - timedelta(days=1), recipient_or_dept="Masonry", notes="2nd floor slab", recorded_by="manager_nairobi"),
        MaterialTransaction(material_id=m2.id, type="received", quantity=140, balance_after=140, date=today - timedelta(days=4), recipient_or_dept="Supplier Delivery", recorded_by="admin"),
        MaterialTransaction(material_id=m3.id, type="received", quantity=18, balance_after=18, date=today - timedelta(days=3), recipient_or_dept="Supplier Delivery", recorded_by="admin"),
    ])
    db.commit()

    admin_user = db.query(User).filter(User.username == "admin").first()
    if admin_user and admin_user.full_name != "Ian Kipchumba":
        admin_user.full_name = "Ian Kipchumba"
        db.commit()

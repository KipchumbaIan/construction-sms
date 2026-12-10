# FILE: app/routers/payroll_router.py
import io
import csv
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from fpdf import FPDF
from app.database import get_db
from app.models import Attendance, Site, Department, User
from app.config import STANDARD_HOURS_PER_DAY
from app.auth import get_current_user, get_accessible_site_ids, verify_site_access

router = APIRouter(prefix="/api/payroll", tags=["Payroll & Reports"])

def compute_record_pay(att: Attendance) -> dict:
    if att.status == "Present":
        day_factor = 1.0
    elif att.status == "Half-day":
        day_factor = 0.5
    else:
        day_factor = 0.0

    base_pay = att.daily_rate_snapshot * day_factor
    hourly_rate = att.daily_rate_snapshot / STANDARD_HOURS_PER_DAY
    ot_pay = att.overtime_hours * hourly_rate * att.overtime_multiplier if att.status != "Absent" else 0.0
    return {
        "day_factor": day_factor,
        "base_pay": round(base_pay, 2),
        "ot_pay": round(ot_pay, 2),
        "total_pay": round(base_pay + ot_pay, 2),
    }

def build_payroll_data(
    start_date: date,
    end_date: date,
    site_id: Optional[int],
    department_id: Optional[int],
    user: User,
    db: Session,
) -> dict:
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="Start date must be before or equal to end date")

    allowed_sites = get_accessible_site_ids(user, db)
    q = db.query(Attendance).filter(
        Attendance.site_id.in_(allowed_sites),
        Attendance.date >= start_date,
        Attendance.date <= end_date,
    )
    if site_id:
        verify_site_access(user, site_id, db)
        q = q.filter(Attendance.site_id == site_id)
    if department_id:
        q = q.filter(Attendance.department_id == department_id)

    records = q.all()
    sites_map = {s.id: s.name for s in db.query(Site).all()}
    depts_map = {d.id: d.name for d in db.query(Department).all()}

    emp_summary = {}
    dept_totals = {}
    site_totals = {}

    for rec in records:
        pay = compute_record_pay(rec)
        eid = rec.employee_id
        if eid not in emp_summary:
            emp = rec.employee
            emp_summary[eid] = {
                "employee_id": eid,
                "full_name": emp.full_name,
                "national_id": emp.national_id,
                "phone": emp.phone,
                "job_role": emp.job_role,
                "site_name": sites_map.get(rec.site_id, ""),
                "department_name": depts_map.get(rec.department_id, ""),
                "daily_rate": rec.daily_rate_snapshot,
                "days_present": 0,
                "half_days": 0,
                "absences": 0,
                "overtime_hours": 0.0,
                "base_pay": 0.0,
                "overtime_pay": 0.0,
                "total_pay": 0.0,
            }

        row = emp_summary[eid]
        if rec.status == "Present":
            row["days_present"] += 1
        elif rec.status == "Half-day":
            row["half_days"] += 1
        else:
            row["absences"] += 1

        row["overtime_hours"] = round(row["overtime_hours"] + rec.overtime_hours, 2)
        row["base_pay"] = round(row["base_pay"] + pay["base_pay"], 2)
        row["overtime_pay"] = round(row["overtime_pay"] + pay["ot_pay"], 2)
        row["total_pay"] = round(row["total_pay"] + pay["total_pay"], 2)

        d_key = f"{sites_map.get(rec.site_id, '')} - {depts_map.get(rec.department_id, '')}"
        dept_totals[d_key] = round(dept_totals.get(d_key, 0.0) + pay["total_pay"], 2)

        s_key = sites_map.get(rec.site_id, "")
        if s_key not in site_totals:
            site_totals[s_key] = {"total_pay": 0.0, "present_units": 0.0, "total_marked": 0}
        site_totals[s_key]["total_pay"] = round(site_totals[s_key]["total_pay"] + pay["total_pay"], 2)
        site_totals[s_key]["present_units"] += pay["day_factor"]
        site_totals[s_key]["total_marked"] += 1

    employees_list = sorted(emp_summary.values(), key=lambda x: (x["site_name"], x["full_name"]))
    for e in employees_list:
        total_days = e["days_present"] + e["half_days"] + e["absences"]
        effective_days = e["days_present"] + (0.5 * e["half_days"])
        e["attendance_rate"] = round((effective_days / total_days) * 100, 1) if total_days > 0 else 0.0

    site_summary_list = [
        {
            "site_name": k,
            "total_pay": v["total_pay"],
            "attendance_rate": round((v["present_units"] / v["total_marked"]) * 100, 1) if v["total_marked"] else 0.0,
        }
        for k, v in site_totals.items()
    ]

    grand_total = round(sum(e["total_pay"] for e in employees_list), 2)
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "employees": employees_list,
        "by_department": [{"department": k, "total_pay": v} for k, v in dept_totals.items()],
        "by_site": site_summary_list,
        "grand_total_kes": grand_total,
    }

@router.get("/report")
def get_payroll_report(
    start_date: date,
    end_date: date,
    site_id: Optional[int] = None,
    department_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_payroll_data(start_date, end_date, site_id, department_id, user, db)

@router.get("/export/csv")
def export_payroll_csv(
    start_date: date,
    end_date: date,
    site_id: Optional[int] = None,
    department_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = build_payroll_data(start_date, end_date, site_id, department_id, user, db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Employee Name", "National ID", "Site", "Department", "Role",
        "Present Days", "Half Days", "Absences", "Attendance %",
        "OT Hours", "Base Pay (KES)", "OT Pay (KES)", "Total Payable (KES)", "Cash Signature"
    ])
    for e in data["employees"]:
        writer.writerow([
            e["full_name"], e["national_id"], e["site_name"], e["department_name"], e["job_role"],
            e["days_present"], e["half_days"], e["absences"], f"{e['attendance_rate']}%",
            e["overtime_hours"], f"{e['base_pay']:.2f}", f"{e['overtime_pay']:.2f}", f"{e['total_pay']:.2f}", ""
        ])
    writer.writerow(["", "", "", "", "", "", "", "", "", "", "", "GRAND TOTAL (KES)", f"{data['grand_total_kes']:.2f}", ""])

    output.seek(0)
    filename = f"payroll_{start_date}_{end_date}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

@router.get("/export/pdf")
def export_payroll_pdf(
    start_date: date,
    end_date: date,
    site_id: Optional[int] = None,
    department_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = build_payroll_data(start_date, end_date, site_id, department_id, user, db)
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, f"Construction Site Cash Pay Sheet ({start_date} to {end_date})", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Grand Total Payable: KES {data['grand_total_kes']:,.2f}", ln=True)
    pdf.ln(3)

    headers = ["Name", "ID No.", "Site / Dept", "Pres", "Half", "Abs", "OT(h)", "Total (KES)", "Recipient Signature"]
    widths = [48, 24, 52, 14, 14, 14, 16, 36, 55]

    pdf.set_font("Helvetica", "B", 9)
    for h, w in zip(headers, widths):
        pdf.cell(w, 8, h, border=1)
    pdf.ln()

    pdf.set_font("Helvetica", "", 9)
    for e in data["employees"]:
        row_vals = [
            e["full_name"][:24],
            e["national_id"],
            f"{e['site_name'][:12]}/{e['department_name'][:10]}",
            str(e["days_present"]),
            str(e["half_days"]),
            str(e["absences"]),
            str(e["overtime_hours"]),
            f"{e['total_pay']:,.2f}",
            "",
        ]
        for val, w in zip(row_vals, widths):
            pdf.cell(w, 9, val, border=1)
        pdf.ln()

    pdf_bytes = bytes(pdf.output())
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=paysheet_{start_date}_{end_date}.pdf"},
    )

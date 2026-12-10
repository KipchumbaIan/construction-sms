# FILE: app/routers/inventory_router.py
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Material, MaterialTransaction, User
from app.schemas import MaterialCreate, MaterialTxCreate
from app.auth import get_current_user, get_accessible_site_ids, verify_site_access
from app.audit import log_audit

router = APIRouter(prefix="/api/inventory", tags=["Materials Inventory"])

@router.get("")
def list_materials(
    site_id: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_sites = get_accessible_site_ids(user, db)
    q = db.query(Material).filter(Material.site_id.in_(allowed_sites))
    if site_id:
        verify_site_access(user, site_id, db)
        q = q.filter(Material.site_id == site_id)

    materials = q.order_by(Material.site_id, Material.name).all()
    return [
        {
            "id": m.id,
            "name": m.name,
            "unit": m.unit,
            "site_id": m.site_id,
            "site_name": m.site.name if m.site else "",
            "quantity_in_stock": m.quantity_in_stock,
            "reorder_level": m.reorder_level,
            "unit_cost": m.unit_cost,
            "is_low_stock": m.quantity_in_stock <= m.reorder_level,
        }
        for m in materials
    ]

@router.post("")
def register_material(payload: MaterialCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    verify_site_access(user, payload.site_id, db)
    if db.query(Material).filter(Material.site_id == payload.site_id, Material.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Material already registered on this site")

    mat = Material(**payload.model_dump())
    db.add(mat)
    db.flush()

    if payload.quantity_in_stock > 0:
        db.add(MaterialTransaction(
            material_id=mat.id,
            type="received",
            quantity=payload.quantity_in_stock,
            balance_after=payload.quantity_in_stock,
            date=date.today(),
            recipient_or_dept="Opening Stock",
            notes="Initial inventory registration",
            recorded_by=user.username,
        ))

    log_audit(db, user.username, "MATERIAL_CREATED", "material", mat.id, f"Registered {mat.name} ({mat.quantity_in_stock} {mat.unit})")
    db.commit()
    return {"id": mat.id, "name": mat.name}

@router.post("/transactions")
def record_transaction(payload: MaterialTxCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    mat = db.query(Material).filter(Material.id == payload.material_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")
    verify_site_access(user, mat.site_id, db)

    if payload.type == "issued":
        if payload.quantity > mat.quantity_in_stock:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock. Available: {mat.quantity_in_stock} {mat.unit}",
            )
        mat.quantity_in_stock = round(mat.quantity_in_stock - payload.quantity, 3)
    else:
        mat.quantity_in_stock = round(mat.quantity_in_stock + payload.quantity, 3)

    tx = MaterialTransaction(
        material_id=mat.id,
        type=payload.type,
        quantity=payload.quantity,
        balance_after=mat.quantity_in_stock,
        date=payload.date,
        recipient_or_dept=payload.recipient_or_dept,
        notes=payload.notes,
        recorded_by=user.username,
    )
    db.add(tx)
    log_audit(
        db, user.username, f"STOCK_{payload.type.upper()}", "material", mat.id,
        f"{mat.name}: {payload.type} {payload.quantity} {mat.unit} (Bal: {mat.quantity_in_stock})"
    )
    db.commit()
    return {"new_balance": mat.quantity_in_stock, "is_low_stock": mat.quantity_in_stock <= mat.reorder_level}

@router.get("/report")
def inventory_report(
    site_id: int,
    start_date: date,
    end_date: date,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_site_access(user, site_id, db)
    materials = db.query(Material).filter(Material.site_id == site_id).all()
    report_rows = []

    for m in materials:
        prior_txs = (
            db.query(MaterialTransaction)
            .filter(MaterialTransaction.material_id == m.id, MaterialTransaction.date < start_date)
            .all()
        )
        opening = sum(
            t.quantity if t.type in ("received", "returned") else -t.quantity
            for t in prior_txs
        )

        period_txs = (
            db.query(MaterialTransaction)
            .filter(
                MaterialTransaction.material_id == m.id,
                MaterialTransaction.date >= start_date,
                MaterialTransaction.date <= end_date,
            )
            .all()
        )
        received = sum(t.quantity for t in period_txs if t.type == "received")
        returned = sum(t.quantity for t in period_txs if t.type == "returned")
        issued = sum(t.quantity for t in period_txs if t.type == "issued")
        closing = round(opening + received + returned - issued, 3)
        value_used = round(issued * m.unit_cost, 2) if m.unit_cost else None

        report_rows.append({
            "material_name": m.name,
            "unit": m.unit,
            "opening_stock": round(opening, 3),
            "received": round(received, 3),
            "returned": round(returned, 3),
            "issued": round(issued, 3),
            "closing_stock": closing,
            "reorder_level": m.reorder_level,
            "value_used_kes": value_used,
        })

    return {"site_id": site_id, "start_date": start_date.isoformat(), "end_date": end_date.isoformat(), "items": report_rows}

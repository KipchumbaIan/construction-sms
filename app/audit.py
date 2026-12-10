# FILE: app/audit.py
from sqlalchemy.orm import Session
from app.models import AuditLog

def log_audit(db: Session, actor: str, action: str, entity_type: str, entity_id: int, details: str):
    entry = AuditLog(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    )
    db.add(entry)

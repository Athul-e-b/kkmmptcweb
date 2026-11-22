"""Security events. Callers must not pass passwords, tokens, or secrets."""
from database import SessionLocal
import models


def _clip(value, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def record(event: str, actor: str, ip: str, detail: str = "") -> None:
    db = SessionLocal()
    try:
        db.add(models.SecurityAuditLog(
            event=_clip(event, 40) or "event",
            actor=_clip(actor, 120) or "unknown",
            ip=_clip(ip, 64),
            detail=_clip(detail, 300),
        ))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

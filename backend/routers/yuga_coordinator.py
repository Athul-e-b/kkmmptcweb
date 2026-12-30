"""Coordinator authentication, registration management, verification and exports."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from pydantic import BeforeValidator
from fastapi.responses import Response
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

import auth
import login_guard
import models
from database import get_db
from yuga_docs import registration_pdf, report_pdf, workbook_bytes
from yuga_register_setup import is_official_event, official_label

router = APIRouter(tags=["yuga-coordinator"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/yuga/coordinator/login", auto_error=False)
TOKEN_MINUTES = 60 * 8
REQUIRED_COORDINATOR_USERNAME = "yuga2027"
STATUSES = ("Payment Required", "Pending Verification", "Verified", "Rejected", "Free Registration")
_session_version = {"tv": 1}


class CoordinatorIdentity:
    """Authenticated coordinator from environment credentials, not a database account."""

    def __init__(self, username: str):
        self.username = username
        self.must_change_password = 0
        self.id = 0
        self.is_active = 1


def _digest(value: str) -> bytes:
    return hashlib.sha256((value or "").encode("utf-8")).digest()


def _same(left: str, right: str) -> bool:
    return hmac.compare_digest(_digest(left), _digest(right))


def _emergency_credentials():
    username = auth.normalize_username(os.environ.get("YUGA_COORDINATOR_USERNAME") or "")
    password = os.environ.get("YUGA_COORDINATOR_PASSWORD") or ""
    if username != REQUIRED_COORDINATOR_USERNAME or not password:
        return None
    return username, password


def _empty_to_none(value):
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


OptionalInt = Annotated[Optional[int], BeforeValidator(_empty_to_none)]


def _now():
    return datetime.utcnow()


def _audit(db: Session, event: str, actor: str, ip: str, detail: str = "") -> None:
    db.add(models.YugaRegAuditLog(event=event, actor=actor, ip=ip, detail=(detail or "")[:400], created_at=_now()))


def create_coord_token(token_version: int) -> str:
    if not auth.jwt_configuration_ok():
        raise HTTPException(status_code=503, detail="Coordinator login is unavailable")
    expire = datetime.utcnow() + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode(
        {"sub": "yuga_coordinator", "uid": 0, "tv": int(token_version), "exp": expire},
        auth.SECRET_KEY,
        algorithm=auth.ALGORITHM,
    )


def require_coordinator(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    if not token or not auth.jwt_configuration_ok() or not _emergency_credentials():
        raise HTTPException(status_code=401, detail="Coordinator login required")
    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    if payload.get("sub") != "yuga_coordinator":
        raise HTTPException(status_code=401, detail="Coordinator login required")
    try:
        token_version = int(payload.get("tv"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    if token_version != int(_session_version["tv"]):
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    return CoordinatorIdentity(REQUIRED_COORDINATOR_USERNAME)


def _reg_query(db: Session):
    return db.query(models.YugaRegistration).options(
        joinedload(models.YugaRegistration.events),
        joinedload(models.YugaRegistration.payment),
    )


def _is_test(row: models.YugaRegistration) -> bool:
    return int(getattr(row, "is_test", 0) or 0) == 1


def _type_label(row: models.YugaRegistration) -> str:
    return "Test Registration" if _is_test(row) else "Genuine Registration"


def _is_verified_paid(row: models.YugaRegistration) -> bool:
    fee = int(row.total_fee or 0)
    verified = row.payment_status == "Verified" or (row.payment is not None and row.payment.status == "Verified")
    return bool(verified and fee > 0)


def _apply_filters(query, q, event_id, education, payment_status, date_from, date_to, registration_type=None):
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(
            models.YugaRegistration.student_name.ilike(like),
            models.YugaRegistration.public_id.ilike(like),
        ))
    if education in ("School", "College"):
        query = query.filter(models.YugaRegistration.education == education)
    if payment_status in STATUSES:
        query = query.filter(models.YugaRegistration.payment_status == payment_status)
    if registration_type == "test":
        query = query.filter(models.YugaRegistration.is_test == 1)
    elif registration_type == "genuine":
        query = query.filter(or_(models.YugaRegistration.is_test == 0, models.YugaRegistration.is_test.is_(None)))
    if date_from:
        try:
            start = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(models.YugaRegistration.created_at >= start)
        except ValueError:
            raise HTTPException(status_code=400, detail="Start date must be YYYY-MM-DD")
    if date_to:
        try:
            end = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            query = query.filter(models.YugaRegistration.created_at < end)
        except ValueError:
            raise HTTPException(status_code=400, detail="End date must be YYYY-MM-DD")
    if event_id:
        query = query.filter(models.YugaRegistration.events.any(models.YugaRegistrationEvent.event_id == int(event_id)))
    return query


def _list_item(row: models.YugaRegistration) -> dict:
    return {
        "id": row.id,
        "public_id": row.public_id,
        "student_name": row.student_name,
        "education": row.education,
        "institution_name": row.institution_name,
        "events": [item.event_title for item in (row.events or [])],
        "total_fee": row.total_fee,
        "payment_status": row.payment_status,
        "is_test": 1 if _is_test(row) else 0,
        "registration_type": _type_label(row),
        "can_delete": not _is_verified_paid(row),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _detail(row: models.YugaRegistration) -> dict:
    payment = row.payment
    return {
        **_list_item(row),
        "standard_or_branch": row.standard_or_branch,
        "email": row.email,
        "phone": row.phone,
        "registration_status": row.registration_status,
        "event_rows": [
            {"event_title": item.event_title, "fee_amount": item.fee_amount, "fee_category": item.fee_category}
            for item in (row.events or [])
        ],
        "utr": payment.utr if payment else None,
        "screenshot_available": bool(payment and (payment.screenshot_data or payment.screenshot_path)),
        "submitted_at": payment.submitted_at.isoformat() if payment and payment.submitted_at else None,
        "verified_by": payment.verified_by if payment else None,
        "verified_at": payment.verified_at.isoformat() if payment and payment.verified_at else None,
        "verification_notes": payment.verification_notes if payment else None,
        "rejection_reason": payment.rejection_reason if payment else None,
    }


def _filtered_rows(db, q, event_id, education, payment_status, date_from, date_to, registration_type=None):
    query = _apply_filters(_reg_query(db), q, event_id, education, payment_status, date_from, date_to, registration_type)
    return query.order_by(models.YugaRegistration.created_at.desc(), models.YugaRegistration.id.desc()).all()


def _clean_reason(reason: Optional[str]) -> str:
    text = (reason or "").strip()
    if len(text) < 4:
        raise HTTPException(status_code=400, detail="Enter a deletion reason")
    return text[:240]


def _confirm_identity(row: models.YugaRegistration, confirm_public_id: Optional[str], confirm_name: Optional[str]) -> None:
    if (confirm_public_id or "").strip() != row.public_id:
        raise HTTPException(status_code=400, detail="Type the registration ID to confirm deletion")
    if (confirm_name or "").strip() != row.student_name:
        raise HTTPException(status_code=400, detail="Type the student name to confirm deletion")


def delete_registration_record(db: Session, row: models.YugaRegistration, actor: str, ip: str, reason: str, allow_verified_paid: bool = False) -> str:
    if _is_verified_paid(row) and not allow_verified_paid:
        raise HTTPException(
            status_code=403,
            detail="Verified paid registrations can only be deleted with administrator authorization",
        )
    public_id = row.public_id
    student_name = row.student_name
    payment = row.payment
    if payment:
        db.delete(payment)
    for item in list(row.events or []):
        db.delete(item)
    db.delete(row)
    _audit(
        db,
        "registration_deleted",
        actor,
        ip,
        f"{public_id} | {student_name} | {reason}",
    )
    db.commit()
    return public_id


def _export_rows(rows):
    data = []
    for row in rows:
        payment = row.payment
        data.append([
            row.public_id,
            row.student_name,
            row.education,
            row.institution_name,
            row.standard_or_branch,
            row.email,
            row.phone,
            ", ".join(item.event_title for item in (row.events or [])),
            ", ".join(f"{item.event_title}: {item.fee_amount}" for item in (row.events or [])),
            row.total_fee,
            payment.utr if payment and payment.utr else "",
            row.payment_status,
            _type_label(row),
            row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "",
        ])
    return data


EXPORT_HEADERS = [
    "Registration ID", "Student name", "Education", "Institution", "Standard/Branch",
    "Email", "Phone", "Selected events", "Individual event fees", "Total fee",
    "Payment reference", "Payment status", "Registration type", "Registration date",
]


@router.post("/api/yuga/coordinator/login")
def coordinator_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    ip = login_guard.client_ip(request)
    login_guard.reject_if_ip_blocked(ip)
    name = auth.normalize_username(username)
    configured = _emergency_credentials()
    expected_name = configured[0] if configured else REQUIRED_COORDINATOR_USERNAME
    expected_password = configured[1] if configured else ""
    name_ok = _same(name, expected_name)
    password_ok = _same(password, expected_password) if configured else False
    if not auth.jwt_configuration_ok() or not configured or not name_ok or not password_ok:
        login_guard.note_failure(db, None, ip)
        _audit(db, "login_failed", (name or "unknown")[:120], ip, "Invalid coordinator login")
        db.commit()
        login_guard.burn_time()
        raise HTTPException(status_code=401, detail="Invalid username or password")
    login_guard.note_success(db, None, ip)
    _audit(db, "login", expected_name, ip, "Coordinator signed in")
    db.commit()
    return {
        "access_token": create_coord_token(_session_version["tv"]),
        "token_type": "bearer",
        "username": expected_name,
        "must_change_password": False,
    }


@router.post("/api/yuga/coordinator/logout")
def coordinator_logout(request: Request, user=Depends(require_coordinator), db: Session = Depends(get_db)):
    _session_version["tv"] = int(_session_version["tv"]) + 1
    _audit(db, "logout", user.username, login_guard.client_ip(request), "Coordinator signed out")
    db.commit()
    return {"ok": True}


@router.post("/api/yuga/coordinator/password")
def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    raise HTTPException(
        status_code=400,
        detail="The coordinator password is managed by the server configuration and cannot be changed here",
    )


@router.get("/api/yuga/coordinator/me")
def coordinator_me(user=Depends(require_coordinator)):
    return {"username": user.username, "must_change_password": int(user.must_change_password or 0) == 1}


@router.get("/api/yuga/coordinator/stats")
def coordinator_stats(user=Depends(require_coordinator), db: Session = Depends(get_db)):
    rows = _reg_query(db).all()
    verified_amount = sum(int(row.total_fee or 0) for row in rows if row.payment_status == "Verified")
    return {
        "total": len(rows),
        "genuine": sum(1 for row in rows if not _is_test(row)),
        "test": sum(1 for row in rows if _is_test(row)),
        "school": sum(1 for row in rows if row.education == "School"),
        "college": sum(1 for row in rows if row.education == "College"),
        "verified": sum(1 for row in rows if row.payment_status == "Verified"),
        "pending": sum(1 for row in rows if row.payment_status == "Pending Verification"),
        "rejected": sum(1 for row in rows if row.payment_status == "Rejected"),
        "free": sum(1 for row in rows if row.payment_status == "Free Registration"),
        "payment_required": sum(1 for row in rows if row.payment_status == "Payment Required"),
        "verified_amount": verified_amount,
        "event_counts": _event_counts(db, rows),
    }


def _event_counts(db: Session, rows):
    events = [
        row for row in db.query(models.YugaEvent).order_by(models.YugaEvent.display_order, models.YugaEvent.id).all()
        if is_official_event(row.title)
    ]
    counts = []
    for event in events:
        counts.append({
            "id": event.id,
            "title": official_label(event.title),
            "count": sum(1 for row in rows if any(item.event_id == event.id for item in row.events)),
        })
    return counts


@router.get("/api/yuga/coordinator/events")
def coordinator_events(user=Depends(require_coordinator), db: Session = Depends(get_db)):
    rows = db.query(models.YugaEvent).order_by(models.YugaEvent.display_order, models.YugaEvent.id).all()
    return [{"id": row.id, "title": official_label(row.title)} for row in rows if is_official_event(row.title)]


@router.get("/api/yuga/coordinator/registrations")
def list_registrations(
    q: Optional[str] = None,
    event_id: OptionalInt = None,
    education: Optional[str] = None,
    payment_status: Optional[str] = None,
    registration_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    query = _apply_filters(db.query(models.YugaRegistration), q, event_id, education, payment_status, date_from, date_to, registration_type)
    total = query.count()
    rows = (
        _apply_filters(_reg_query(db), q, event_id, education, payment_status, date_from, date_to, registration_type)
        .order_by(models.YugaRegistration.created_at.desc(), models.YugaRegistration.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {"total": total, "page": page, "page_size": page_size, "items": [_list_item(row) for row in rows]}


@router.get("/api/yuga/coordinator/registrations/{reg_id}")
def registration_detail(reg_id: int, user=Depends(require_coordinator), db: Session = Depends(get_db)):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    return _detail(row)


@router.post("/api/yuga/coordinator/registrations/{reg_id}/type")
def set_registration_type(
    reg_id: int,
    request: Request,
    registration_type: str = Form(...),
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    kind = (registration_type or "").strip().lower()
    if kind not in ("genuine", "test"):
        raise HTTPException(status_code=400, detail="Choose Genuine Registration or Test Registration")
    row.is_test = 1 if kind == "test" else 0
    _audit(db, "registration_type", user.username, login_guard.client_ip(request), f"{row.public_id} | {_type_label(row)}")
    db.commit()
    db.refresh(row)
    return _detail(row)


@router.post("/api/yuga/coordinator/registrations/{reg_id}/delete")
@router.delete("/api/yuga/coordinator/registrations/{reg_id}")
def delete_registration(
    reg_id: int,
    request: Request,
    reason: str = Form(...),
    confirm_public_id: str = Form(...),
    confirm_name: str = Form(...),
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    _confirm_identity(row, confirm_public_id, confirm_name)
    public_id = delete_registration_record(
        db, row, user.username, login_guard.client_ip(request), _clean_reason(reason), allow_verified_paid=False
    )
    return {"ok": True, "public_id": public_id}


@router.get("/api/yuga/coordinator/registrations/{reg_id}/pdf")
def coordinator_pdf(reg_id: int, request: Request, user=Depends(require_coordinator), db: Session = Depends(get_db)):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    payload = {
        "public_id": row.public_id,
        "student_name": row.student_name,
        "education": row.education,
        "institution_name": row.institution_name,
        "standard_or_branch": row.standard_or_branch,
        "email": row.email,
        "phone": row.phone,
        "created_at": row.created_at.strftime("%d %B %Y, %I:%M %p") if row.created_at else "",
        "events": [{"event_title": item.event_title, "fee_amount": item.fee_amount, "fee_category": item.fee_category} for item in row.events],
        "total_fee": row.total_fee,
        "utr": row.payment.utr if row.payment else None,
        "payment_status": row.payment_status,
        "registration_status": row.registration_status,
        "rejection_reason": row.payment.rejection_reason if row.payment else None,
    }
    _audit(db, "pdf_download", user.username, login_guard.client_ip(request), row.public_id)
    db.commit()
    pdf = registration_pdf(payload)
    return Response(content=pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{row.public_id}.pdf"',
    })


@router.get("/api/yuga/coordinator/registrations/{reg_id}/screenshot")
def coordinator_screenshot(reg_id: int, user=Depends(require_coordinator), db: Session = Depends(get_db)):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row or not row.payment or not row.payment.screenshot_data:
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return Response(content=row.payment.screenshot_data, media_type=row.payment.screenshot_mime or "image/jpeg", headers={
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/yuga/coordinator/payments/pending")
def pending_payments(user=Depends(require_coordinator), db: Session = Depends(get_db)):
    rows = (
        _reg_query(db)
        .filter(models.YugaRegistration.payment_status == "Pending Verification")
        .order_by(models.YugaRegistration.created_at.asc())
        .all()
    )
    return [_detail(row) for row in rows]


@router.post("/api/yuga/coordinator/registrations/{reg_id}/verify")
def verify_payment(
    reg_id: int,
    request: Request,
    notes: Optional[str] = Form(None),
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row or not row.payment:
        raise HTTPException(status_code=404, detail="Registration not found")
    if row.payment_status != "Pending Verification":
        raise HTTPException(status_code=400, detail="Only pending payments can be verified")
    row.payment.status = "Verified"
    row.payment.verified_by = user.username
    row.payment.verified_at = _now()
    row.payment.verification_notes = (notes or "").strip()[:1000] or None
    row.payment.rejection_reason = None
    row.payment_status = "Verified"
    row.registration_status = "Confirmed"
    _audit(db, "payment_verified", user.username, login_guard.client_ip(request), row.public_id)
    db.commit()
    return _detail(row)


@router.post("/api/yuga/coordinator/registrations/{reg_id}/reject")
def reject_payment(
    reg_id: int,
    request: Request,
    reason: str = Form(...),
    notes: Optional[str] = Form(None),
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row or not row.payment:
        raise HTTPException(status_code=404, detail="Registration not found")
    if row.payment_status != "Pending Verification":
        raise HTTPException(status_code=400, detail="Only pending payments can be rejected")
    text = (reason or "").strip()
    if len(text) < 4:
        raise HTTPException(status_code=400, detail="Enter a rejection reason")
    row.payment.status = "Rejected"
    row.payment.verified_by = user.username
    row.payment.verified_at = _now()
    row.payment.verification_notes = (notes or "").strip()[:1000] or None
    row.payment.rejection_reason = text[:1000]
    row.payment_status = "Rejected"
    row.registration_status = "Payment Rejected"
    _audit(db, "payment_rejected", user.username, login_guard.client_ip(request), f"{row.public_id}: {text[:120]}")
    db.commit()
    return _detail(row)


@router.get("/api/yuga/coordinator/export.xlsx")
def export_excel(
    request: Request,
    report: str = "all",
    event_id: OptionalInt = None,
    education: Optional[str] = None,
    payment_status: Optional[str] = None,
    registration_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    preset = {
        "school": {"education": "School"},
        "college": {"education": "College"},
        "verified": {"payment_status": "Verified"},
        "pending": {"payment_status": "Pending Verification"},
        "rejected": {"payment_status": "Rejected"},
        "free": {"payment_status": "Free Registration"},
    }.get(report, {})
    rows = _filtered_rows(
        db, None, event_id,
        preset.get("education", education),
        preset.get("payment_status", payment_status),
        date_from, date_to, registration_type,
    )
    sheets = [{"title": "Registrations", "headers": EXPORT_HEADERS, "rows": _export_rows(rows)}]
    if report in ("all", "event", "summary"):
        events = [
            event for event in db.query(models.YugaEvent).order_by(models.YugaEvent.display_order, models.YugaEvent.id).all()
            if is_official_event(event.title)
        ]
        summary = []
        for event in events:
            count = sum(1 for row in rows if any(item.event_id == event.id for item in row.events))
            summary.append([official_label(event.title), count])
        sheets.append({"title": "Event summary", "headers": ["Event", "Registrations"], "rows": summary})
        pay = {}
        verified_amount = 0
        for row in rows:
            if row.payment_status == "Free Registration":
                continue
            pay[row.payment_status] = pay.get(row.payment_status, 0) + 1
            if row.payment_status == "Verified":
                verified_amount += int(row.total_fee or 0)
        sheets.append({"title": "Payment summary", "headers": ["Payment status", "Count"], "rows": [[k, v] for k, v in pay.items()] + [["Verified amount", verified_amount]]})
    _audit(db, "export_excel", user.username, login_guard.client_ip(request), report)
    db.commit()
    data = workbook_bytes(sheets)
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={
        "Content-Disposition": 'attachment; filename="yuga-registrations.xlsx"',
    })


@router.get("/api/yuga/coordinator/export.pdf")
def export_pdf(
    request: Request,
    report: str = "all",
    event_id: OptionalInt = None,
    education: Optional[str] = None,
    payment_status: Optional[str] = None,
    registration_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user=Depends(require_coordinator),
    db: Session = Depends(get_db),
):
    titles = {
        "all": "YUGA'27 Complete Registration List",
        "event": "YUGA'27 Event-wise Participant List",
        "payments": "YUGA'27 Payment Verification Report",
        "education": "YUGA'27 School / College Registration Summary",
        "stats": "YUGA'27 Registration Statistics",
    }
    rows = _filtered_rows(db, None, event_id, education, payment_status, date_from, date_to, registration_type)
    if report == "stats":
        headers = ["Metric", "Value"]
        body = [
            ["Total registrations", len(rows)],
            ["Genuine registrations", sum(1 for row in rows if not _is_test(row))],
            ["Test registrations", sum(1 for row in rows if _is_test(row))],
            ["School", sum(1 for row in rows if row.education == "School")],
            ["College", sum(1 for row in rows if row.education == "College")],
            ["Verified", sum(1 for row in rows if row.payment_status == "Verified")],
            ["Pending", sum(1 for row in rows if row.payment_status == "Pending Verification")],
            ["Rejected", sum(1 for row in rows if row.payment_status == "Rejected")],
            ["Free", sum(1 for row in rows if row.payment_status == "Free Registration")],
            ["Verified amount", sum(int(row.total_fee or 0) for row in rows if row.payment_status == "Verified")],
        ]
    elif report == "education":
        headers = ["Education", "Registrations", "Verified amount"]
        body = []
        for label in ("School", "College"):
            group = [row for row in rows if row.education == label]
            body.append([label, len(group), sum(int(row.total_fee or 0) for row in group if row.payment_status == "Verified")])
    elif report == "payments":
        headers = ["Registration ID", "Student", "Amount", "UTR", "Status"]
        paid_rows = [row for row in rows if row.payment_status != "Free Registration" and int(row.total_fee or 0) > 0]
        body = [[row.public_id, row.student_name, row.total_fee, row.payment.utr if row.payment else "", row.payment_status] for row in paid_rows]
    elif report == "event":
        headers = ["Event", "Registration ID", "Student", "Education", "Institution"]
        body = []
        for row in rows:
            for item in row.events:
                if event_id and item.event_id != int(event_id):
                    continue
                body.append([item.event_title, row.public_id, row.student_name, row.education, row.institution_name])
    else:
        headers = ["Registration ID", "Student", "Education", "Events", "Fee", "Payment", "Type"]
        body = [[row.public_id, row.student_name, row.education, ", ".join(i.event_title for i in row.events), row.total_fee, row.payment_status, _type_label(row)] for row in rows]
    _audit(db, "export_pdf", user.username, login_guard.client_ip(request), report)
    db.commit()
    note_count = len(paid_rows) if report == "payments" else len(rows)
    pdf = report_pdf(titles.get(report, titles["all"]), headers, body, [f"{note_count} registration records in this report."])
    return Response(content=pdf, media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="yuga-report.pdf"',
    })

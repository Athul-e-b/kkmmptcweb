"""Public YUGA'27 registration, payment submission, status and PDF download."""
import hashlib
import re
import secrets
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
import os
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

import models
from database import get_db
from file_storage import IMAGE_EXT, save_upload
from yuga_docs import registration_pdf
from yuga_register_setup import is_official_event, official_label

router = APIRouter(tags=["yuga-register"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")
UTR_RE = re.compile(r"^[A-Za-z0-9]{8,32}$")
SCREENSHOT_LIMIT = 4 * 1024 * 1024
PAYMENT_REQUIRED = "Payment Required"
PENDING = "Pending Verification"
VERIFIED = "Verified"
REJECTED = "Rejected"
FREE = "Free Registration"


def _now():
    return datetime.utcnow()


def _clean(value: Optional[str], limit: int) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())[:limit]


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _settings(db: Session) -> models.YugaSettings:
    row = db.query(models.YugaSettings).order_by(models.YugaSettings.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="YUGA page has not been set up")
    return row


def _fee_for(event: models.YugaEvent, education: str):
    return event.school_fee if education == "School" else event.college_fee


def _event_public(event: models.YugaEvent) -> dict:
    school = event.school_fee
    college = event.college_fee
    configured = school is not None and college is not None
    free = configured and int(school) == 0 and int(college) == 0
    return {
        "id": event.id,
        "title": official_label(event.title),
        "source_title": event.title,
        "description": event.short_description or event.details or "",
        "image_url": event.image_url,
        "school_fee": school,
        "college_fee": college,
        "fees_configured": configured,
        "free_school": configured and int(school) == 0,
        "free_college": configured and int(college) == 0,
        "free_event": free,
        "registration_open": int(event.registration_open or 0) == 1,
        "display_order": event.display_order or 0,
    }


def _registration_events(db: Session):
    rows = (
        db.query(models.YugaEvent)
        .filter(models.YugaEvent.is_published == 1, models.YugaEvent.is_active == 1)
        .order_by(models.YugaEvent.display_order, models.YugaEvent.id)
        .all()
    )
    return [row for row in rows if is_official_event(row.title)]


def _next_public_id(db: Session) -> str:
    year = 2027
    counter = db.query(models.YugaRegCounter).filter(models.YugaRegCounter.year == year).first()
    if not counter:
        counter = models.YugaRegCounter(year=year, last_number=0)
        db.add(counter)
        db.flush()
    counter.last_number = int(counter.last_number or 0) + 1
    db.flush()
    return f"YUGA-{year}-{counter.last_number:05d}"


def _payload(row: models.YugaRegistration, include_private: bool = True) -> dict:
    payment = row.payment
    data = {
        "public_id": row.public_id,
        "student_name": row.student_name,
        "education": row.education,
        "institution_name": row.institution_name,
        "standard_or_branch": row.standard_or_branch,
        "total_fee": row.total_fee,
        "payment_status": row.payment_status,
        "registration_status": row.registration_status,
        "created_at": row.created_at.strftime("%d %B %Y, %I:%M %p") if row.created_at else "",
        "events": [
            {
                "event_id": item.event_id,
                "event_title": item.event_title,
                "fee_amount": item.fee_amount,
                "fee_category": item.fee_category,
            }
            for item in (row.events or [])
        ],
        "utr": payment.utr if payment else None,
        "rejection_reason": payment.rejection_reason if payment else None,
        "needs_payment": row.payment_status in (PAYMENT_REQUIRED, REJECTED) and int(row.total_fee or 0) > 0,
        "payment_submitted": bool(payment and payment.submitted_at),
    }
    if include_private:
        data["email"] = row.email
        data["phone"] = row.phone
    return data


def _load_by_token(db: Session, token: str) -> models.YugaRegistration:
    if not token or len(token) < 20:
        raise HTTPException(status_code=401, detail="Registration access is required")
    row = (
        db.query(models.YugaRegistration)
        .options(joinedload(models.YugaRegistration.events), joinedload(models.YugaRegistration.payment))
        .filter(models.YugaRegistration.access_token_hash == _hash_token(token))
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    return row


def _token_from_request(authorization: Optional[str], x_token: Optional[str]) -> str:
    if x_token:
        return x_token.strip()
    header = authorization or ""
    if header.lower().startswith("bearer "):
        return header.split(" ", 1)[1].strip()
    return ""


@router.get("/api/yuga/register/config")
def register_config(db: Session = Depends(get_db)):
    settings = _settings(db)
    events = [_event_public(row) for row in _registration_events(db)]
    return {
        "registration_open": int(settings.registration_open or 0) == 1 and bool(settings.is_published),
        "allow_multi_event": int(settings.allow_multi_event or 0) == 1,
        "screenshot_required": int(settings.screenshot_required or 0) == 1,
        "payment_qr_available": bool(settings.payment_qr_url),
        "payment_account_info": settings.payment_account_info or "",
        "events": events,
    }


def _qr_file(settings: models.YugaSettings) -> str:
    url = (settings.payment_qr_url or "").strip()
    if not url.startswith("/uploads/") and not url.startswith("/images/"):
        raise HTTPException(status_code=404, detail="The official payment QR code has not been uploaded yet")
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if url.startswith("/uploads/"):
        path = os.path.join(base, url.lstrip("/"))
        root = os.path.realpath(os.path.join(base, "uploads"))
    else:
        path = os.path.join(os.path.dirname(base), "frontend", url.lstrip("/"))
        root = os.path.realpath(os.path.join(os.path.dirname(base), "frontend", "images"))
    real = os.path.realpath(path)
    if not real.startswith(root + os.sep) or not os.path.isfile(real):
        raise HTTPException(status_code=404, detail="The official payment QR code has not been uploaded yet")
    return real


@router.get("/api/yuga/register/qr")
def register_qr(db: Session = Depends(get_db)):
    settings = _settings(db)
    if not settings.payment_qr_url:
        raise HTTPException(status_code=404, detail="The official payment QR code has not been uploaded yet")
    return {"available": True}


@router.get("/api/yuga/register/qr-image")
def register_qr_image(db: Session = Depends(get_db)):
    path = _qr_file(_settings(db))
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@router.post("/api/yuga/register")
def create_registration(
    student_name: str = Form(...),
    education: str = Form(...),
    institution_name: str = Form(...),
    standard_or_branch: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    event_ids: str = Form(...),
    idempotency_key: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    settings = _settings(db)
    if not settings.is_published or int(settings.registration_open or 0) != 1:
        raise HTTPException(status_code=403, detail="YUGA'27 registration is currently closed")

    name = _clean(student_name, 120)
    edu = _clean(education, 20).title()
    institution = _clean(institution_name, 200)
    standard = _clean(standard_or_branch, 120)
    mail = _clean(email, 160).lower()
    mobile = re.sub(r"\D", "", phone or "")
    if mobile.startswith("91") and len(mobile) == 12:
        mobile = mobile[2:]
    if not name:
        raise HTTPException(status_code=400, detail="Student name is required")
    if edu not in ("School", "College"):
        raise HTTPException(status_code=400, detail="Select School or College")
    if not institution:
        raise HTTPException(status_code=400, detail="School or college name is required")
    if not standard:
        raise HTTPException(status_code=400, detail="Standard or branch is required")
    if not EMAIL_RE.match(mail):
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    if not PHONE_RE.match(mobile):
        raise HTTPException(status_code=400, detail="Enter a valid 10-digit mobile number")

    try:
        ids = [int(part) for part in (event_ids or "").split(",") if part.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Select valid events")
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise HTTPException(status_code=400, detail="Select at least one event")
    if len(ids) > 1 and int(settings.allow_multi_event or 0) != 1:
        raise HTTPException(status_code=400, detail="Only one event can be selected")

    key = _clean(idempotency_key, 80) or None
    if key:
        existing = (
            db.query(models.YugaRegistration)
            .options(joinedload(models.YugaRegistration.events), joinedload(models.YugaRegistration.payment))
            .filter(models.YugaRegistration.idempotency_key == key)
            .first()
        )
        if existing:
            raise HTTPException(status_code=409, detail="This registration was already submitted")

    events = db.query(models.YugaEvent).filter(models.YugaEvent.id.in_(ids)).all()
    by_id = {row.id: row for row in events}
    selected = []
    total = 0
    for event_id in ids:
        event = by_id.get(event_id)
        if (
            not event
            or not is_official_event(event.title)
            or not event.is_published
            or not event.is_active
            or int(event.registration_open or 0) != 1
        ):
            raise HTTPException(status_code=400, detail="One or more selected events are not open for registration")
        fee = _fee_for(event, edu)
        if fee is None:
            raise HTTPException(status_code=400, detail=f"Fees for {official_label(event.title)} have not been configured yet")
        fee = int(fee)
        if fee < 0:
            raise HTTPException(status_code=400, detail="Event fee is invalid")
        selected.append((event, fee))
        total += fee

    token = secrets.token_urlsafe(32)
    public_id = _next_public_id(db)
    status = FREE if total == 0 else PAYMENT_REQUIRED
    row = models.YugaRegistration(
        public_id=public_id,
        access_token_hash=_hash_token(token),
        idempotency_key=key,
        student_name=name,
        education=edu,
        institution_name=institution,
        standard_or_branch=standard,
        email=mail,
        phone=mobile,
        total_fee=total,
        payment_status=status,
        registration_status="Confirmed" if total == 0 else "Awaiting Payment",
        created_at=_now(),
    )
    db.add(row)
    db.flush()
    for event, fee in selected:
        db.add(models.YugaRegistrationEvent(
            registration_id=row.id,
            event_id=event.id,
            event_title=official_label(event.title),
            fee_amount=fee,
            fee_category=edu,
        ))
    db.add(models.YugaPayment(
        registration_id=row.id,
        amount=total,
        status=status,
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Could not create a unique registration. Please try again.")
    db.refresh(row)
    row = (
        db.query(models.YugaRegistration)
        .options(joinedload(models.YugaRegistration.events), joinedload(models.YugaRegistration.payment))
        .filter(models.YugaRegistration.id == row.id)
        .first()
    )
    data = _payload(row)
    data["access_token"] = token
    data["payment_qr_available"] = bool(settings.payment_qr_url)
    data["payment_account_info"] = settings.payment_account_info or ""
    data["screenshot_required"] = int(settings.screenshot_required or 0) == 1
    return data


@router.post("/api/yuga/register/payment")
async def submit_payment(
    utr: str = Form(...),
    amount: Optional[str] = Form(None),
    screenshot: Optional[UploadFile] = File(None),
    authorization: Optional[str] = Header(None),
    x_yuga_access_token: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    settings = _settings(db)
    row = _load_by_token(db, _token_from_request(authorization, x_yuga_access_token))
    if int(row.total_fee or 0) <= 0 or row.payment_status == FREE:
        raise HTTPException(status_code=400, detail="This registration does not require payment")
    if row.payment_status == VERIFIED:
        raise HTTPException(status_code=400, detail="This payment has already been verified")
    if amount not in (None, ""):
        try:
            submitted = int(str(amount).strip())
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Payment amount must match the registration total")
        if submitted != int(row.total_fee or 0):
            raise HTTPException(status_code=400, detail="Payment amount must match the registration total")
    reference = _clean(utr, 64).upper()
    if not UTR_RE.match(reference):
        raise HTTPException(status_code=400, detail="Enter a valid UPI transaction reference / UTR")
    taken = db.query(models.YugaPayment).filter(models.YugaPayment.utr == reference, models.YugaPayment.registration_id != row.id).first()
    if taken:
        raise HTTPException(status_code=409, detail="This UTR has already been submitted")
    screenshot_bytes = None
    screenshot_mime = None
    screenshot_path = None
    if screenshot and (screenshot.filename or "").strip():
        screenshot_bytes = await screenshot.read()
        await screenshot.seek(0)
        if len(screenshot_bytes) > SCREENSHOT_LIMIT:
            raise HTTPException(status_code=413, detail="Payment screenshot is too large")
        screenshot_path = await save_upload(screenshot, "yuga-payments", IMAGE_EXT, SCREENSHOT_LIMIT, strict=True)
        screenshot_mime = screenshot.content_type or "image/jpeg"
    elif int(settings.screenshot_required or 0) == 1:
        raise HTTPException(status_code=400, detail="Upload the payment screenshot")
    payment = row.payment or models.YugaPayment(registration_id=row.id, amount=row.total_fee)
    if not row.payment:
        db.add(payment)
    payment.amount = row.total_fee
    payment.utr = reference
    payment.status = PENDING
    payment.submitted_at = _now()
    payment.rejection_reason = None
    if screenshot_bytes:
        payment.screenshot_data = screenshot_bytes
        payment.screenshot_mime = screenshot_mime
        payment.screenshot_path = screenshot_path
    row.payment_status = PENDING
    row.registration_status = "Payment Submitted"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This UTR has already been submitted")
    row = _load_by_token(db, _token_from_request(authorization, x_yuga_access_token))
    return _payload(row)


@router.get("/api/yuga/register/status")
def registration_status(
    authorization: Optional[str] = Header(None),
    x_yuga_access_token: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    return _payload(_load_by_token(db, _token_from_request(authorization, x_yuga_access_token)))


@router.get("/api/yuga/register/pdf")
def registration_pdf_download(
    authorization: Optional[str] = Header(None),
    x_yuga_access_token: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    row = _load_by_token(db, _token_from_request(authorization, x_yuga_access_token))
    try:
        pdf = registration_pdf(_payload(row))
    except Exception:
        raise HTTPException(status_code=500, detail="The registration PDF could not be generated")
    filename = f"{row.public_id}.pdf"
    return Response(content=pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    })

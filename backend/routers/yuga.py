"""Public and admin APIs for the YUGA'27 technical fest page."""
import json
import re
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session, joinedload

import auth
import login_guard
import models
from database import get_db
from file_storage import DOC_EXT, IMAGE_EXT, VIDEO_EXT, delete_local_file, save_upload
from .yuga_coordinator import _clean_reason, _confirm_identity, _detail, _is_verified_paid, _reg_query, delete_registration_record
from yuga_seed import DEFAULT_SECTIONS

router = APIRouter(tags=["yuga"])

IMAGE_LIMIT = 6 * 1024 * 1024
VIDEO_LIMIT = 40 * 1024 * 1024
PDF_LIMIT = 10 * 1024 * 1024
HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
PHONE_RE = re.compile(r"^[0-9+\-\s]{7,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COORD_CATEGORIES = {"staff", "student", "other"}
GALLERY_CATEGORIES = {"campus", "labs", "events", "students", "activities", "other"}

SETTINGS_TEXT = {
    "fest_title": 160, "tagline": 200, "description": 4000, "event_date": 20,
    "start_time": 20, "end_time": 20, "venue": 240, "college_name": 240,
    "contact_email": 160, "page_title": 200, "meta_description": 500,
    "canonical_url": 300, "hero_title": 160, "hero_subtitle": 200, "hero_support": 2000,
    "explore_label": 80, "explore_url": 200, "schedule_label": 80, "schedule_url": 200,
    "register_label": 80, "register_url": 400, "home_label": 80, "about_heading": 200,
    "about_text": 6000, "about_extra": 4000, "invitation_heading": 200, "invitation_text": 8000,
    "principal_name": 160, "principal_designation": 200, "address": 500, "maps_url": 400,
    "maps_embed": 500, "phone": 40, "whatsapp": 40, "website_url": 300, "youtube_url": 300,
    "facebook_url": 300, "instagram_url": 300, "footer_text": 500, "copyright_text": 240,
    "payment_account_info": 1000,
    "spot_registration_start": 20, "spot_registration_end": 20,
}
SETTINGS_FLAGS = (
    "countdown_visible", "invitation_visible", "allow_multi_event", "registration_open",
    "screenshot_required", "spot_registration_visible",
)
SETTINGS_COLORS = ("accent_purple", "accent_cyan", "bg_color")
SETTINGS_FILES = {
    "og_image": ("og_image_url", IMAGE_EXT, IMAGE_LIMIT),
    "logo": ("logo_url", IMAGE_EXT, IMAGE_LIMIT),
    "hero_bg": ("hero_bg_url", IMAGE_EXT, IMAGE_LIMIT),
    "hero_main": ("hero_main_url", IMAGE_EXT, IMAGE_LIMIT),
    "hero_video": ("hero_video_url", VIDEO_EXT, VIDEO_LIMIT),
    "about_image": ("about_image_url", IMAGE_EXT, IMAGE_LIMIT),
    "invitation_pdf": ("invitation_pdf_url", DOC_EXT, PDF_LIMIT),
    "appearance_bg": ("appearance_bg_url", IMAGE_EXT, IMAGE_LIMIT),
    "banner": ("banner_url", IMAGE_EXT, IMAGE_LIMIT),
    "payment_qr": ("payment_qr_url", IMAGE_EXT, IMAGE_LIMIT),
}


def _clean(value: Optional[str], limit: int) -> Optional[str]:
    text = (value or "").strip()
    return text[:limit] if text else None


def _flag(value, default: int = 0) -> int:
    if value is None or str(value).strip() == "":
        return default
    return 1 if str(value).strip().lower() in ("1", "true", "on", "yes") else 0


def _order(value, default: int = 0) -> int:
    if value is None or str(value).strip() == "":
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Display order must be a number")
    return max(0, min(number, 9999))


def _http_url(value: Optional[str], allow_hash: bool = False) -> Optional[str]:
    text = (value or "").strip()
    if not text:
        return None
    if allow_hash and text.startswith("#") and " " not in text and len(text) < 80:
        return text
    if text.startswith("/") and not text.startswith("//"):
        return text[:400]
    if text.startswith("http://") or text.startswith("https://") or text.startswith("mailto:") or text.startswith("tel:"):
        return text[:400]
    raise HTTPException(status_code=400, detail="Link must be a site path, hash, or http(s) URL")


def _email(value: Optional[str]) -> Optional[str]:
    text = _clean(value, 160)
    if text and not EMAIL_RE.match(text):
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    return text


def _phone(value: Optional[str]) -> Optional[str]:
    text = _clean(value, 40)
    if text and not PHONE_RE.match(text):
        raise HTTPException(status_code=400, detail="Enter a valid phone number")
    return text


def _clock(value: Optional[str]) -> Optional[str]:
    text = _clean(value, 20)
    if not text:
        return None
    match = re.match(r"^(\d{1,2}):(\d{2})(?::\d{2})?$", text)
    if not match:
        raise HTTPException(status_code=400, detail="Enter spot registration time as HH:MM")
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        raise HTTPException(status_code=400, detail="Enter a valid spot registration time")
    return f"{hour:02d}:{minute:02d}"


def _hex(value: Optional[str], fallback: str) -> str:
    text = (value or "").strip()
    if not text:
        return fallback
    if not HEX_RE.match(text):
        raise HTTPException(status_code=400, detail="Colour must be a hex value such as #6548DC")
    return text


def _now():
    return datetime.utcnow()


def _settings(db: Session) -> models.YugaSettings:
    row = db.query(models.YugaSettings).order_by(models.YugaSettings.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="YUGA page has not been set up")
    return row


def _sections(row: models.YugaSettings) -> dict:
    try:
        data = json.loads(row.section_config or "")
        if isinstance(data, dict) and data:
            merged = dict(DEFAULT_SECTIONS)
            for key, value in data.items():
                if key in merged and isinstance(value, dict):
                    merged[key] = {
                        "visible": 1 if _flag(value.get("visible"), 1) else 0,
                        "order": _order(value.get("order"), merged[key]["order"]),
                        "label": merged[key]["label"],
                    }
            return merged
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    return dict(DEFAULT_SECTIONS)


def _settings_out(row: models.YugaSettings, public: bool = False) -> dict:
    data = {column.name: getattr(row, column.name) for column in row.__table__.columns}
    data["section_config"] = _sections(row)
    data["updated_at"] = row.updated_at.isoformat() if row.updated_at else None
    if public:
        data.pop("id", None)
    return data


def _published(query, model):
    return query.filter(model.is_published == 1)


def _event_out(row: models.YugaEvent) -> dict:
    return {
        "id": row.id, "title": row.title, "short_description": row.short_description,
        "details": row.details, "category": row.category, "event_date": row.event_date,
        "start_time": row.start_time, "end_time": row.end_time, "venue": row.venue,
        "participation": row.participation, "rules": row.rules, "eligibility": row.eligibility,
        "team_size": row.team_size, "registration_url": row.registration_url,
        "contact_info": row.contact_info, "image_url": row.image_url,
        "display_order": row.display_order or 0, "is_active": row.is_active or 0,
        "is_published": row.is_published or 0,
        "school_fee": row.school_fee, "college_fee": row.college_fee,
        "registration_open": 1 if row.registration_open is None else int(row.registration_open),
    }


def _schedule_out(row: models.YugaSchedule) -> dict:
    return {
        "id": row.id, "title": row.title, "start_time": row.start_time, "end_time": row.end_time,
        "venue": row.venue, "description": row.description, "display_order": row.display_order or 0,
        "is_published": row.is_published or 0,
    }


def _programme_out(row: models.YugaProgramme) -> dict:
    return {
        "id": row.id, "title": row.title, "speaker_name": row.speaker_name,
        "designation": row.designation, "timing": row.timing, "description": row.description,
        "image_url": row.image_url, "is_felicitation": row.is_felicitation or 0,
        "display_order": row.display_order or 0, "is_published": row.is_published or 0,
    }


def _dept_out(row: models.YugaDepartment) -> dict:
    return {
        "id": row.id, "name": row.name, "short_name": row.short_name, "description": row.description,
        "image_url": row.image_url, "page_url": row.page_url, "display_order": row.display_order or 0,
        "is_published": row.is_published or 0,
    }


def _sponsor_out(row: models.YugaSponsor) -> dict:
    return {
        "id": row.id, "name": row.name, "logo_url": row.logo_url, "website_url": row.website_url,
        "display_order": row.display_order or 0, "is_published": row.is_published or 0,
    }


def _coord_out(row: models.YugaCoordinator) -> dict:
    return {
        "id": row.id, "name": row.name, "role": row.role, "category": row.category,
        "phone": row.phone, "email": row.email, "photo_url": row.photo_url,
        "display_order": row.display_order or 0, "is_published": row.is_published or 0,
    }


def _gallery_out(row: models.YugaGallery) -> dict:
    return {
        "id": row.id, "title": row.title, "description": row.description, "category": row.category,
        "image_url": row.image_url, "alt_text": row.alt_text, "display_order": row.display_order or 0,
        "is_published": row.is_published or 0,
    }


def _highlight_out(row: models.YugaHighlight) -> dict:
    return {
        "id": row.id, "title": row.title, "description": row.description, "icon": row.icon,
        "display_order": row.display_order or 0, "is_published": row.is_published or 0,
    }


def _page_payload(db: Session, public: bool) -> dict:
    settings = _settings(db)
    if public and not settings.is_published:
        return {"published": False, "settings": {"fest_title": settings.fest_title, "page_title": settings.page_title}}

    def rows(model, published_only):
        query = db.query(model)
        if published_only:
            query = query.filter(model.is_published == 1)
            if hasattr(model, "is_active"):
                query = query.filter(model.is_active == 1)
        return query.order_by(model.display_order, model.id).all()

    published_only = public
    return {
        "published": bool(settings.is_published),
        "settings": _settings_out(settings, public=public),
        "highlights": [_highlight_out(row) for row in rows(models.YugaHighlight, published_only)],
        "events": [_event_out(row) for row in rows(models.YugaEvent, published_only)],
        "schedule": [_schedule_out(row) for row in rows(models.YugaSchedule, published_only)],
        "programme": [_programme_out(row) for row in rows(models.YugaProgramme, published_only)],
        "departments": [_dept_out(row) for row in rows(models.YugaDepartment, published_only)],
        "sponsors": [_sponsor_out(row) for row in rows(models.YugaSponsor, published_only)],
        "coordinators": [_coord_out(row) for row in rows(models.YugaCoordinator, published_only)],
        "gallery": [_gallery_out(row) for row in rows(models.YugaGallery, published_only)],
    }


async def _store(file: Optional[UploadFile], allowed, limit: int) -> Optional[str]:
    return await save_upload(file, "yuga", allowed, limit, strict=True)


def _require_title(value: Optional[str], label: str = "Title") -> str:
    text = _clean(value, 200)
    if not text:
        raise HTTPException(status_code=400, detail=f"{label} is required")
    return text


def _get(db: Session, model, item_id: int):
    row = db.query(model).filter(model.id == item_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Record not found")
    return row


# ---------- Public ----------

@router.get("/api/yuga")
def public_yuga(db: Session = Depends(get_db)):
    return _page_payload(db, public=True)


@router.get("/api/yuga/events")
def public_events(db: Session = Depends(get_db)):
    settings = _settings(db)
    if not settings.is_published:
        return []
    rows = (
        db.query(models.YugaEvent)
        .filter(models.YugaEvent.is_published == 1, models.YugaEvent.is_active == 1)
        .order_by(models.YugaEvent.display_order, models.YugaEvent.id)
        .all()
    )
    return [_event_out(row) for row in rows]


@router.get("/api/yuga/events/{event_id}")
def public_event(event_id: int, db: Session = Depends(get_db)):
    settings = _settings(db)
    row = _get(db, models.YugaEvent, event_id)
    if not settings.is_published or not row.is_published or not row.is_active:
        raise HTTPException(status_code=404, detail="Event not found")
    return _event_out(row)


@router.get("/api/yuga/schedule")
def public_schedule(db: Session = Depends(get_db)):
    return public_yuga(db).get("schedule", []) if _settings(db).is_published else []


@router.get("/api/yuga/programme")
def public_programme(db: Session = Depends(get_db)):
    return public_yuga(db).get("programme", []) if _settings(db).is_published else []


@router.get("/api/yuga/departments")
def public_departments(db: Session = Depends(get_db)):
    return public_yuga(db).get("departments", []) if _settings(db).is_published else []


@router.get("/api/yuga/sponsors")
def public_sponsors(db: Session = Depends(get_db)):
    return public_yuga(db).get("sponsors", []) if _settings(db).is_published else []


@router.get("/api/yuga/coordinators")
def public_coordinators(db: Session = Depends(get_db)):
    return public_yuga(db).get("coordinators", []) if _settings(db).is_published else []


@router.get("/api/yuga/gallery")
def public_gallery(db: Session = Depends(get_db)):
    return public_yuga(db).get("gallery", []) if _settings(db).is_published else []


@router.get("/api/yuga/settings")
def public_settings(db: Session = Depends(get_db)):
    payload = public_yuga(db)
    return payload.get("settings", {})


# ---------- Admin overview ----------

@router.get("/api/admin/yuga")
def admin_yuga(db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    payload = _page_payload(db, public=False)
    payload["stats"] = {
        "events": db.query(models.YugaEvent).count(),
        "published_events": db.query(models.YugaEvent).filter(models.YugaEvent.is_published == 1).count(),
        "schedule": db.query(models.YugaSchedule).count(),
        "sponsors": db.query(models.YugaSponsor).count(),
        "coordinators": db.query(models.YugaCoordinator).count(),
        "gallery": db.query(models.YugaGallery).count(),
        "published": bool(_settings(db).is_published),
    }
    return payload


@router.post("/api/admin/yuga/publish")
def publish_page(db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _settings(db)
    row.is_published = 1
    row.updated_at = _now()
    db.commit()
    return {"ok": True, "is_published": 1}


@router.post("/api/admin/yuga/unpublish")
def unpublish_page(db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _settings(db)
    row.is_published = 0
    row.updated_at = _now()
    db.commit()
    return {"ok": True, "is_published": 0}


@router.patch("/api/admin/yuga/settings")
async def update_settings(
    fest_title: Optional[str] = Form(None),
    tagline: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    event_date: Optional[str] = Form(None),
    start_time: Optional[str] = Form(None),
    end_time: Optional[str] = Form(None),
    venue: Optional[str] = Form(None),
    college_name: Optional[str] = Form(None),
    contact_email: Optional[str] = Form(None),
    page_title: Optional[str] = Form(None),
    meta_description: Optional[str] = Form(None),
    canonical_url: Optional[str] = Form(None),
    hero_title: Optional[str] = Form(None),
    hero_subtitle: Optional[str] = Form(None),
    hero_support: Optional[str] = Form(None),
    countdown_visible: Optional[str] = Form(None),
    explore_label: Optional[str] = Form(None),
    explore_url: Optional[str] = Form(None),
    schedule_label: Optional[str] = Form(None),
    schedule_url: Optional[str] = Form(None),
    register_label: Optional[str] = Form(None),
    register_url: Optional[str] = Form(None),
    home_label: Optional[str] = Form(None),
    about_heading: Optional[str] = Form(None),
    about_text: Optional[str] = Form(None),
    about_extra: Optional[str] = Form(None),
    invitation_heading: Optional[str] = Form(None),
    invitation_text: Optional[str] = Form(None),
    invitation_visible: Optional[str] = Form(None),
    principal_name: Optional[str] = Form(None),
    principal_designation: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    maps_url: Optional[str] = Form(None),
    maps_embed: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    whatsapp: Optional[str] = Form(None),
    website_url: Optional[str] = Form(None),
    youtube_url: Optional[str] = Form(None),
    facebook_url: Optional[str] = Form(None),
    instagram_url: Optional[str] = Form(None),
    section_config: Optional[str] = Form(None),
    accent_purple: Optional[str] = Form(None),
    accent_cyan: Optional[str] = Form(None),
    bg_color: Optional[str] = Form(None),
    footer_text: Optional[str] = Form(None),
    copyright_text: Optional[str] = Form(None),
    remove_og_image: Optional[str] = Form(None),
    remove_logo: Optional[str] = Form(None),
    remove_hero_bg: Optional[str] = Form(None),
    remove_hero_main: Optional[str] = Form(None),
    remove_hero_video: Optional[str] = Form(None),
    remove_about_image: Optional[str] = Form(None),
    remove_invitation_pdf: Optional[str] = Form(None),
    remove_appearance_bg: Optional[str] = Form(None),
    remove_banner: Optional[str] = Form(None),
    remove_payment_qr: Optional[str] = Form(None),
    allow_multi_event: Optional[str] = Form(None),
    registration_open: Optional[str] = Form(None),
    screenshot_required: Optional[str] = Form(None),
    payment_account_info: Optional[str] = Form(None),
    spot_registration_visible: Optional[str] = Form(None),
    spot_registration_start: Optional[str] = Form(None),
    spot_registration_end: Optional[str] = Form(None),
    og_image: Optional[UploadFile] = File(None),
    logo: Optional[UploadFile] = File(None),
    hero_bg: Optional[UploadFile] = File(None),
    hero_main: Optional[UploadFile] = File(None),
    hero_video: Optional[UploadFile] = File(None),
    about_image: Optional[UploadFile] = File(None),
    invitation_pdf: Optional[UploadFile] = File(None),
    appearance_bg: Optional[UploadFile] = File(None),
    banner: Optional[UploadFile] = File(None),
    payment_qr: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    _=Depends(auth.require_admin),
):
    row = _settings(db)
    values = locals()
    for field, limit in SETTINGS_TEXT.items():
        if values.get(field) is None:
            continue
        if field == "contact_email":
            setattr(row, field, _email(values[field]))
        elif field in ("phone", "whatsapp"):
            setattr(row, field, _phone(values[field]))
        elif field in ("canonical_url", "register_url", "maps_url", "website_url", "youtube_url", "facebook_url", "instagram_url"):
            setattr(row, field, _http_url(values[field]))
        elif field in ("explore_url", "schedule_url"):
            setattr(row, field, _http_url(values[field], allow_hash=True))
        elif field == "maps_embed":
            embed = _clean(values[field], 500)
            if embed and not (embed.startswith("https://www.google.com/maps") or embed.startswith("https://maps.google.com")):
                raise HTTPException(status_code=400, detail="Maps embed must be a Google Maps URL")
            row.maps_embed = embed
        elif field in ("spot_registration_start", "spot_registration_end"):
            setattr(row, field, _clock(values[field]))
        else:
            setattr(row, field, _clean(values[field], limit))
    for field in SETTINGS_FLAGS:
        if values.get(field) is not None:
            setattr(row, field, _flag(values[field], getattr(row, field) or 0))
    for field, fallback in (("accent_purple", "#6548DC"), ("accent_cyan", "#00D9FF"), ("bg_color", "#080B1A")):
        if values.get(field) is not None:
            setattr(row, field, _hex(values[field], fallback))
    if section_config is not None:
        try:
            parsed = json.loads(section_config)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Section configuration must be valid JSON")
        if not isinstance(parsed, dict):
            raise HTTPException(status_code=400, detail="Section configuration must be an object")
        row.section_config = json.dumps(_sections_from_input(parsed))
    uploads = {
        "og_image": og_image, "logo": logo, "hero_bg": hero_bg, "hero_main": hero_main,
        "hero_video": hero_video, "about_image": about_image, "invitation_pdf": invitation_pdf,
        "appearance_bg": appearance_bg, "banner": banner, "payment_qr": payment_qr,
    }
    removals = {
        "og_image": remove_og_image, "logo": remove_logo, "hero_bg": remove_hero_bg,
        "hero_main": remove_hero_main, "hero_video": remove_hero_video, "about_image": remove_about_image,
        "invitation_pdf": remove_invitation_pdf, "appearance_bg": remove_appearance_bg, "banner": remove_banner,
        "payment_qr": remove_payment_qr,
    }
    for key, (column, allowed, limit) in SETTINGS_FILES.items():
        if _flag(removals[key]):
            delete_local_file(getattr(row, column))
            setattr(row, column, None)
        saved = await _store(uploads[key], allowed, limit)
        if saved:
            delete_local_file(getattr(row, column))
            setattr(row, column, saved)
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _settings_out(row)


def _sections_from_input(parsed: dict) -> dict:
    merged = dict(DEFAULT_SECTIONS)
    for key, value in parsed.items():
        if key not in merged or not isinstance(value, dict):
            continue
        merged[key] = {
            "visible": 1 if _flag(value.get("visible"), 1) else 0,
            "order": _order(value.get("order"), merged[key]["order"]),
            "label": merged[key]["label"],
        }
    return merged


# ---------- Highlights ----------

@router.post("/api/admin/yuga/highlights")
def create_highlight(
    title: str = Form(...), description: Optional[str] = Form(None), icon: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form("1"),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaHighlight(
        title=_require_title(title), description=_clean(description, 500), icon=_clean(icon, 60),
        display_order=_order(display_order), is_published=_flag(is_published, 1), created_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _highlight_out(row)


@router.patch("/api/admin/yuga/highlights/{item_id}")
def update_highlight(
    item_id: int, title: Optional[str] = Form(None), description: Optional[str] = Form(None),
    icon: Optional[str] = Form(None), display_order: Optional[str] = Form(None),
    is_published: Optional[str] = Form(None), db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaHighlight, item_id)
    if title is not None:
        row.title = _require_title(title)
    if description is not None:
        row.description = _clean(description, 500)
    if icon is not None:
        row.icon = _clean(icon, 60)
    if display_order is not None:
        row.display_order = _order(display_order)
    if is_published is not None:
        row.is_published = _flag(is_published)
    row.updated_at = _now()
    db.commit()
    return _highlight_out(row)


@router.delete("/api/admin/yuga/highlights/{item_id}")
def delete_highlight(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaHighlight, item_id)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Events ----------

async def _apply_event(row, values, image):
    mapping = {
        "title": 200, "short_description": 500, "details": 4000, "category": 80, "event_date": 40,
        "start_time": 20, "end_time": 20, "venue": 160, "participation": 500, "rules": 4000,
        "eligibility": 500, "team_size": 80, "contact_info": 240,
    }
    for field, limit in mapping.items():
        if values.get(field) is not None:
            setattr(row, field, _clean(values[field], limit) if field != "title" else _require_title(values[field]))
    if values.get("registration_url") is not None:
        row.registration_url = _http_url(values["registration_url"])
    if values.get("display_order") is not None:
        row.display_order = _order(values["display_order"])
    if values.get("is_published") is not None:
        row.is_published = _flag(values["is_published"])
    if values.get("is_active") is not None:
        row.is_active = _flag(values["is_active"], 1)
    if values.get("registration_open") is not None:
        row.registration_open = _flag(values["registration_open"], 1)
    for fee_field in ("school_fee", "college_fee"):
        if values.get(fee_field) is None:
            continue
        raw = str(values.get(fee_field)).strip()
        if raw == "":
            setattr(row, fee_field, None)
            continue
        try:
            amount = int(raw)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Event fees must be whole rupee amounts")
        if amount < 0 or amount > 100000:
            raise HTTPException(status_code=400, detail="Event fees must be between 0 and 100000")
        setattr(row, fee_field, amount)
    if _flag(values.get("remove_image")):
        delete_local_file(row.image_url)
        row.image_url = None
    saved = await _store(image, IMAGE_EXT, IMAGE_LIMIT)
    if saved:
        delete_local_file(row.image_url)
        row.image_url = saved
    row.updated_at = _now()


@router.post("/api/admin/yuga/events")
async def create_event(
    title: str = Form(...), short_description: Optional[str] = Form(None), details: Optional[str] = Form(None),
    category: Optional[str] = Form(None), event_date: Optional[str] = Form(None),
    start_time: Optional[str] = Form(None), end_time: Optional[str] = Form(None), venue: Optional[str] = Form(None),
    participation: Optional[str] = Form(None), rules: Optional[str] = Form(None),
    eligibility: Optional[str] = Form(None), team_size: Optional[str] = Form(None),
    registration_url: Optional[str] = Form(None), contact_info: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form("0"),
    is_active: Optional[str] = Form("1"), registration_open: Optional[str] = Form("1"),
    school_fee: Optional[str] = Form(None), college_fee: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaEvent(title=_require_title(title), created_at=_now(), is_active=1, is_published=0)
    await _apply_event(row, locals(), image)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _event_out(row)


@router.patch("/api/admin/yuga/events/{item_id}")
async def update_event(
    item_id: int, title: Optional[str] = Form(None), short_description: Optional[str] = Form(None),
    details: Optional[str] = Form(None), category: Optional[str] = Form(None), event_date: Optional[str] = Form(None),
    start_time: Optional[str] = Form(None), end_time: Optional[str] = Form(None), venue: Optional[str] = Form(None),
    participation: Optional[str] = Form(None), rules: Optional[str] = Form(None),
    eligibility: Optional[str] = Form(None), team_size: Optional[str] = Form(None),
    registration_url: Optional[str] = Form(None), contact_info: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form(None),
    is_active: Optional[str] = Form(None), registration_open: Optional[str] = Form(None),
    school_fee: Optional[str] = Form(None), college_fee: Optional[str] = Form(None),
    remove_image: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None), db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaEvent, item_id)
    await _apply_event(row, locals(), image)
    db.commit()
    return _event_out(row)


@router.delete("/api/admin/yuga/events/{item_id}")
def delete_event(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaEvent, item_id)
    delete_local_file(row.image_url)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Schedule ----------

@router.post("/api/admin/yuga/schedule")
def create_schedule(
    title: str = Form(...), start_time: Optional[str] = Form(None), end_time: Optional[str] = Form(None),
    venue: Optional[str] = Form(None), description: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form("0"),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaSchedule(
        title=_require_title(title, "Programme name"), start_time=_clean(start_time, 20),
        end_time=_clean(end_time, 20), venue=_clean(venue, 160), description=_clean(description, 1000),
        display_order=_order(display_order), is_published=_flag(is_published), created_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _schedule_out(row)


@router.patch("/api/admin/yuga/schedule/{item_id}")
def update_schedule(
    item_id: int, title: Optional[str] = Form(None), start_time: Optional[str] = Form(None),
    end_time: Optional[str] = Form(None), venue: Optional[str] = Form(None),
    description: Optional[str] = Form(None), display_order: Optional[str] = Form(None),
    is_published: Optional[str] = Form(None), db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaSchedule, item_id)
    if title is not None:
        row.title = _require_title(title, "Programme name")
    if start_time is not None:
        row.start_time = _clean(start_time, 20)
    if end_time is not None:
        row.end_time = _clean(end_time, 20)
    if venue is not None:
        row.venue = _clean(venue, 160)
    if description is not None:
        row.description = _clean(description, 1000)
    if display_order is not None:
        row.display_order = _order(display_order)
    if is_published is not None:
        row.is_published = _flag(is_published)
    row.updated_at = _now()
    db.commit()
    return _schedule_out(row)


@router.delete("/api/admin/yuga/schedule/{item_id}")
def delete_schedule(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    db.delete(_get(db, models.YugaSchedule, item_id))
    db.commit()
    return {"ok": True}


# ---------- Programme ----------

async def _apply_programme(row, values, image):
    if values.get("title") is not None:
        row.title = _require_title(values["title"], "Programme item")
    for field, limit in (("speaker_name", 200), ("designation", 240), ("timing", 40), ("description", 1000)):
        if values.get(field) is not None:
            setattr(row, field, _clean(values[field], limit))
    if values.get("display_order") is not None:
        row.display_order = _order(values["display_order"])
    if values.get("is_published") is not None:
        row.is_published = _flag(values["is_published"])
    if values.get("is_felicitation") is not None:
        row.is_felicitation = _flag(values["is_felicitation"])
    if _flag(values.get("remove_image")):
        delete_local_file(row.image_url)
        row.image_url = None
    saved = await _store(image, IMAGE_EXT, IMAGE_LIMIT)
    if saved:
        delete_local_file(row.image_url)
        row.image_url = saved
    row.updated_at = _now()


@router.post("/api/admin/yuga/programme")
async def create_programme(
    title: str = Form(...), speaker_name: Optional[str] = Form(None), designation: Optional[str] = Form(None),
    timing: Optional[str] = Form(None), description: Optional[str] = Form(None),
    is_felicitation: Optional[str] = Form("0"), display_order: Optional[str] = Form(None),
    is_published: Optional[str] = Form("0"), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaProgramme(title=_require_title(title, "Programme item"), created_at=_now())
    await _apply_programme(row, locals(), image)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _programme_out(row)


@router.patch("/api/admin/yuga/programme/{item_id}")
async def update_programme(
    item_id: int, title: Optional[str] = Form(None), speaker_name: Optional[str] = Form(None),
    designation: Optional[str] = Form(None), timing: Optional[str] = Form(None),
    description: Optional[str] = Form(None), is_felicitation: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form(None),
    remove_image: Optional[str] = Form(None), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaProgramme, item_id)
    await _apply_programme(row, locals(), image)
    db.commit()
    return _programme_out(row)


@router.delete("/api/admin/yuga/programme/{item_id}")
def delete_programme(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaProgramme, item_id)
    delete_local_file(row.image_url)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Departments ----------

async def _apply_department(row, values, image):
    if values.get("name") is not None:
        row.name = _require_title(values["name"], "Department name")
    if values.get("short_name") is not None:
        row.short_name = _clean(values["short_name"], 40)
    if values.get("description") is not None:
        row.description = _clean(values["description"], 1000)
    if values.get("page_url") is not None:
        row.page_url = _http_url(values["page_url"], allow_hash=True)
    if values.get("display_order") is not None:
        row.display_order = _order(values["display_order"])
    if values.get("is_published") is not None:
        row.is_published = _flag(values["is_published"])
    if _flag(values.get("remove_image")):
        delete_local_file(row.image_url)
        row.image_url = None
    saved = await _store(image, IMAGE_EXT, IMAGE_LIMIT)
    if saved:
        delete_local_file(row.image_url)
        row.image_url = saved
    row.updated_at = _now()


@router.post("/api/admin/yuga/departments")
async def create_department(
    name: str = Form(...), short_name: Optional[str] = Form(None), description: Optional[str] = Form(None),
    page_url: Optional[str] = Form(None), display_order: Optional[str] = Form(None),
    is_published: Optional[str] = Form("1"), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaDepartment(name=_require_title(name, "Department name"), created_at=_now())
    await _apply_department(row, locals(), image)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _dept_out(row)


@router.patch("/api/admin/yuga/departments/{item_id}")
async def update_department(
    item_id: int, name: Optional[str] = Form(None), short_name: Optional[str] = Form(None),
    description: Optional[str] = Form(None), page_url: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form(None),
    remove_image: Optional[str] = Form(None), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaDepartment, item_id)
    await _apply_department(row, locals(), image)
    db.commit()
    return _dept_out(row)


@router.delete("/api/admin/yuga/departments/{item_id}")
def delete_department(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaDepartment, item_id)
    delete_local_file(row.image_url)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Sponsors ----------

async def _apply_sponsor(row, values, image):
    if values.get("name") is not None:
        row.name = _require_title(values["name"], "Sponsor name")
    if values.get("website_url") is not None:
        row.website_url = _http_url(values["website_url"])
    if values.get("display_order") is not None:
        row.display_order = _order(values["display_order"])
    if values.get("is_published") is not None:
        row.is_published = _flag(values["is_published"])
    if _flag(values.get("remove_image")):
        delete_local_file(row.logo_url)
        row.logo_url = None
    saved = await _store(image, IMAGE_EXT, IMAGE_LIMIT)
    if saved:
        delete_local_file(row.logo_url)
        row.logo_url = saved
    row.updated_at = _now()


@router.post("/api/admin/yuga/sponsors")
async def create_sponsor(
    name: str = Form(...), website_url: Optional[str] = Form(None), display_order: Optional[str] = Form(None),
    is_published: Optional[str] = Form("0"), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaSponsor(name=_require_title(name, "Sponsor name"), created_at=_now())
    await _apply_sponsor(row, locals(), image)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _sponsor_out(row)


@router.patch("/api/admin/yuga/sponsors/{item_id}")
async def update_sponsor(
    item_id: int, name: Optional[str] = Form(None), website_url: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form(None),
    remove_image: Optional[str] = Form(None), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaSponsor, item_id)
    await _apply_sponsor(row, locals(), image)
    db.commit()
    return _sponsor_out(row)


@router.delete("/api/admin/yuga/sponsors/{item_id}")
def delete_sponsor(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaSponsor, item_id)
    delete_local_file(row.logo_url)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Coordinators ----------

async def _apply_coord(row, values, image):
    if values.get("name") is not None:
        row.name = _require_title(values["name"], "Name")
    if values.get("role") is not None:
        row.role = _clean(values["role"], 160)
    if values.get("category") is not None:
        category = (_clean(values["category"], 40) or "staff").lower()
        if category not in COORD_CATEGORIES:
            raise HTTPException(status_code=400, detail="Category must be staff, student, or other")
        row.category = category
    if values.get("phone") is not None:
        row.phone = _phone(values["phone"])
    if values.get("email") is not None:
        row.email = _email(values["email"])
    if values.get("display_order") is not None:
        row.display_order = _order(values["display_order"])
    if values.get("is_published") is not None:
        row.is_published = _flag(values["is_published"])
    if _flag(values.get("remove_image")):
        delete_local_file(row.photo_url)
        row.photo_url = None
    saved = await _store(image, IMAGE_EXT, IMAGE_LIMIT)
    if saved:
        delete_local_file(row.photo_url)
        row.photo_url = saved
    row.updated_at = _now()


@router.post("/api/admin/yuga/coordinators")
async def create_coordinator(
    name: str = Form(...), role: Optional[str] = Form(None), category: Optional[str] = Form("staff"),
    phone: Optional[str] = Form(None), email: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form("0"),
    image: Optional[UploadFile] = File(None), db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaCoordinator(name=_require_title(name, "Name"), category="staff", created_at=_now())
    await _apply_coord(row, locals(), image)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _coord_out(row)


@router.patch("/api/admin/yuga/coordinators/{item_id}")
async def update_coordinator(
    item_id: int, name: Optional[str] = Form(None), role: Optional[str] = Form(None),
    category: Optional[str] = Form(None), phone: Optional[str] = Form(None), email: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form(None),
    remove_image: Optional[str] = Form(None), image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaCoordinator, item_id)
    await _apply_coord(row, locals(), image)
    db.commit()
    return _coord_out(row)


@router.delete("/api/admin/yuga/coordinators/{item_id}")
def delete_coordinator(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaCoordinator, item_id)
    delete_local_file(row.photo_url)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Gallery ----------

async def _apply_gallery(row, values, image, require_image=False):
    if values.get("title") is not None:
        row.title = _clean(values["title"], 200)
    if values.get("description") is not None:
        row.description = _clean(values["description"], 1000)
    if values.get("alt_text") is not None:
        row.alt_text = _clean(values["alt_text"], 200)
    if values.get("category") is not None:
        category = (_clean(values["category"], 60) or "campus").lower()
        if category not in GALLERY_CATEGORIES:
            raise HTTPException(status_code=400, detail="Unknown gallery category")
        row.category = category
    if values.get("display_order") is not None:
        row.display_order = _order(values["display_order"])
    if values.get("is_published") is not None:
        row.is_published = _flag(values["is_published"])
    saved = await _store(image, IMAGE_EXT, IMAGE_LIMIT)
    if saved:
        delete_local_file(row.image_url)
        row.image_url = saved
    elif require_image and not row.image_url:
        raise HTTPException(status_code=400, detail="An image is required")
    row.updated_at = _now()


@router.post("/api/admin/yuga/gallery")
async def create_gallery(
    title: Optional[str] = Form(None), description: Optional[str] = Form(None),
    category: Optional[str] = Form("campus"), alt_text: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form("0"),
    image: Optional[UploadFile] = File(None), db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = models.YugaGallery(image_url="", category="campus", created_at=_now())
    await _apply_gallery(row, locals(), image, require_image=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _gallery_out(row)


@router.patch("/api/admin/yuga/gallery/{item_id}")
async def update_gallery(
    item_id: int, title: Optional[str] = Form(None), description: Optional[str] = Form(None),
    category: Optional[str] = Form(None), alt_text: Optional[str] = Form(None),
    display_order: Optional[str] = Form(None), is_published: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None), db: Session = Depends(get_db), _=Depends(auth.require_admin),
):
    row = _get(db, models.YugaGallery, item_id)
    await _apply_gallery(row, locals(), image)
    db.commit()
    return _gallery_out(row)


@router.delete("/api/admin/yuga/gallery/{item_id}")
def delete_gallery(item_id: int, db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    row = _get(db, models.YugaGallery, item_id)
    delete_local_file(row.image_url)
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/api/admin/yuga/registrations")
def admin_registrations(db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    rows = (
        db.query(models.YugaRegistration)
        .options(joinedload(models.YugaRegistration.events), joinedload(models.YugaRegistration.payment))
        .order_by(models.YugaRegistration.created_at.desc(), models.YugaRegistration.id.desc())
        .all()
    )
    return [{
        **_detail(row),
        "verified_paid": _is_verified_paid(row),
    } for row in rows]


@router.post("/api/admin/yuga/registrations/{reg_id}/delete")
@router.delete("/api/admin/yuga/registrations/{reg_id}")
def admin_delete_registration(
    reg_id: int,
    request: Request,
    reason: str = Form(...),
    confirm_public_id: str = Form(...),
    confirm_name: str = Form(...),
    db: Session = Depends(get_db),
    _=Depends(auth.require_admin),
):
    row = _reg_query(db).filter(models.YugaRegistration.id == reg_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Registration not found")
    if not _is_verified_paid(row):
        raise HTTPException(status_code=400, detail="Use the coordinator dashboard to delete registrations that are not verified paid records")
    _confirm_identity(row, confirm_public_id, confirm_name)
    public_id = delete_registration_record(
        db, row, "admin", login_guard.client_ip(request), _clean_reason(reason), allow_verified_paid=True
    )
    return {"ok": True, "public_id": public_id}


@router.post("/api/admin/yuga/reorder/{kind}")
def reorder_items(kind: str, ids: str = Form(...), db: Session = Depends(get_db), _=Depends(auth.require_admin)):
    models_by_kind = {
        "highlights": models.YugaHighlight, "events": models.YugaEvent, "schedule": models.YugaSchedule,
        "programme": models.YugaProgramme, "departments": models.YugaDepartment, "sponsors": models.YugaSponsor,
        "coordinators": models.YugaCoordinator, "gallery": models.YugaGallery,
    }
    model = models_by_kind.get(kind)
    if not model:
        raise HTTPException(status_code=400, detail="Unknown list")
    try:
        id_list = [int(part) for part in ids.split(",") if part.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Reorder list is invalid")
    for index, item_id in enumerate(id_list, start=1):
        row = db.query(model).filter(model.id == item_id).first()
        if row:
            row.display_order = index
            if hasattr(row, "updated_at"):
                row.updated_at = _now()
    db.commit()
    return {"ok": True}

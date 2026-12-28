"""Server-managed 30-day administrator sessions.

The browser stores only an HTTP-only cookie. The database stores a SHA-256 hash
of that token. Sessions expire after 30 days and are not extended on page visits.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Request, Response
from sqlalchemy.orm import Session

import auth
import models

COOKIE_NAME = "kkm_admin_remember"
REMEMBER_DAYS = 30


def hash_token(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()


def _cookie_secure(request: Request) -> bool:
    if auth.IS_PRODUCTION:
        return True
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").split(",")[0].strip().lower()
    return proto == "https"


def attach_cookie(response: Response, raw_token: str, request: Request) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=raw_token,
        max_age=REMEMBER_DAYS * 24 * 60 * 60,
        expires=REMEMBER_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=_cookie_secure(request),
        samesite="lax",
        path="/",
    )


def clear_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=_cookie_secure(request),
        samesite="lax",
    )


def revoke_all(db: Session) -> None:
    now = datetime.utcnow()
    rows = db.query(models.AdminRememberSession).filter(models.AdminRememberSession.revoked_at.is_(None)).all()
    for row in rows:
        row.revoked_at = now
    db.commit()


def issue(db: Session, admin: models.AdminUser) -> str:
    revoke_all(db)
    raw = secrets.token_urlsafe(32)
    db.add(models.AdminRememberSession(
        admin_id=admin.id,
        token_hash=hash_token(raw),
        token_version=int(admin.token_version or 1),
        expires_at=datetime.utcnow() + timedelta(days=REMEMBER_DAYS),
    ))
    db.commit()
    return raw


def resolve(db: Session, request: Request):
    raw = request.cookies.get(COOKIE_NAME) or ""
    if not raw:
        return None
    digest = hash_token(raw)
    row = db.query(models.AdminRememberSession).filter(models.AdminRememberSession.token_hash == digest).first()
    if not row or row.revoked_at is not None:
        return None
    if not hmac.compare_digest(row.token_hash, digest):
        return None
    if row.expires_at <= datetime.utcnow():
        row.revoked_at = datetime.utcnow()
        db.commit()
        return None
    admin = db.query(models.AdminUser).filter(models.AdminUser.id == row.admin_id).first()
    if not admin:
        return None
    if int(admin.totp_enabled or 0) != 1:
        return None
    if int(admin.token_version or 1) != int(row.token_version or 1):
        return None
    return admin

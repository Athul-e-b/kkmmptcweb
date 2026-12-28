"""Keep the singleton administrator login ready without creating duplicate accounts.

The initial password is read from ADMIN_INITIAL_PASSWORD when activation is needed.
The plaintext value is never logged or written to disk.
"""
import os

import auth
import models
from database import SessionLocal

ADMIN_USERNAME = "admin"


def _unused_phone(db) -> str:
    candidate = "6000000000"
    while db.query(models.AdminUser).filter(models.AdminUser.phone == candidate).first():
        candidate = str(int(candidate) + 1)
    return candidate


def ensure_admin_account() -> None:
    db = SessionLocal()
    try:
        admin = db.query(models.AdminUser).first()
        initial = os.environ.get("ADMIN_INITIAL_PASSWORD") or ""
        if admin:
            changed = False
            if (admin.username or "").strip().lower() != ADMIN_USERNAME:
                admin.username = ADMIN_USERNAME
                changed = True
                if initial and not auth.password_issues(initial):
                    admin.password_hash = auth.hash_password(initial)
                    admin.must_change_password = 1
                    admin.token_version = int(admin.token_version or 1) + 1
            if changed:
                db.commit()
            return

        if not initial or auth.password_issues(initial):
            return

        phone = _unused_phone(db)
        email = "admin@kkmmptc.local"
        if db.query(models.AdminUser).filter(models.AdminUser.email == email).first():
            email = "administrator@kkmmptc.local"
        db.add(models.AdminUser(
            slot=1,
            name="College Administrator",
            username=ADMIN_USERNAME,
            email=email,
            phone=phone,
            password_hash=auth.hash_password(initial),
            setup_completed=1,
            must_change_password=1,
            totp_enabled=0,
            token_version=1,
        ))
        db.commit()
    finally:
        db.close()

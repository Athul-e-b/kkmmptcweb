"""One sign-in path for the college office and department staff.

The role comes from the account that matched the password, never from the form.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

import auth
import audit_log
import login_guard
import models
import totp_auth

DEACTIVATED = "This account is deactivated."


def _admin_for_username(db: Session, username: str):
    text = (username or "").strip()
    email = text.lower()
    phone = auth.normalize_phone(text)
    query = db.query(models.AdminUser)
    if "@" in email:
        return query.filter(models.AdminUser.email == email).first()
    if auth.PHONE_RE.match(phone):
        return query.filter(models.AdminUser.phone == phone).first()
    uname = auth.normalize_username(text)
    if uname:
        return query.filter(models.AdminUser.username == uname).first()
    return None


def _fail(db, user, ip: str, actor: str, count_account: bool = True) -> None:
    login_guard.note_failure(db, user if count_account else None, ip)
    audit_log.record("login_failure", actor or "unknown", ip, "Rejected sign-in")
    raise HTTPException(status_code=401, detail=login_guard.GENERIC_FAILURE)


def _admin_challenge(admin, db, ip: str) -> dict:
    login_guard.note_success(db, admin, ip)
    if int(admin.totp_enabled or 0) == 1 and admin.totp_secret:
        audit_log.record("login_mfa_required", "admin", ip, "Password accepted; authenticator code required")
        return {
            "mfa_required": True,
            "challenge_token": auth.create_scoped_token("admin-mfa", 5),
        }
    admin.totp_secret = totp_auth.new_secret()
    admin.totp_enabled = 0
    db.commit()
    audit_log.record("login_mfa_setup", "admin", ip, "Password accepted; authenticator enrollment started")
    return {
        "mfa_setup_required": True,
        "setup_token": auth.create_scoped_token("admin-mfa-setup", 10),
        "secret": admin.totp_secret,
        "otpauth_uri": totp_auth.provisioning_uri(admin.totp_secret),
    }


def authenticate(db: Session, username: str, password: str, ip: str) -> dict:
    login_guard.reject_if_ip_blocked(ip)
    label = auth.normalize_username(username) if "@" not in (username or "") else (username or "").strip().lower()
    admin_match = _admin_for_username(db, username)
    if "@" in (username or "") or admin_match:
        department_user = None
    else:
        department_user = (
            db.query(models.DepartmentUser)
            .filter(models.DepartmentUser.username == auth.normalize_username(username))
            .first()
        )
    if department_user:
        if login_guard.account_is_locked(department_user):
            _fail(db, None, ip, department_user.username, count_account=False)
        if not auth.verify_password(password, department_user.password_hash):
            _fail(db, department_user, ip, department_user.username)
        if int(department_user.is_active or 0) != 1:
            audit_log.record("login_failure", department_user.username, ip, "Deactivated account")
            raise HTTPException(status_code=403, detail=DEACTIVATED)
        login_guard.note_success(db, department_user, ip)
        audit_log.record("login_success", department_user.username, ip, "Department staff")
        return {
            "role": "department",
            "access_token": auth.create_department_token(department_user.id, department_user.token_version or 1),
            "token_type": "bearer",
        }
    admin = admin_match
    if admin and login_guard.account_is_locked(admin):
        _fail(db, None, ip, "admin", count_account=False)
    if not admin:
        login_guard.burn_time()
        _fail(db, None, ip, label, count_account=False)
    if not auth.verify_password(password, admin.password_hash):
        _fail(db, admin, ip, "admin")
    return _admin_challenge(admin, db, ip)


def confirm_setup(db: Session, setup_token: str, code: str, ip: str) -> dict:
    auth.read_scoped_token(setup_token, "admin-mfa-setup")
    admin = db.query(models.AdminUser).first()
    if not admin or not admin.totp_secret or not totp_auth.verify_code(admin.totp_secret, code):
        audit_log.record("login_failure", "admin", ip, "Authenticator enrollment code rejected")
        raise HTTPException(status_code=401, detail=login_guard.GENERIC_FAILURE)
    admin.totp_enabled = 1
    admin.token_version = int(admin.token_version or 1) + 1
    db.commit()
    import remember_sessions
    remember_sessions.revoke_all(db)
    audit_log.record("mfa_enabled", "admin", ip, "Authenticator app enabled")
    audit_log.record("login_success", "admin", ip, "Administrator")
    return {
        "role": "admin",
        "access_token": auth.create_access_token(admin.phone, admin.token_version),
        "token_type": "bearer",
        "must_change_password": int(admin.must_change_password or 0) == 1,
    }


def confirm_code(db: Session, challenge_token: str, code: str, ip: str) -> dict:
    auth.read_scoped_token(challenge_token, "admin-mfa")
    admin = db.query(models.AdminUser).first()
    if not admin or int(admin.totp_enabled or 0) != 1 or not totp_auth.verify_code(admin.totp_secret, code):
        audit_log.record("login_failure", "admin", ip, "Authenticator code rejected")
        raise HTTPException(status_code=401, detail=login_guard.GENERIC_FAILURE)
    audit_log.record("login_success", "admin", ip, "Administrator")
    return {
        "role": "admin",
        "access_token": auth.create_access_token(admin.phone, admin.token_version or 1),
        "token_type": "bearer",
        "must_change_password": int(admin.must_change_password or 0) == 1,
    }


def change_admin_password(db: Session, current_password: str, new_password: str, confirm_password: str, code: str, ip: str) -> None:
    admin = db.query(models.AdminUser).first()
    if not admin or not auth.verify_password(current_password, admin.password_hash):
        audit_log.record("password_change_failure", "admin", ip, "Current password rejected")
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if int(admin.totp_enabled or 0) != 1 or not totp_auth.verify_code(admin.totp_secret, code):
        audit_log.record("password_change_failure", "admin", ip, "Authenticator code rejected")
        raise HTTPException(status_code=400, detail="Authenticator code is incorrect")
    if new_password != confirm_password:
        raise HTTPException(status_code=400, detail="Password and confirm password do not match")
    if auth.verify_password(new_password, admin.password_hash):
        raise HTTPException(status_code=400, detail="Choose a password that is different from the current one")
    issues = auth.password_issues(new_password)
    if issues:
        raise HTTPException(status_code=400, detail="Password is not strong enough. It needs " + ", ".join(issues) + ".")
    admin.password_hash = auth.hash_password(new_password)
    admin.must_change_password = 0
    admin.token_version = int(admin.token_version or 1) + 1
    db.commit()
    import remember_sessions
    remember_sessions.revoke_all(db)
    audit_log.record("password_change", "admin", ip, "Administrator password changed")

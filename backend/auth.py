"""
JWT admin sessions authenticated against the registered AdminUser password hash.
Passwords are never stored or compared in plaintext.

Set JWT_SECRET in production. Registration OTP 1234 is development-only
(KKM_ENV != production).
"""
import os
import re
import time
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
import bcrypt

_DEV_JWT_SECRET = "dev-secret-change-me-in-production"
ALGORITHM = "HS256"
DEPARTMENT_TOKEN_EXPIRE_MINUTES = 60 * 8
ADMIN_TOKEN_EXPIRE_MINUTES = 120
ADMIN_IDLE_SECONDS = 30 * 60
_admin_seen = {}
KKM_ENV = os.environ.get("KKM_ENV", "development").strip().lower()
IS_PRODUCTION = KKM_ENV in ("production", "prod") or (os.environ.get("RENDER") or "").strip().lower() in ("true", "1")


def jwt_secret_from_env() -> str:
    return (os.environ.get("JWT_SECRET") or "").strip()


def jwt_configuration_ok() -> bool:
    """Production must supply JWT_SECRET and must not use the development fallback."""
    secret = jwt_secret_from_env()
    if IS_PRODUCTION:
        return bool(secret) and secret != _DEV_JWT_SECRET
    return True


def resolve_secret_key() -> str:
    secret = jwt_secret_from_env()
    if IS_PRODUCTION:
        if not jwt_configuration_ok():
            raise RuntimeError("JWT_SECRET must be set to a unique production value")
        return secret
    return secret or _DEV_JWT_SECRET


SECRET_KEY = resolve_secret_key()

# DEVELOPMENT ONLY — never used when KKM_ENV=production
DEV_OTP = "1234"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/admin/login", auto_error=False)

PASSWORD_SPECIAL = re.compile(r"[^A-Za-z0-9]")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    return digits


def password_issues(password: str) -> list:
    issues = []
    if not password or len(password) < 8:
        issues.append("at least 8 characters")
    if not re.search(r"[A-Z]", password or ""):
        issues.append("an uppercase letter")
    if not re.search(r"[a-z]", password or ""):
        issues.append("a lowercase letter")
    if not re.search(r"\d", password or ""):
        issues.append("a number")
    if not PASSWORD_SPECIAL.search(password or ""):
        issues.append("a special character")
    return issues


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(plain: str, hashed: str) -> bool:
    if not plain or not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")


def normalize_username(raw: str) -> str:
    return (raw or "").strip().lower()


def create_access_token(phone: str, token_version: int = 1) -> str:
    expire = datetime.utcnow() + timedelta(minutes=ADMIN_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": "admin", "phone": phone, "tv": int(token_version or 1), "exp": expire},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def create_scoped_token(scope: str, minutes: int = 5) -> str:
    """Short-lived token for authenticator setup or the second login step. Not an admin session."""
    expire = datetime.utcnow() + timedelta(minutes=minutes)
    return jwt.encode({"sub": scope, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def create_department_token(user_id: int, token_version: int) -> str:
    expire = datetime.utcnow() + timedelta(minutes=DEPARTMENT_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": "department", "uid": int(user_id), "tv": int(token_version), "exp": expire},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def _decode_token(token: str) -> dict:
    if token is None:
        raise HTTPException(status_code=401, detail="Login required")
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Session expired, please log in again")


def read_scoped_token(token: str, scope: str) -> dict:
    payload = _decode_token(token)
    if payload.get("sub") != scope:
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    return payload


def _assert_admin_session(payload: dict) -> None:
    if payload.get("sub") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    try:
        version = int(payload.get("tv"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    from database import SessionLocal
    import models

    db = SessionLocal()
    try:
        admin = db.query(models.AdminUser).first()
        if not admin or int(admin.token_version or 1) != version or int(admin.totp_enabled or 0) != 1:
            raise HTTPException(status_code=401, detail="Session expired, please log in again")
        key = f"{admin.id}:{version}"
        now = time.time()
        last = _admin_seen.get(key)
        if last is not None and now - last > ADMIN_IDLE_SECONDS:
            _admin_seen.pop(key, None)
            raise HTTPException(status_code=401, detail="Session expired, please log in again")
        _admin_seen[key] = now
    finally:
        db.close()


_PASSWORD_CHANGE_PATHS = {
    "/api/admin/password",
    "/api/admin/logout",
    "/api/admin/session",
}


def _admin_from_remember_cookie(request: Request):
    from database import SessionLocal
    import remember_sessions

    db = SessionLocal()
    try:
        return remember_sessions.resolve(db, request)
    finally:
        db.close()


def _authenticate_admin(request: Request, token: str) -> None:
    if token:
        _assert_admin_session(_decode_token(token))
        return
    if _admin_from_remember_cookie(request):
        return
    raise HTTPException(status_code=401, detail="Login required")


def require_admin(request: Request, token: str = Depends(oauth2_scheme)):
    _authenticate_admin(request, token)
    if request.url.path not in _PASSWORD_CHANGE_PATHS:
        from database import SessionLocal
        import models

        db = SessionLocal()
        try:
            admin = db.query(models.AdminUser).first()
            if admin and int(admin.must_change_password or 0) == 1:
                raise HTTPException(status_code=403, detail="Password change required")
        finally:
            db.close()
    return True


def _load_department_user(payload: dict):
    """Department identity comes only from the signed token plus the live database row."""
    from database import SessionLocal
    import models

    if payload.get("sub") != "department":
        raise HTTPException(status_code=401, detail="Department login required")
    try:
        user_id = int(payload.get("uid"))
        token_version = int(payload.get("tv"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Department login required")
    db = SessionLocal()
    try:
        user = db.query(models.DepartmentUser).filter(models.DepartmentUser.id == user_id).first()
        if not user or int(user.token_version or 0) != token_version:
            raise HTTPException(status_code=401, detail="Session expired, please log in again")
        if int(user.is_active or 0) != 1:
            raise HTTPException(status_code=403, detail="This account is deactivated.")
        db.expunge(user)
        return user
    finally:
        db.close()


def require_department_user(token: str = Depends(oauth2_scheme)):
    return _load_department_user(_decode_token(token))


def require_actor(request: Request, token: str = Depends(oauth2_scheme)):
    """Central admin, or the department user stored in the token."""
    if token:
        payload = _decode_token(token)
        if payload.get("sub") == "admin":
            _assert_admin_session(payload)
            return {"role": "admin", "user": None, "name": "admin"}
        if payload.get("sub") == "department":
            user = _load_department_user(payload)
            return {"role": "department", "user": user, "name": user.username}
        raise HTTPException(status_code=401, detail="Login required")
    if _admin_from_remember_cookie(request):
        return {"role": "admin", "user": None, "name": "admin"}
    raise HTTPException(status_code=401, detail="Login required")


def assert_department_access(actor: dict, department_id: int) -> None:
    """Admin may manage every department. A department user may manage only their own."""
    if not actor or actor.get("role") == "admin":
        return
    user = actor.get("user")
    if not user or int(user.department_id) != int(department_id):
        raise HTTPException(status_code=403, detail="You can only manage your own department.")

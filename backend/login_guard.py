"""Temporary login throttling. Locks expire on their own and are not permanent."""
import time
from datetime import datetime, timedelta

import bcrypt
from fastapi import HTTPException, Request

GENERIC_FAILURE = "Invalid username or password"
TOO_MANY = "Too many attempts. Try again later."

_ip_hits = {}
_ip_locked_until = {}
_DUMMY_HASH = bcrypt.hashpw(b"kkm-login-timing-pad", bcrypt.gensalt(rounds=12)).decode("ascii")


def reset_state() -> None:
    """Clear in-memory counters. Used by tests."""
    _ip_hits.clear()
    _ip_locked_until.clear()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for") or ""
    if forwarded:
        return forwarded.split(",")[0].strip()[:64] or "unknown"
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _prune(ip: str, now: float) -> list:
    recent = [stamp for stamp in _ip_hits.get(ip, []) if now - stamp < 900]
    _ip_hits[ip] = recent
    return recent


def reject_if_ip_blocked(ip: str) -> None:
    now = time.time()
    until = _ip_locked_until.get(ip, 0)
    if until > now:
        raise HTTPException(status_code=429, detail=TOO_MANY)
    if until:
        _ip_locked_until.pop(ip, None)
    _prune(ip, now)


def account_is_locked(user) -> bool:
    until = getattr(user, "locked_until", None) if user is not None else None
    if not until:
        return False
    return until > datetime.utcnow()


def note_failure(db, user, ip: str) -> None:
    now = time.time()
    recent = _prune(ip, now)
    recent.append(now)
    _ip_hits[ip] = recent
    if len(recent) >= 8:
        _ip_locked_until[ip] = now + 900
        _ip_hits[ip] = []
    if user is not None:
        user.failed_attempts = int(user.failed_attempts or 0) + 1
        if user.failed_attempts >= 5:
            user.locked_until = datetime.utcnow() + timedelta(minutes=10)
            user.failed_attempts = 0
        db.commit()
    delay = (0, 0, 1, 2, 4)[min(len(recent), 4)]
    if delay and not _ip_locked_until.get(ip):
        time.sleep(delay)


def note_success(db, user, ip: str) -> None:
    _ip_hits.pop(ip, None)
    _ip_locked_until.pop(ip, None)
    if user is None:
        return
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()


def burn_time() -> None:
    """Spend a password check when no account matched, so missing names are not faster."""
    try:
        bcrypt.checkpw(b"invalid", _DUMMY_HASH.encode("ascii"))
    except ValueError:
        return

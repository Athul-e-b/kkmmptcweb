"""Single staff sign-in. The server decides admin or department from the account."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from database import get_db
import login_guard
import models
import remember_sessions
import schemas
import staff_access

router = APIRouter(prefix="/api/staff-portal", tags=["staff-portal"])


@router.post("/login")
def login(payload: schemas.StaffLoginRequest, request: Request, db: Session = Depends(get_db)):
    return staff_access.authenticate(db, payload.username, payload.password, login_guard.client_ip(request))


def _admin_mfa_response(result: dict, remember_me: bool, request: Request, db: Session):
    if not remember_me or result.get("role") != "admin":
        return result
    admin = db.query(models.AdminUser).first()
    raw = remember_sessions.issue(db, admin)
    body = {key: value for key, value in result.items() if key != "access_token"}
    body["remember_session"] = True
    response = JSONResponse(body)
    remember_sessions.attach_cookie(response, raw, request)
    return response


@router.post("/mfa")
def mfa(payload: schemas.StaffMfaRequest, request: Request, db: Session = Depends(get_db)):
    ip = login_guard.client_ip(request)
    if payload.setup_token:
        result = staff_access.confirm_setup(db, payload.setup_token, payload.code, ip)
        return _admin_mfa_response(result, payload.remember_me, request, db)
    if payload.challenge_token:
        result = staff_access.confirm_code(db, payload.challenge_token, payload.code, ip)
        return _admin_mfa_response(result, payload.remember_me, request, db)
    raise HTTPException(status_code=400, detail=login_guard.GENERIC_FAILURE)

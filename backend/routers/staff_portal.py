"""Single staff sign-in. The server decides admin or department from the account."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from database import get_db
import login_guard
import schemas
import staff_access

router = APIRouter(prefix="/api/staff-portal", tags=["staff-portal"])


@router.post("/login")
def login(payload: schemas.StaffLoginRequest, request: Request, db: Session = Depends(get_db)):
    return staff_access.authenticate(db, payload.username, payload.password, login_guard.client_ip(request))


@router.post("/mfa")
def mfa(payload: schemas.StaffMfaRequest, request: Request, db: Session = Depends(get_db)):
    ip = login_guard.client_ip(request)
    if payload.setup_token:
        return staff_access.confirm_setup(db, payload.setup_token, payload.code, ip)
    if payload.challenge_token:
        return staff_access.confirm_code(db, payload.challenge_token, payload.code, ip)
    raise HTTPException(status_code=400, detail=login_guard.GENERIC_FAILURE)

"""
KKMMPTC — FastAPI backend (staff/HOD/events/principal/grievances/notices/
applications + image uploads) + static frontend server.

Run with:  uvicorn main:app --reload
Then open: http://localhost:8000
"""
import os
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.middleware.gzip import GZipMiddleware
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from seo import ROBOTS_TXT, build_sitemap, canonical_redirect, forwarded_proto, is_private_path, request_host

from database import Base, engine, ensure_sqlite_columns, get_db, SessionLocal, seed_scrolling_notifications_if_empty, seed_campus_pages_if_missing, seed_first_year_if_missing
from admin_setup import ensure_admin_account
from department_labs import seed_department_laboratories
from yuga_seed import seed_yuga_if_missing
from yuga_register_setup import ensure_registration_setup
import auth
import audit_log
import login_guard
import models
from routers import admin_auth, departments, staff, events, principal, grievances, notices, applications, gallery, college_info, scrolling_notifications, department_auth, department_users, campus_life, clubs, department_content, first_year, staff_portal, yuga, yuga_register, yuga_coordinator

Base.metadata.create_all(bind=engine)
ensure_sqlite_columns()
ensure_admin_account()
seed_scrolling_notifications_if_empty()
seed_campus_pages_if_missing()
seed_first_year_if_missing()
seed_yuga_if_missing()
ensure_registration_setup()
_lab_db = SessionLocal()
try:
    seed_department_laboratories(_lab_db)
finally:
    _lab_db.close()

app = FastAPI(title="KKMMPTC Admin API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://kkmmptc.com",
        "https://www.kkmmptc.com",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Yuga-Access-Token"],
)
app.add_middleware(GZipMiddleware, minimum_size=500)


@app.middleware("http")
async def no_cache_for_frontend(request: Request, call_next):
    """
    This project's HTML/CSS/JS files change frequently during development.
    Without this, browsers can cache them aggressively and keep showing an
    old version after a fix ships — the classic "I fixed it but it still
    looks broken" trap. /api/* and /uploads/* responses are left alone
    (uploaded images are immutable once created, so those are fine to cache).
    """
    response = await call_next(request)
    if request.url.path.startswith("/api/") or not request.url.path.startswith("/uploads/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    if is_private_path(request.url.path):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if forwarded_proto(request.headers) == "https" or request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


_AUDIT_SKIP = ("/login", "/mfa", "/logout", "/register", "/password")


def _audit_actor(request: Request) -> str:
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        try:
            payload = jwt.decode(header.split(" ", 1)[1].strip(), auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        except (JWTError, IndexError, AttributeError):
            payload = None
        if payload and payload.get("sub") == "admin":
            return "admin"
        if payload and payload.get("sub") == "department":
            return "department:" + str(payload.get("uid") or "")
    if auth._admin_from_remember_cookie(request):
        return "admin"
    return "anonymous"


@app.middleware("http")
async def audit_protected_changes(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if request.method not in ("POST", "PUT", "PATCH", "DELETE") or not path.startswith("/api/"):
        return response
    if response.status_code >= 400 or any(part in path for part in _AUDIT_SKIP):
        return response
    if "department-users" in path:
        event = "account_change"
    elif "department-content" in path or "department-clubs" in path or path.startswith("/api/staff"):
        event = "content_change"
    else:
        event = "admin_change"
    audit_log.record(event, _audit_actor(request), login_guard.client_ip(request), f"{request.method} {path}")
    return response


@app.middleware("http")
async def primary_host(request: Request, call_next):
    target = canonical_redirect(
        request_host(request.headers),
        forwarded_proto(request.headers),
        request.url.path,
        request.url.query,
    )
    if target:
        return RedirectResponse(target, status_code=301)
    return await call_next(request)


app.include_router(admin_auth.router)
app.include_router(departments.router)
app.include_router(staff.router)
app.include_router(events.router)
app.include_router(principal.router)
app.include_router(grievances.router)
app.include_router(notices.router)
app.include_router(applications.router)
app.include_router(gallery.router)
app.include_router(college_info.router)
app.include_router(scrolling_notifications.router)
app.include_router(department_auth.router)
app.include_router(staff_portal.router)
app.include_router(department_users.router)
app.include_router(campus_life.router)
app.include_router(clubs.router)
app.include_router(department_content.router)
app.include_router(first_year.router)
app.include_router(yuga.router)
app.include_router(yuga_register.router)
app.include_router(yuga_coordinator.router)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOADS_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")


@app.api_route("/robots.txt", methods=["GET", "HEAD"], include_in_schema=False)
def robots_txt():
    return Response(content=ROBOTS_TXT, media_type="text/plain")


@app.api_route("/sitemap.xml", methods=["GET", "HEAD"], include_in_schema=False)
def sitemap_xml():
    return Response(content=build_sitemap(FRONTEND_DIR), media_type="application/xml")


@app.get("/api/health")
def health():
    return {"status": "ok"}


def _admin_registered(db: Session) -> bool:
    return db.query(models.AdminUser).first() is not None


@app.get("/admin-register", include_in_schema=False)
@app.get("/admin-register.html", include_in_schema=False)
def admin_register_page(db: Session = Depends(get_db)):
    """Unlisted setup URL. Closed permanently after the first admin is created."""
    if _admin_registered(db):
        return HTMLResponse(
            "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Forbidden</title></head>"
            "<body style='font-family:sans-serif;padding:2rem'><h1>403 Forbidden</h1>"
            "<p>Admin registration is closed.</p></body></html>",
            status_code=403,
        )
    path = os.path.join(FRONTEND_DIR, "admin-register.html")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, headers={"X-Robots-Tag": "noindex, nofollow"})


@app.get("/staff-portal", include_in_schema=False)
@app.get("/staff-portal/", include_in_schema=False)
def staff_portal_page():
    path = os.path.join(FRONTEND_DIR, "staff-portal", "index.html")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


@app.get("/admin-login", include_in_schema=False)
@app.get("/admin-login.html", include_in_schema=False)
def admin_login_page():
    path = os.path.join(FRONTEND_DIR, "admin-login.html")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path)


if os.path.isdir(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

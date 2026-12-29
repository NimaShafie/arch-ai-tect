# server/routers/auth.py
import time
from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from passlib.hash import bcrypt

from ..db import get_session
from ..models import User
from ..core.session import set_user, clear

router = APIRouter()
templates = Jinja2Templates(directory="server/templates")

# ---------------------------------------------------------------------------
# Lightweight in-memory brute-force throttle.
# Keyed by client IP + email; counts failed attempts in a sliding window.
# This is per-process (fine for a single uvicorn worker); put a proper rate
# limiter / WAF in front for multi-worker or hardened deployments.
# ---------------------------------------------------------------------------
_RATE_WINDOW_SECONDS = 300          # 5 minutes
_RATE_MAX_ATTEMPTS = 10             # failures allowed per window
_failed_attempts: Dict[str, List[float]] = defaultdict(list)


def _rate_key(request: Request, email: str) -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{ip}:{email.strip().lower()}"


def _is_rate_limited(key: str) -> bool:
    now = time.time()
    recent = [t for t in _failed_attempts[key] if now - t < _RATE_WINDOW_SECONDS]
    _failed_attempts[key] = recent
    return len(recent) >= _RATE_MAX_ATTEMPTS


def _record_failure(key: str) -> None:
    _failed_attempts[key].append(time.time())


def _clear_failures(key: str) -> None:
    _failed_attempts.pop(key, None)


def ctx(request: Request, **extra):
    base = {"request": request}
    base.update(extra); return base

@router.get("/auth", response_class=HTMLResponse, include_in_schema=False)
def auth_tabs(request: Request):
    return templates.TemplateResponse(request, "auth.html", ctx(request, title="Account"))

@router.post("/auth/register", response_class=HTMLResponse, include_in_schema=False)
def register(request: Request, email: str = Form(...), password: str = Form(...), display_name: str = Form(...)):
    email = email.strip().lower()
    key = _rate_key(request, email)
    if _is_rate_limited(key):
        return templates.TemplateResponse(
            request,
            "auth.html",
            ctx(request, title="Account", register_error="Too many attempts. Please wait a few minutes and try again."),
            status_code=429,
        )
    with get_session() as s:
        if s.query(User).filter(User.email == email).first():
            return templates.TemplateResponse(request, "auth.html", ctx(request, title="Account", register_error="Email already registered."), status_code=400)
        u = User(email=email, password_hash=bcrypt.hash(password), display_name=display_name.strip())
        s.add(u); s.commit(); s.refresh(u)
    resp = RedirectResponse("/", status_code=303)
    set_user(resp, u.id)
    return resp

@router.post("/auth/login", response_class=HTMLResponse, include_in_schema=False)
def login(request: Request, email: str = Form(...), password: str = Form(...)):
    email = email.strip().lower()
    key = _rate_key(request, email)
    if _is_rate_limited(key):
        return templates.TemplateResponse(
            request,
            "auth.html",
            ctx(request, title="Account", login_error="Too many attempts. Please wait a few minutes and try again."),
            status_code=429,
        )
    with get_session() as s:
        u = s.query(User).filter(User.email == email).first()
        if not u or not bcrypt.verify(password, u.password_hash):
            _record_failure(key)
            return templates.TemplateResponse(request, "auth.html", ctx(request, title="Account", login_error="Invalid credentials."), status_code=400)
    _clear_failures(key)
    resp = RedirectResponse("/", status_code=303)
    set_user(resp, u.id)
    return resp

@router.post("/auth/logout", include_in_schema=False)
def logout(_: Request):
    resp = RedirectResponse("/", status_code=303)
    clear(resp)
    return resp

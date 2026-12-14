# server/core/session.py
import secrets
from typing import Dict, Any, Optional, List
from itsdangerous import URLSafeSerializer, BadSignature
from fastapi import Request, Response
from .config import (
    AW_SECRET,
    SESSION_COOKIE,
    SESSION_COOKIE_SECURE,
    TRUSTED_AUTH_ENABLED,
    TRUSTED_EMAIL_HEADER,
    TRUSTED_NAME_HEADER,
    TRUSTED_AUTO_PROVISION,
)
from ..db import get_session
from ..models import User

_signer = URLSafeSerializer(AW_SECRET, salt="aw-session")

def _payload(request: Request) -> Dict[str, Any]:
    tok = request.cookies.get(SESSION_COOKIE)
    if not tok:
        return {}
    try:
        return _signer.loads(tok)
    except BadSignature:
        return {}

def _write(resp: Response, payload: Dict[str, Any]) -> None:
    resp.set_cookie(
        SESSION_COOKIE,
        _signer.dumps(payload),
        httponly=True,
        samesite="lax",
        secure=SESSION_COOKIE_SECURE,
        max_age=60 * 60 * 24 * 14,
    )

def set_user(resp: Response, user_id: int) -> None:
    _write(resp, {"uid": user_id})

def clear(resp: Response) -> None:
    resp.delete_cookie(SESSION_COOKIE)

def _trusted_header_user(request: Request) -> Optional[User]:
    """
    Resolve the user from a trusted identity header injected by a reverse proxy
    / identity-aware gateway. Enabled only when TRUSTED_AUTH_ENABLED is set, and
    safe only when such a proxy is the sole ingress (otherwise the header can be
    spoofed). Auto-provisions a local user on first sight when configured.
    """
    if not TRUSTED_AUTH_ENABLED:
        return None
    email = (request.headers.get(TRUSTED_EMAIL_HEADER) or "").strip().lower()
    if not email:
        return None

    with get_session() as s:
        user = s.query(User).filter(User.email == email).first()
        if user:
            return user
        if not TRUSTED_AUTO_PROVISION:
            return None
        display = (
            request.headers.get(TRUSTED_NAME_HEADER) or email.split("@", 1)[0]
        ).strip()
        # SSO users never sign in with a local password; store an unusable one.
        user = User(
            email=email,
            password_hash="sso:" + secrets.token_urlsafe(16),
            display_name=display,
        )
        s.add(user)
        s.commit()
        s.refresh(user)
        return user


def current_user(request: Request) -> Optional[User]:
    # Trusted-header SSO takes precedence when enabled.
    trusted = _trusted_header_user(request)
    if trusted is not None:
        return trusted

    p = _payload(request)
    uid = p.get("uid")
    if not uid:
        return None
    with get_session() as s:
        return s.get(User, uid)

def guest_temps(request: Request) -> List[str]:
    p = _payload(request)
    t = p.get("temps")
    return t if isinstance(t, list) else []

def add_guest_temp(resp: Response, request: Request, slug: str) -> None:
    p = _payload(request)
    t = p.get("temps") or []
    if slug not in t:
        t.append(slug)
    p.pop("uid", None)
    p["guest"] = True
    p["temps"] = t
    _write(resp, p)

def del_guest_temp(resp: Response, request: Request, slug: str) -> None:
    p = _payload(request)
    t = p.get("temps") or []
    if slug in t:
        t.remove(slug)
    p["temps"] = t
    _write(resp, p)

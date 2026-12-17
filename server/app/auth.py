"""Google sign-in, sessions and access checks."""
from collections.abc import Mapping
from html import escape
from typing import Any

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import MemberOut
from app.config import Settings
from app.db import get_db, utcnow
from app.models import Member

GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"
SESSION_COOKIE = "todo_session"
SESSION_MAX_AGE = 30 * 24 * 60 * 60  # 30 days, renewed on every response
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

router = APIRouter()


def build_oauth(settings: Settings) -> OAuth:
    oauth = OAuth()
    oauth.register(
        name="google",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        server_metadata_url=GOOGLE_METADATA_URL,
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth


def display_name_from_claims(claims: Mapping[str, Any]) -> str:
    for key in ("given_name", "name"):
        value = (claims.get(key) or "").strip()
        if value:
            return value
    return (claims.get("email") or "").split("@", 1)[0]


def sign_in_from_google(db: Session, claims: Mapping[str, Any]) -> Member | None:
    email = (claims.get("email") or "").strip().lower()
    if not email or claims.get("email_verified") is not True:
        return None
    member = db.scalars(
        select(Member).where(func.lower(Member.email) == email, Member.active.is_(True))
    ).first()
    if member is None:
        return None
    member.display_name = display_name_from_claims(claims)
    member.avatar_url = claims.get("picture") or None
    member.last_login_at = utcnow()
    return member


def member_from_session(request: Request, db: Session) -> Member:
    member_id = request.session.get("member_id")
    member = db.get(Member, member_id) if isinstance(member_id, int) else None
    if member is None or not member.active:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Not signed in")
    # Writing marks the session modified, so the cookie (and its 30-day limit)
    # is renewed on every visit: sessions last 30 days since the last visit.
    request.session["member_id"] = member.id
    return member


def current_member(request: Request, db: Session = Depends(get_db)) -> Member:
    return member_from_session(request, db)


def require_admin(member: Member = Depends(current_member)) -> Member:
    if not member.is_admin:
        raise HTTPException(status_code=403, detail="Admins only")
    return member


class JsonOnlyMiddleware:
    """Refuse state-changing API calls that aren't JSON (blocks cross-site form posts)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["method"] in MUTATING_METHODS
            and (scope["path"].startswith("/api/") or scope["path"] == "/auth/logout")
        ):
            headers = dict(scope.get("headers") or [])
            content_type = headers.get(b"content-type", b"").decode("latin-1").lower()
            if not content_type.startswith("application/json"):
                response = JSONResponse({"detail": "Use application/json"}, status_code=415)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _page(title: str, message: str, status_code: int) -> HTMLResponse:
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>body{{font:17px/1.5 system-ui,sans-serif;max-width:32rem;margin:15vh auto;padding:0 1.25rem}}
a{{display:inline-block;margin-top:1rem;padding:.6rem 1rem;border-radius:.5rem;background:#1a73e8;color:#fff;text-decoration:none}}</style>
</head><body><h1>{escape(title)}</h1><p>{message}</p>
<a href="/auth/login">Use a different Google account</a></body></html>"""
    return HTMLResponse(html, status_code=status_code)


@router.get("/auth/login")
async def login(request: Request):
    settings: Settings = request.app.state.settings
    return await request.app.state.oauth.google.authorize_redirect(
        request, f"{settings.base_url}/auth/callback"
    )


@router.get("/auth/callback")
async def callback(request: Request):
    try:
        token = await request.app.state.oauth.google.authorize_access_token(request)
    except OAuthError:
        return _page("Sign-in failed", "Something went wrong talking to Google. Try again.", 400)
    claims = token.get("userinfo") or {}

    def _sign_in() -> int | None:
        with request.app.state.session_factory.begin() as db:
            member = sign_in_from_google(db, claims)
            return member.id if member else None

    member_id = await run_in_threadpool(_sign_in)
    request.session.clear()
    if member_id is None:
        email = escape(str(claims.get("email") or "unknown"))
        return _page(
            "Not on the family list",
            f"This Google account ({email}) isn't on the family list. Ask an admin to add it.",
            403,
        )
    request.session["member_id"] = member_id
    return RedirectResponse("/", status_code=302)


@router.post("/auth/logout", status_code=204)
def logout(request: Request) -> Response:
    request.session.clear()
    return Response(status_code=204)


@router.get("/api/me", response_model=MemberOut)
def me(member: Member = Depends(current_member)) -> Member:
    return member

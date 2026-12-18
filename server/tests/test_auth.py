from sqlalchemy import select
from starlette.responses import RedirectResponse

from app.auth import display_name_from_claims
from app.models import Member


def test_api_requires_sign_in(client):
    assert client.get("/api/me").status_code == 401


def test_login_uses_base_url_redirect(client, app, monkeypatch):
    seen = {}

    async def fake(request, redirect_uri):
        seen["uri"] = redirect_uri
        return RedirectResponse("https://accounts.google.com/x")

    monkeypatch.setattr(app.state.oauth.google, "authorize_redirect", fake)
    client.get("/auth/login", follow_redirects=False)
    assert seen["uri"] == "https://testserver/auth/callback"


def test_allowed_member_signs_in(client, login):
    r = login(client, "Admin@Example.com", given_name="Vova", picture="https://p/x.jpg")
    assert r.status_code == 302 and r.headers["location"] == "/"
    me = client.get("/api/me").json()
    assert (me["email"], me["display_name"], me["avatar_url"]) == (
        "admin@example.com", "Vova", "https://p/x.jpg")
    assert me["last_login_at"] is not None


def test_session_cookie_flags(client, login):
    cookie = login(client, "admin@example.com").headers["set-cookie"].lower()
    assert all(f in cookie for f in (
        "todo_session=", "httponly", "samesite=lax", "secure", "max-age=2592000"))


def test_stranger_gets_friendly_403(client, login):
    r = login(client, "stranger@example.com")
    assert r.status_code == 403 and "stranger@example.com" in r.text and "family list" in r.text
    assert client.get("/api/me").status_code == 401


def test_refusal_page_uses_board_palette(client, login):
    r = login(client, "stranger@example.com")
    assert r.status_code == 403
    for colour in ("#f8f1e3", "#fbc54b", "#1f2a37"):
        assert colour in r.text
    assert "Use a different Google account" in r.text


def test_unverified_email_rejected(client, login):
    assert login(client, "admin@example.com", email_verified=False).status_code == 403


def test_inactive_member_rejected(client, login, add_member):
    add_member("kid@example.com", active=False)
    assert login(client, "kid@example.com").status_code == 403


def test_display_name_fallbacks():
    assert display_name_from_claims({"given_name": "Anna", "name": "Anna K", "email": "a@x.com"}) == "Anna"
    assert display_name_from_claims({"name": "Anna K", "email": "a@x.com"}) == "Anna K"
    assert display_name_from_claims({"email": "anna.k@x.com"}) == "anna.k"


def test_deactivation_signs_member_out(as_member, dbs):
    mom = as_member("mom@example.com")
    assert mom.get("/api/me").status_code == 200
    with dbs.begin() as s:
        s.scalars(select(Member).filter_by(email="mom@example.com")).one().active = False
    assert mom.get("/api/me").status_code == 401
    with dbs.begin() as s:
        s.scalars(select(Member).filter_by(email="mom@example.com")).one().active = True
    assert mom.get("/api/me").status_code == 401  # session was cleared


def test_logout(admin_client):
    assert admin_client.post("/auth/logout", json={}).status_code == 204
    assert admin_client.get("/api/me").status_code == 401


def test_mutations_require_json(admin_client):
    r = admin_client.post("/auth/logout", content="x", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415


def test_session_cookie_renewed_on_every_request(admin_client):
    cookie = admin_client.get("/api/me").headers.get("set-cookie", "").lower()
    assert "todo_session=" in cookie and "max-age=2592000" in cookie


def test_session_lasts_30_days_since_last_visit(client, login, monkeypatch):
    import time

    start = time.time()
    login(client, "admin@example.com")
    for day in range(1, 32):  # used every day for a month
        monkeypatch.setattr(time, "time", lambda d=day: start + d * 86400)
        assert client.get("/api/me").status_code == 200, f"signed out on day {day}"

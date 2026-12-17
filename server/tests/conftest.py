import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

BASE_URL = "https://testserver"
JSON_HEADERS = {"Content-Type": "application/json"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        google_client_id="cid",
        google_client_secret="secret",
        session_secret="s" * 40,
        base_url=BASE_URL,
        initial_admin_email="admin@example.com",
        database_path=tmp_path / "todo.db",
        backups_enabled=False,
        sse_heartbeat_seconds=0.05,
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app, base_url=BASE_URL, headers=JSON_HEADERS) as c:
        yield c


@pytest.fixture
def dbs(app, client):
    """Session factory of the running app. Use `with dbs.begin() as s:` and never
    call the app while the block is open (every transaction takes the write lock)."""
    return app.state.session_factory


# ---- sign-in helpers (Task 2) ----
from sqlalchemy import select  # noqa: E402

from app.models import Member  # noqa: E402


@pytest.fixture
def login(app, monkeypatch):
    """Simulate a completed Google sign-in for `email` on `client`."""

    def _login(client, email, **claims):
        userinfo = {"email": email, "email_verified": True, **claims}

        async def fake_authorize_access_token(request):
            return {"userinfo": userinfo}

        monkeypatch.setattr(
            app.state.oauth.google, "authorize_access_token", fake_authorize_access_token
        )
        return client.get("/auth/callback", follow_redirects=False)

    return _login


@pytest.fixture
def add_member(dbs):
    def _add(email, *, is_admin=False, active=True):
        email = email.strip().lower()
        with dbs.begin() as s:
            existing = s.scalars(select(Member).filter_by(email=email)).first()
            if existing:
                return existing.id
            member = Member(email=email, display_name=email.split("@")[0],
                            is_admin=is_admin, active=active)
            s.add(member)
            s.flush()
            return member.id

    return _add


@pytest.fixture
def new_client(app, client):
    def _new():
        return TestClient(app, base_url=BASE_URL, headers=JSON_HEADERS)

    return _new


@pytest.fixture
def as_member(add_member, new_client, login):
    def _as(email, *, is_admin=False):
        add_member(email, is_admin=is_admin)
        c = new_client()
        login(c, email)
        return c

    return _as


@pytest.fixture
def admin_client(client, login):
    login(client, "admin@example.com")
    return client

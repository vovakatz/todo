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

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import BASE_URL, JSON_HEADERS


@pytest.fixture
def static_client(settings, tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><div id=root></div>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    app = create_app(settings.model_copy(update={"static_dir": static}))
    with TestClient(app, base_url=BASE_URL, headers=JSON_HEADERS) as c:
        yield c


def test_spa_fallback(static_client):
    assert "<div id=root>" in static_client.get("/").text
    assert "<div id=root>" in static_client.get("/settings").text
    assert static_client.get("/assets/app.js").status_code == 200


def test_api_404_stays_json(static_client):
    r = static_client.get("/api/nope")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")

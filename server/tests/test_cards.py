from datetime import datetime

import pytest

from app.api.cards import CARD_DELETED, VERSION_CONFLICT
from app.models import Card, Member


def test_empty_board(admin_client):
    b = admin_client.get("/api/board").json()
    assert [c["name"] for c in b["columns"]] == ["Backlog", "In Progress", "Done"]
    assert [p["rank"] for p in b["priorities"]] == [1, 2, 3, 4]
    assert [m["email"] for m in b["members"]] == ["admin@example.com"] and b["cards"] == []


def test_board_requires_sign_in(client):
    assert client.get("/api/board").status_code == 401


def test_create_card_defaults(admin_client, make_card, prios):
    c = make_card(admin_client, "  Fix garage door ")
    me = admin_client.get("/api/me").json()
    assert (c["title"], c["version"], c["priority_id"], c["assignee_id"], c["created_by_id"]) == \
           ("Fix garage door", 1, prios["Normal"], None, me["id"])
    assert datetime.fromisoformat(c["created_at"]).tzinfo is not None


@pytest.mark.parametrize("bad", [
    {"title": ""}, {"title": "a" * 201}, {"title": "a\nb"},
    {"title": "ok", "description": "x" * 5001}, {"title": "ok", "column_id": 999}])
def test_create_validation(admin_client, cols, bad):
    assert admin_client.post("/api/cards", json={"column_id": cols["Backlog"], **bad}).status_code == 422


def test_create_rejects_inactive_assignee(admin_client, add_member, cols):
    kid = add_member("kid@example.com", active=False)
    r = admin_client.post("/api/cards", json={"title": "x", "column_id": cols["Backlog"], "assignee_id": kid})
    assert r.status_code == 422


def test_new_cards_go_to_bottom_of_their_group(admin_client, make_card, titles):
    make_card(admin_client, "A")
    make_card(admin_client, "B")
    make_card(admin_client, "U", priority="Urgent")
    assert titles(admin_client) == ["U", "A", "B"]


def test_edit_bumps_version(admin_client, make_card):
    c = make_card(admin_client, "Old")
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "New"})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert admin_client.get(f"/api/cards/{c['id']}").json()["title"] == "New"


def test_second_save_from_same_version_is_refused(admin_client, as_member, make_card):
    c = make_card(admin_client, "Shared")
    mom = as_member("mom@example.com")
    assert admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "Mine"}).status_code == 200
    r = mom.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "Hers"})
    assert r.status_code == 409 and r.json()["detail"] == VERSION_CONFLICT
    assert mom.get(f"/api/cards/{c['id']}").json()["title"] == "Mine"


def test_null_clears_optional_fields_only(admin_client, make_card):
    c = make_card(admin_client, "x", description="d", deadline="2026-12-20")
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "description": None, "deadline": None})
    assert (r.json()["description"], r.json()["deadline"]) == (None, None)
    assert admin_client.patch(f"/api/cards/{c['id']}", json={"version": 2, "title": None}).status_code == 422


def test_priority_change_goes_to_bottom_of_new_group(admin_client, make_card, titles, prios):
    make_card(admin_client, "H1", priority="High")
    make_card(admin_client, "H2", priority="High")
    n1 = make_card(admin_client, "N1")
    admin_client.patch(f"/api/cards/{n1['id']}", json={"version": 1, "priority_id": prios["High"]})
    assert titles(admin_client) == ["H1", "H2", "N1"]


def test_column_change_goes_to_bottom_of_group(admin_client, make_card, titles, cols):
    make_card(admin_client, "X", column="In Progress")
    c = make_card(admin_client, "C")
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "column_id": cols["In Progress"]})
    assert r.json()["version"] == 2 and titles(admin_client, "In Progress") == ["X", "C"]


def test_editing_card_of_removed_assignee(admin_client, add_member, make_card, dbs):  # Review Focus 1
    mom = add_member("mom@example.com")
    c = make_card(admin_client, "x", assignee_id=mom)
    with dbs.begin() as s:
        s.get(Member, mom).active = False
    r = admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "y"})
    assert r.status_code == 200 and r.json()["assignee_id"] == mom
    members = admin_client.get("/api/board").json()["members"]
    assert any(m["id"] == mom and m["active"] is False for m in members)


def test_soft_delete(admin_client, make_card, dbs):
    c = make_card(admin_client, "Gone")
    me = admin_client.get("/api/me").json()
    assert admin_client.delete(f"/api/cards/{c['id']}?version=1").status_code == 204
    with dbs.begin() as s:
        row = s.get(Card, c["id"])
        assert row.deleted_at is not None and row.deleted_by_id == me["id"] and row.version == 2
    assert admin_client.get("/api/board").json()["cards"] == []
    for r in (admin_client.get(f"/api/cards/{c['id']}"),
              admin_client.patch(f"/api/cards/{c['id']}", json={"version": 2, "title": "z"})):
        assert r.status_code == 404 and r.json()["detail"] == CARD_DELETED


def test_stale_delete_refused(admin_client, make_card):
    c = make_card(admin_client, "x")
    admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "y"})
    assert admin_client.delete(f"/api/cards/{c['id']}?version=1").status_code == 409
    assert len(admin_client.get("/api/board").json()["cards"]) == 1


def test_mutations_notify(admin_client, app, make_card, monkeypatch):
    calls = []
    monkeypatch.setattr(app.state.broadcaster, "publish", lambda *a: calls.append(1))
    c = make_card(admin_client, "x")
    admin_client.patch(f"/api/cards/{c['id']}", json={"version": 1, "title": "y"})
    admin_client.delete(f"/api/cards/{c['id']}?version=2")
    assert len(calls) == 3

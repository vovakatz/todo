import pytest
from sqlalchemy import select

from app.api.cards import CARD_DELETED, VERSION_CONFLICT
from app.models import Card


@pytest.fixture
def backlog(admin_client, make_card):
    spec = [("U1", "Urgent"), ("H1", "High"), ("H2", "High"),
            ("N1", "Normal"), ("N2", "Normal"), ("N3", "Normal"), ("L1", "Low")]
    return {title: make_card(admin_client, title, priority=prio) for title, prio in spec}


def move(client, card, column_id, before=None):
    version = client.get(f"/api/cards/{card['id']}").json()["version"]
    return client.post(f"/api/cards/{card['id']}/move",
                       json={"version": version, "column_id": column_id, "before_card_id": before})


def test_reorder_within_group_bumps_only_moved_card(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N3"], cols["Backlog"], before=backlog["N1"]["id"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N3", "N1", "N2", "L1"]
    versions = {c["title"]: c["version"] for c in admin_client.get("/api/board").json()["cards"]}
    assert (versions["N3"], versions["N1"], versions["N2"]) == (2, 1, 1)


def test_no_before_means_bottom_of_group(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N1"], cols["Backlog"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N2", "N3", "N1", "L1"]


def test_drop_among_higher_priority_snaps_to_top_of_group(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N3"], cols["Backlog"], before=backlog["H1"]["id"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N3", "N1", "N2", "L1"]


def test_drop_among_lower_priority_snaps_to_bottom_of_group(admin_client, backlog, titles, cols):
    move(admin_client, backlog["N1"], cols["Backlog"], before=backlog["L1"]["id"])
    assert titles(admin_client) == ["U1", "H1", "H2", "N2", "N3", "N1", "L1"]


def test_move_to_other_column_keeps_priority(admin_client, backlog, titles, cols, prios):
    r = move(admin_client, backlog["H1"], cols["In Progress"])
    assert r.json()["priority_id"] == prios["High"] and titles(admin_client, "In Progress") == ["H1"]
    assert "H1" not in titles(admin_client)


def test_move_into_empty_column(admin_client, backlog, titles, cols):  # Review Focus 3
    assert move(admin_client, backlog["N1"], cols["Done"]).status_code == 200
    assert titles(admin_client, "Done") == ["N1"]


def test_move_into_column_without_its_group(admin_client, backlog, make_card, titles, cols):  # Review Focus 3
    lx = make_card(admin_client, "LX", column="In Progress", priority="Low")
    move(admin_client, backlog["U1"], cols["In Progress"], before=lx["id"])
    assert titles(admin_client, "In Progress") == ["U1", "LX"]


def test_stale_move_refused(admin_client, backlog, titles, cols):
    n1 = backlog["N1"]
    admin_client.patch(f"/api/cards/{n1['id']}", json={"version": 1, "title": "N1"})
    r = admin_client.post(f"/api/cards/{n1['id']}/move", json={"version": 1, "column_id": cols["Done"]})
    assert r.status_code == 409 and r.json()["detail"] == VERSION_CONFLICT
    assert titles(admin_client, "Done") == []


def test_bad_before_card(admin_client, backlog, make_card, cols):
    other = make_card(admin_client, "O", column="Done")
    n1 = backlog["N1"]
    for before in (other["id"], n1["id"]):
        r = admin_client.post(f"/api/cards/{n1['id']}/move",
                              json={"version": 1, "column_id": cols["Backlog"], "before_card_id": before})
        assert r.status_code == 422


def test_deleted_cards_are_ignored(admin_client, backlog, cols, dbs):
    admin_client.delete(f"/api/cards/{backlog['N2']['id']}?version=1")
    move(admin_client, backlog["N3"], cols["Backlog"], before=backlog["N1"]["id"])
    with dbs.begin() as s:
        live = list(s.scalars(select(Card).where(
            Card.deleted_at.is_(None), Card.priority_id == backlog["N1"]["priority_id"]
        ).order_by(Card.position)))
        assert [c.title for c in live] == ["N3", "N1"] and [c.position for c in live] == [0, 1]


def test_moving_deleted_card_is_404(admin_client, backlog, cols):
    admin_client.delete(f"/api/cards/{backlog['N1']['id']}?version=1")
    r = admin_client.post(f"/api/cards/{backlog['N1']['id']}/move",
                          json={"version": 2, "column_id": cols["Done"]})
    assert r.status_code == 404 and r.json()["detail"] == CARD_DELETED

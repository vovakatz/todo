import pytest

from app.models import Card


def test_columns_are_admin_only(as_member, cols):
    mom = as_member("mom@example.com")
    b = cols["Backlog"]
    assert mom.post("/api/columns", json={"name": "X"}).status_code == 403
    assert mom.patch(f"/api/columns/{b}", json={"name": "X"}).status_code == 403
    assert mom.post(f"/api/columns/{b}/move", json={"direction": "right"}).status_code == 403
    assert mom.delete(f"/api/columns/{b}").status_code == 403


def test_add_rename_and_done_flag(admin_client):
    c = admin_client.post("/api/columns", json={"name": " Waiting "}).json()
    assert (c["name"], c["position"], c["counts_as_done"]) == ("Waiting", 3, False)
    c = admin_client.patch(f"/api/columns/{c['id']}", json={"name": "On hold", "counts_as_done": True}).json()
    assert (c["name"], c["counts_as_done"]) == ("On hold", True)


@pytest.mark.parametrize("name", ["", "   ", "x" * 51])
def test_column_name_validation(admin_client, name):
    assert admin_client.post("/api/columns", json={"name": name}).status_code == 422


def test_move_left_right_and_edges(admin_client, cols):
    def names(r):
        return [c["name"] for c in r.json()]

    assert names(admin_client.post(f"/api/columns/{cols['Done']}/move", json={"direction": "left"})) == \
        ["Backlog", "Done", "In Progress"]
    assert names(admin_client.post(f"/api/columns/{cols['Backlog']}/move", json={"direction": "left"})) == \
        ["Backlog", "Done", "In Progress"]


def test_remove_empty_column(admin_client, cols):
    assert admin_client.delete(f"/api/columns/{cols['In Progress']}").status_code == 204
    assert [(c["name"], c["position"]) for c in admin_client.get("/api/board").json()["columns"]] == \
        [("Backlog", 0), ("Done", 1)]


def test_remove_needs_destination_when_cards_visible(admin_client, make_card, cols):
    make_card(admin_client, "x")
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}").status_code == 422
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}?move_cards_to={cols['Backlog']}").status_code == 422


def test_remove_moves_cards_to_bottom_of_groups(admin_client, make_card, titles, cols):
    make_card(admin_client, "N1")
    make_card(admin_client, "N2")
    make_card(admin_client, "U1", priority="Urgent")
    make_card(admin_client, "NX", column="In Progress")
    admin_client.delete(f"/api/columns/{cols['Backlog']}?move_cards_to={cols['In Progress']}")
    assert titles(admin_client, "In Progress") == ["U1", "NX", "N1", "N2"]
    v = {c["title"]: c["version"] for c in admin_client.get("/api/board").json()["cards"]}
    assert (v["N1"], v["U1"], v["NX"]) == (2, 2, 1)


def test_remove_moves_soft_deleted_cards_too(admin_client, make_card, cols, dbs):
    gone = make_card(admin_client, "gone")
    admin_client.delete(f"/api/cards/{gone['id']}?version=1")
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}?move_cards_to={cols['Done']}").status_code == 204
    with dbs.begin() as s:
        row = s.get(Card, gone["id"])
        assert row.column_id == cols["Done"] and row.deleted_at is not None


def test_cannot_remove_last_column(admin_client, cols):
    admin_client.delete(f"/api/columns/{cols['In Progress']}")
    admin_client.delete(f"/api/columns/{cols['Done']}")
    assert admin_client.delete(f"/api/columns/{cols['Backlog']}").status_code == 400


def _colours(client):
    return {c["id"]: c["color"] for c in client.get("/api/board").json()["columns"]}


def test_new_columns_get_unused_colours(admin_client):
    first = admin_client.post("/api/columns", json={"name": "Waiting"}).json()
    second = admin_client.post("/api/columns", json={"name": "Shopping"}).json()
    assert (first["color"], second["color"]) == ("#a9cff0", "#f2b8d4")


def test_move_and_rename_keep_colours(admin_client, cols):
    before = _colours(admin_client)
    admin_client.post(f"/api/columns/{cols['Done']}/move", json={"direction": "left"})
    admin_client.post(f"/api/columns/{cols['Backlog']}/move", json={"direction": "left"})
    admin_client.post(f"/api/columns/{cols['In Progress']}/move", json={"direction": "right"})
    admin_client.patch(f"/api/columns/{cols['Backlog']}", json={"name": "Ideas"})
    assert _colours(admin_client) == before


def test_new_column_reuses_a_removed_columns_colour(admin_client, cols):
    assert admin_client.delete(f"/api/columns/{cols['In Progress']}").status_code == 204
    assert admin_client.post("/api/columns", json={"name": "Waiting"}).json()["color"] == "#c9b8ef"


def test_sixth_column_avoids_the_last_column_by_position(admin_client, cols):
    admin_client.post("/api/columns", json={"name": "A"})
    admin_client.post("/api/columns", json={"name": "B"})
    for _ in range(4):
        admin_client.post(f"/api/columns/{cols['Backlog']}/move", json={"direction": "right"})
    assert admin_client.post("/api/columns", json={"name": "C"}).json()["color"] == "#c9b8ef"


def test_color_cannot_be_set_through_the_api(admin_client, cols):
    created = admin_client.post("/api/columns", json={"name": "X", "color": "#000000"}).json()
    assert created["color"] == "#a9cff0"
    patched = admin_client.patch(f"/api/columns/{created['id']}", json={"color": "#000000"}).json()
    assert patched["color"] == "#a9cff0"

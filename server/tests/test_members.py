def test_members_are_admin_only(as_member):
    mom = as_member("mom@example.com")
    assert mom.get("/api/members").status_code == 403
    assert mom.post("/api/members", json={"email": "x@example.com"}).status_code == 403


def test_add_member_normalizes(admin_client):
    r = admin_client.post("/api/members", json={"email": " Mom@Example.COM "})
    assert r.status_code == 201
    assert (r.json()["email"], r.json()["display_name"], r.json()["is_admin"]) == \
        ("mom@example.com", "mom", False)


def test_add_duplicate_and_invalid(admin_client):
    admin_client.post("/api/members", json={"email": "mom@example.com"})
    assert admin_client.post("/api/members", json={"email": "MOM@example.com"}).status_code == 409
    assert admin_client.post("/api/members", json={"email": "not-an-email"}).status_code == 422


def test_remove_signs_out_and_keeps_cards(admin_client, as_member, make_card):
    mom = as_member("mom@example.com")
    make_card(mom, "Mom's card")
    mom_id = mom.get("/api/me").json()["id"]
    assert admin_client.delete(f"/api/members/{mom_id}").status_code == 204
    assert mom.get("/api/me").status_code == 401
    assert [c["title"] for c in admin_client.get("/api/board").json()["cards"]] == ["Mom's card"]
    assert mom_id not in [m["id"] for m in admin_client.get("/api/members").json()]


def test_readd_reactivates_same_row(admin_client, add_member):
    kid = add_member("kid@example.com", active=False)
    r = admin_client.post("/api/members", json={"email": "kid@example.com"})
    assert (r.json()["id"], r.json()["active"]) == (kid, True)


def test_last_admin_guards(admin_client, add_member):
    me = admin_client.get("/api/me").json()["id"]
    assert admin_client.patch(f"/api/members/{me}", json={"is_admin": False}).status_code == 400
    assert admin_client.delete(f"/api/members/{me}").status_code == 400
    dad = add_member("dad@example.com")
    assert admin_client.patch(f"/api/members/{dad}", json={"is_admin": True}).json()["is_admin"] is True
    assert admin_client.patch(f"/api/members/{me}", json={"is_admin": False}).status_code == 200

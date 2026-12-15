import pytest

from app import create_app


@pytest.fixture()
def client():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://"})
    return app.test_client()


def register(client, name, email=None):
    r = client.post(
        "/api/register",
        json={"username": name, "email": email or f"{name}@x.com", "password": "secret123"},
    )
    assert r.status_code == 201, r.get_json()
    return {"Authorization": "Bearer " + r.get_json()["token"]}


def make_poll(client, h):
    r = client.post("/api/polls", json={"question": "Best tool?", "options": ["Docker", "Jenkins"]}, headers=h)
    assert r.status_code == 201
    return r.get_json()


def test_health(client):
    assert client.get("/api/health").get_json()["status"] == "ok"


def test_register_login_and_duplicates(client):
    register(client, "alice")
    dup = client.post("/api/register", json={"username": "alice", "email": "alice@x.com", "password": "secret123"})
    assert dup.status_code == 409
    ok = client.post("/api/login", json={"email": "alice@x.com", "password": "secret123"})
    assert ok.status_code == 200
    bad = client.post("/api/login", json={"email": "alice@x.com", "password": "wrong"})
    assert bad.status_code == 401


def test_requires_auth(client):
    assert client.get("/api/polls").status_code == 401


def test_poll_validation(client):
    h = register(client, "alice")
    assert client.post("/api/polls", json={"question": "Q", "options": ["only"]}, headers=h).status_code == 400
    assert client.post("/api/polls", json={"question": "Q", "options": ["a", "A"]}, headers=h).status_code == 400


def test_vote_and_results(client):
    h = register(client, "alice")
    poll = make_poll(client, h)
    opt = poll["results"]["options"][0]["id"]
    r = client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt}, headers=h)
    assert r.status_code == 201
    res = r.get_json()
    assert res["total_votes"] == 1 and res["options"][0]["percent"] == 100.0
    assert client.get(f"/api/polls/{poll['id']}", headers=h).get_json()["my_vote"] == opt


def test_duplicate_vote_blocked(client):
    h = register(client, "alice")
    poll = make_poll(client, h)
    opt = poll["results"]["options"][0]["id"]
    assert client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt}, headers=h).status_code == 201
    again = client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt}, headers=h)
    assert again.status_code == 409


def test_invalid_option(client):
    h = register(client, "alice")
    poll = make_poll(client, h)
    r = client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": 9999}, headers=h)
    assert r.status_code == 400


def test_admin_only_actions(client):
    admin = register(client, "admin")  # first user = admin
    user = register(client, "bob")
    poll = make_poll(client, admin)
    assert client.get("/api/admin/stats", headers=user).status_code == 403
    stats = client.get("/api/admin/stats", headers=admin).get_json()
    assert stats["users"] == 2 and stats["polls"] == 1
    assert client.post(f"/api/polls/{poll['id']}/close", headers=user).status_code == 403
    assert client.post(f"/api/polls/{poll['id']}/close", headers=admin).status_code == 200
    opt = poll["results"]["options"][0]["id"]
    assert client.post(f"/api/polls/{poll['id']}/vote", json={"option_id": opt}, headers=user).status_code == 400
    assert client.delete(f"/api/polls/{poll['id']}", headers=admin).status_code == 200

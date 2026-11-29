import pytest
from fastapi.testclient import TestClient

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "a.db"))
    from app.main import app
    with TestClient(app) as c:
        yield c

def test_register_login_me(client):
    r = client.post("/auth/register", json={"name": "Ravi", "email": "Ravi@x.com", "password": "secret1"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "citizen"
    assert client.post("/auth/register", json={"name": "R", "email": "ravi@x.com", "password": "secret1"}).status_code == 409
    t = client.post("/auth/login", json={"email": "ravi@x.com", "password": "secret1"}).json()["token"]
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {t}"}).json()["email"] == "ravi@x.com"
    assert client.post("/auth/login", json={"email": "ravi@x.com", "password": "bad"}).status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer x.y"}).status_code == 401

def test_demo_admin(client):
    u = client.post("/auth/login", json={"email": "admin@dropfix.demo", "password": "admin123"}).json()["user"]
    assert u["role"] == "admin"

def test_validation(client):
    assert client.post("/auth/register", json={"name": "a", "email": "bad", "password": "secret1"}).status_code == 422
    assert client.post("/auth/register", json={"name": "a", "email": "a@b.co", "password": "123"}).status_code == 422


def test_auth_enforced_on_status_and_verify(client):
    cid = client.post("/complaints", json={
        "category": "leaking_pipe", "description": "Pipe leak", "language": "en",
        "lat": 13.08, "lng": 80.27, "urgency": "high",
    }).json()["id"]
    cit_tok = client.post("/auth/login", json={"email": "citizen@dropfix.demo", "password": "citizen123"}).json()["token"]
    adm_tok = client.post("/auth/login", json={"email": "admin@dropfix.demo", "password": "admin123"}).json()["token"]

    assert client.patch(f"/complaints/{cid}/status", json={"status": "resolved"}).status_code == 401
    assert client.patch(f"/complaints/{cid}/status", json={"status": "resolved"}, headers={"Authorization": f"Bearer {cit_tok}"}).status_code == 403
    assert client.patch(f"/complaints/{cid}/status", json={"status": "resolved"}, headers={"Authorization": f"Bearer {adm_tok}"}).status_code == 200

    assert client.post(f"/complaints/{cid}/verify", json={"vote": "confirm"}).status_code == 401
    assert client.post(f"/complaints/{cid}/verify", json={"vote": "confirm"}, headers={"Authorization": f"Bearer {cit_tok}"}).status_code == 200

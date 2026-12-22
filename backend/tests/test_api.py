import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import auth, db, main

app = main.app
PASSWORD = "password123"
EVENT = {"title": "Meetup", "description": "Talks and networking", "category": "Tech",
         "venue": "iHub", "city": "Nairobi", "starts_at": "2027-02-12T18:00:00",
         "ends_at": "2027-02-12T21:00:00", "price": 500, "capacity": 2}


def fake_firebase():
    def verify(token):
        if token == "bad":
            raise ValueError("bad token")
        return {"email": "social@x.com", "email_verified": token == "ok"}
    return verify


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    def test_db():
        with Session(engine) as session:
            yield session

    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@x.com")
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    app.dependency_overrides[db.get_db] = test_db
    app.dependency_overrides[auth.firebase_verifier] = fake_firebase
    with TestClient(app) as test_client:  # creates tables and the admin
        yield test_client
    app.dependency_overrides.clear()


def header(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def signup(client, email, role="user"):
    return client.post("/auth/register", json={"email": email, "password": PASSWORD, "role": role})


def login(client, email, **extra):
    return client.post("/auth/login", json={"email": email, "password": PASSWORD, **extra})


def test_auth(client):
    first = signup(client, "a@x.com")
    assert signup(client, "a@x.com").status_code == 409
    assert login(client, "a@x.com", role="user").status_code == 200
    assert login(client, "a@x.com", role="organizer").status_code == 403
    assert login(client, "a@x.com", password="wrongpass1").status_code == 401
    assert client.get("/me", headers=header(first)).json()["role"] == "user"
    token = first.json()["refresh_token"]
    assert client.post("/auth/refresh", json={"token": token}).status_code == 200
    assert client.get("/me").status_code == 401


def test_social_auth(client):
    def social(token):
        return client.post("/auth/firebase", json={"token": token, "role": "organizer"})
    assert social("bad").status_code == 401
    assert social("unverified").status_code == 401
    me = client.get("/me", headers=header(social("ok"))).json()
    assert (me["role"], me["approved"]) == ("organizer", False)


def test_roles_events_and_tickets(client):
    admin = header(login(client, "admin@x.com", role="user"))
    org = header(signup(client, "org@x.com", "organizer"))
    other = header(signup(client, "other@x.com", "organizer"))
    a, b, c = (header(signup(client, f"{n}@x.com")) for n in "abc")

    assert client.post("/events", json=EVENT, headers=org).status_code == 403
    assert client.get("/admin/organizers", headers=a).status_code == 403
    pending = client.get("/admin/organizers", headers=admin).json()
    for user in pending:
        assert client.post(f"/admin/organizers/{user['id']}/approve", headers=admin).status_code == 200
    assert client.post("/admin/organizers/999/approve", headers=admin).status_code == 404

    assert client.post("/events", json=EVENT, headers=org).status_code == 201
    bad_times = {**EVENT, "ends_at": EVENT["starts_at"]}
    assert client.post("/events", json=bad_times, headers=org).status_code == 422
    assert client.get("/events/1").json()["remaining"] == 2
    assert client.get("/events/9").status_code == 404
    assert client.put("/events/1", json=EVENT, headers=other).status_code == 403
    assert client.put("/events/1", json=EVENT, headers=org).status_code == 200

    assert client.post("/events/1/tickets", headers=org).status_code == 403
    ticket = client.post("/events/1/tickets", headers=a).json()
    assert ticket["price_paid"] == 500
    assert client.post("/events/1/tickets", headers=a).status_code == 409
    assert client.post("/events/1/tickets", headers=b).status_code == 201
    assert client.post("/events/1/tickets", headers=c).status_code == 409
    assert len(client.get("/tickets", headers=a).json()) == 1

    smaller = {**EVENT, "capacity": 1}
    assert client.put("/events/1", json=smaller, headers=org).status_code == 409
    assert client.delete("/events/1", headers=org).status_code == 409
    url = f"/tickets/{ticket['code']}"
    assert client.delete(url, headers=b).status_code == 404
    assert client.delete(url, headers=a).status_code == 204
    assert client.get("/events/1").json()["remaining"] == 1

    client.post("/events", json=EVENT, headers=org)
    assert client.delete("/events/2", headers=org).status_code == 204

    rejected = pending[1]["id"]
    response = client.post(f"/admin/organizers/{rejected}/reject", headers=admin)
    assert response.json()["role"] == "user"


def test_firebase_verifier(monkeypatch):
    verify = auth.firebase_verifier()
    monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
    with pytest.raises(ValueError):
        verify("token")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo")
    claims = {"iss": "https://securetoken.google.com/demo"}
    monkeypatch.setattr(auth.id_token, "verify_firebase_token", lambda *args, **kwargs: claims)
    assert verify("token") == claims
    claims["iss"] = "someone-else"
    with pytest.raises(ValueError):
        verify("token")
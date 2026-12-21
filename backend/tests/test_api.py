import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import auth as auth_module
from app.auth import firebase_verifier
from app.db import Base, get_db
from app.main import app

EVENT = {"title": "Meetup", "venue": "iHub",
         "starts_at": "2027-02-12T18:00:00", "capacity": 2}


def fake_firebase():
    def verify(token):
        if token == "bad":
            raise ValueError("bad token")
        return {"email": "a@x.com", "email_verified": token == "ok"}
    return verify


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[firebase_verifier] = fake_firebase
    yield TestClient(app)
    app.dependency_overrides.clear()


def signup(client, email):
    body = {"email": email, "password": "password123"}
    return client.post("/auth/register", json=body).json()


def header(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_email_auth(client):
    tokens = signup(client, "a@x.com")
    body = {"email": "a@x.com", "password": "password123"}
    assert client.post("/auth/register", json=body).status_code == 409
    assert client.post("/auth/login", json=body).status_code == 200
    wrong = {**body, "password": "wrongpass1"}
    assert client.post("/auth/login", json=wrong).status_code == 401
    refresh = {"token": tokens["refresh_token"]}
    assert client.post("/auth/refresh", json=refresh).status_code == 200
    access = {"token": tokens["access_token"]}
    assert client.post("/auth/refresh", json=access).status_code == 401
    assert client.get("/tickets").status_code == 401


def test_social_auth(client):
    signup(client, "a@x.com")
    assert client.post("/auth/firebase", json={"token": "bad"}).status_code == 401
    assert client.post("/auth/firebase", json={"token": "unverified"}).status_code == 401
    assert client.post("/auth/firebase", json={"token": "ok"}).status_code == 200
    body = {"email": "a@x.com", "password": "password123"}
    assert client.post("/auth/login", json=body).status_code == 401  # password removed


def test_events_and_tickets(client):
    a = header(signup(client, "a@x.com"))
    b = header(signup(client, "b@x.com"))
    c = header(signup(client, "c@x.com"))

    assert client.post("/events", json=EVENT, headers=a).status_code == 201
    assert client.put("/events/1", json=EVENT, headers=b).status_code == 403
    assert client.put("/events/1", json=EVENT, headers=a).status_code == 200

    assert client.post("/events/1/tickets", headers=b).status_code == 201
    assert client.post("/events/1/tickets", headers=b).status_code == 409  # duplicate
    assert client.get("/events").json()[0]["sold"] == 1
    assert client.post("/events/1/tickets", headers=a).status_code == 201
    assert client.post("/events/1/tickets", headers=c).status_code == 409  # sold out
    assert client.post("/events/9/tickets", headers=c).status_code == 404

    assert len(client.get("/tickets", headers=b).json()) == 1
    smaller = {**EVENT, "capacity": 1}
    assert client.put("/events/1", json=smaller, headers=a).status_code == 409
    assert client.delete("/events/1", headers=a).status_code == 409

    assert client.post("/events", json=EVENT, headers=a).status_code == 201
    assert client.delete("/events/2", headers=a).status_code == 204
    assert client.delete("/events/2", headers=a).status_code == 404


def test_firebase_verifier(monkeypatch):
    verify = firebase_verifier()
    monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
    with pytest.raises(ValueError):
        verify("token")

    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo")
    claims = {"iss": "https://securetoken.google.com/demo"}
    monkeypatch.setattr(auth_module.id_token, "verify_firebase_token",
                        lambda *args, **kwargs: claims)
    assert verify("token") == claims
    claims["iss"] = "someone-else"
    with pytest.raises(ValueError):
        verify("token")
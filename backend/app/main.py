import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pwdlib import PasswordHash
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import current_user, firebase_verifier, read_token, tokens
from .db import Base, Event, Ticket, User, engine, get_db

hasher = PasswordHash.recommended()


# ---------- Schemas ----------
class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class Token(BaseModel):
    token: str


class Tokens(BaseModel):
    access_token: str
    refresh_token: str


class EventIn(BaseModel):
    title: str = Field(min_length=3, examples=["Nairobi Tech Meetup"])
    venue: str = Field(min_length=2, examples=["iHub"])
    starts_at: datetime = Field(examples=["2027-02-12T18:00:00"])
    capacity: int = Field(gt=0, examples=[100])


class EventOut(EventIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    owner_id: int
    sold: int


class TicketOut(BaseModel):
    code: str
    event: EventOut


class Error(BaseModel):
    detail: str


def errors(*codes):
    """Show error responses in the API docs."""
    return {code: {"model": Error} for code in codes}


# ---------- App ----------
@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="EventHub API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Auth ----------
@app.post("/auth/register", response_model=Tokens, status_code=201,
          tags=["auth"], summary="Create an account", responses=errors(409))
def register(body: Credentials, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Email already registered")
    return tokens(user.id)


@app.post("/auth/login", response_model=Tokens, tags=["auth"],
          summary="Sign in with email", responses=errors(401))
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.password_hash or not hasher.verify(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return tokens(user.id)


@app.post("/auth/firebase", response_model=Tokens, tags=["auth"],
          summary="Sign in with Firebase", responses=errors(401))
def firebase_login(body: Token, db: Session = Depends(get_db),
                   verify=Depends(firebase_verifier)):
    try:
        info = verify(body.token)
    except ValueError:
        raise HTTPException(401, "Social sign-in failed")
    if not info.get("email_verified"):
        raise HTTPException(401, "Email is not verified")
    email = info["email"].lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email)
        db.add(user)
    user.password_hash = None  # blocks anyone who pre-registered this email
    db.commit()
    return tokens(user.id)


@app.post("/auth/refresh", response_model=Tokens, tags=["auth"],
          summary="Renew tokens", responses=errors(401))
def refresh(body: Token, db: Session = Depends(get_db)):
    return tokens(read_token(body.token, "refresh", db).id)


# ---------- Events ----------
def owned(event_id: int, user: User = Depends(current_user),
          db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(404, "Event not found")
    if event.owner_id != user.id:
        raise HTTPException(403, "Only the organiser can do this")
    return event


@app.get("/events", response_model=list[EventOut], tags=["events"], summary="List events")
def list_events(db: Session = Depends(get_db)):
    return db.scalars(select(Event).order_by(Event.starts_at)).all()


@app.post("/events", response_model=EventOut, status_code=201, tags=["events"],
          summary="Create an event", responses=errors(401))
def create_event(body: EventIn, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    event = Event(**body.model_dump(), owner_id=user.id)
    db.add(event)
    db.commit()
    return event


@app.put("/events/{event_id}", response_model=EventOut, tags=["events"],
         summary="Update your event", responses=errors(401, 403, 404, 409))
def update_event(body: EventIn, event: Event = Depends(owned),
                 db: Session = Depends(get_db)):
    if body.capacity < event.sold:
        raise HTTPException(409, "Capacity is below tickets already sold")
    for key, value in body.model_dump().items():
        setattr(event, key, value)
    db.commit()
    return event


@app.delete("/events/{event_id}", status_code=204, tags=["events"],
            summary="Delete an unsold event", responses=errors(401, 403, 404, 409))
def delete_event(event: Event = Depends(owned), db: Session = Depends(get_db)):
    if event.sold:
        raise HTTPException(409, "Tickets have been issued")
    db.delete(event)
    db.commit()


# ---------- Tickets ----------
@app.post("/events/{event_id}/tickets", response_model=TicketOut, status_code=201,
          tags=["tickets"], summary="Reserve a ticket", responses=errors(401, 404, 409))
def reserve(event_id: int, user: User = Depends(current_user),
            db: Session = Depends(get_db)):
    if not db.get(Event, event_id):
        raise HTTPException(404, "Event not found")
    # a single conditional update prevents overselling
    result = db.execute(
        update(Event)
        .where(Event.id == event_id, Event.sold < Event.capacity)
        .values(sold=Event.sold + 1)
    )
    if not result.rowcount:
        raise HTTPException(409, "Sold out")
    ticket = Ticket(user_id=user.id, event_id=event_id, code=secrets.token_hex(6))
    db.add(ticket)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already have a ticket")
    return {"code": ticket.code, "event": db.get(Event, event_id)}


@app.get("/tickets", response_model=list[TicketOut], tags=["tickets"],
         summary="List my tickets", responses=errors(401))
def my_tickets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Ticket, Event).join(Event).where(Ticket.user_id == user.id))
    return [{"code": ticket.code, "event": event} for ticket, event in rows]
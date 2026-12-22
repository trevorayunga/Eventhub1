import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pwdlib import PasswordHash
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import current_user, firebase_verifier, read_token, tokens
from .db import Base, Event, Ticket, User, engine, get_db

hasher = PasswordHash.recommended()
Role = Literal["user", "organizer"]
class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

class Register(Credentials):
    role: Role = "user"

class Login(Credentials):
    role: Role | None = None

class Token(BaseModel):
    token: str

class SocialLogin(Token):
    role: Role = "user"

class Tokens(BaseModel):
    access_token: str
    refresh_token: str

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    role: str
    approved: bool

class EventIn(BaseModel):
    title: str = Field(min_length=3, examples=["Nairobi Tech Meetup"])
    description: str = Field(min_length=10, examples=["Talks and networking"])
    category: str = Field(examples=["Tech"])
    venue: str = Field(examples=["iHub"])
    city: str = Field(examples=["Nairobi"])
    starts_at: datetime = Field(examples=["2027-02-12T18:00:00"])
    ends_at: datetime = Field(examples=["2027-02-12T21:00:00"])
    price: int = Field(ge=0, examples=[500])
    capacity: int = Field(gt=0, examples=[100])
    image_url: str = ""

    @model_validator(mode="after")
    def check_times(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self

class EventOut(EventIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    owner_id: int
    sold: int
    remaining: int

class TicketOut(BaseModel):
    code: str
    price_paid: int
    event: EventOut


class Error(BaseModel):
    detail: str


def errors(*codes):

    return {code: {"model": Error} for code in codes}


def seed_admin():
    """The admin comes from environment variables, never from sign-up."""
    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if not email or not password:
        return
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if not user:
            user = User(email=email.lower())
            db.add(user)
        user.password_hash = hasher.hash(password)
        user.role, user.approved = "admin", True
        db.commit()


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    seed_admin()
    yield


app = FastAPI(title="EventHub API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.get("/health", tags=["system"])
def health():
    """Answers without touching the database, for uptime checks."""
    return {"status": "ok"}


def require(role: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role != role:
            raise HTTPException(403, f"Only an {role} can do this" if role != "user" else "Only a user can do this")
        if not user.approved:
            raise HTTPException(403, "Your account is waiting for admin approval")
        return user
    return check


# ---------- Auth ----------
@app.post("/auth/register", response_model=Tokens, status_code=201, tags=["auth"], responses=errors(409))
def register(body: Register, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), password_hash=hasher.hash(body.password),
                role=body.role, approved=body.role == "user")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Email already registered")
    return tokens(user.id)


@app.post("/auth/login", response_model=Tokens, tags=["auth"], responses=errors(401, 403))
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.password_hash or not hasher.verify(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    if body.role and user.role not in (body.role, "admin"):
        raise HTTPException(403, f"This account is registered as: {user.role}")
    return tokens(user.id)


@app.post("/auth/firebase", response_model=Tokens, tags=["auth"], responses=errors(401))
def firebase_login(body: SocialLogin, db: Session = Depends(get_db), verify=Depends(firebase_verifier)):
    try:
        info = verify(body.token)
    except ValueError:
        raise HTTPException(401, "Social sign-in failed")
    if not info.get("email_verified"):
        raise HTTPException(401, "Email is not verified")
    email = info["email"].lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user:  # the chosen role only applies to new accounts
        user = User(email=email, role=body.role, approved=body.role == "user")
        db.add(user)
    if user.role not in (body.role, "admin"):
        raise HTTPException(403, f"This account is registered as: {user.role}")
    user.password_hash = None
    db.commit()
    return tokens(user.id)


@app.post("/auth/refresh", response_model=Tokens, tags=["auth"], responses=errors(401))
def refresh(body: Token, db: Session = Depends(get_db)):
    return tokens(read_token(body.token, "refresh", db).id)


@app.get("/me", response_model=UserOut, tags=["auth"], responses=errors(401))
def me(user: User = Depends(current_user)):
    return user


# ---------- Admin ----------
@app.get("/admin/organizers", response_model=list[UserOut], tags=["admin"], responses=errors(401, 403))
def pending(admin: User = Depends(require("admin")), db: Session = Depends(get_db)):
    return db.scalars(select(User).where(User.role == "organizer", User.approved.is_(False))).all()


def applicant(user_id: int, admin: User = Depends(require("admin")), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user or user.role != "organizer":
        raise HTTPException(404, "Organizer not found")
    return user


@app.post("/admin/organizers/{user_id}/approve", response_model=UserOut, tags=["admin"], responses=errors(401, 403, 404))
def approve(user: User = Depends(applicant), db: Session = Depends(get_db)):
    user.approved = True
    db.commit()
    return user


@app.post("/admin/organizers/{user_id}/reject", response_model=UserOut, tags=["admin"], responses=errors(401, 403, 404))
def reject(user: User = Depends(applicant), db: Session = Depends(get_db)):
    user.role, user.approved = "user", True
    db.commit()
    return user


# ---------- Events ----------
def found(event_id: int, db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(404, "Event not found")
    return event


def owned(event: Event = Depends(found), user: User = Depends(require("organizer"))) -> Event:
    if event.owner_id != user.id:
        raise HTTPException(403, "This is not your event")
    return event


@app.get("/events", response_model=list[EventOut], tags=["events"])
def list_events(db: Session = Depends(get_db)):
    return db.scalars(select(Event).order_by(Event.starts_at)).all()


@app.get("/events/{event_id}", response_model=EventOut, tags=["events"], responses=errors(404))
def get_event(event: Event = Depends(found)):
    return event


@app.post("/events", response_model=EventOut, status_code=201, tags=["events"], responses=errors(401, 403))
def create_event(body: EventIn, user: User = Depends(require("organizer")), db: Session = Depends(get_db)):
    event = Event(**body.model_dump(), owner_id=user.id)
    db.add(event)
    db.commit()
    return event


@app.put("/events/{event_id}", response_model=EventOut, tags=["events"], responses=errors(401, 403, 404, 409))
def update_event(body: EventIn, event: Event = Depends(owned), db: Session = Depends(get_db)):
    if body.capacity < event.sold:
        raise HTTPException(409, "Capacity is below tickets already sold")
    for key, value in body.model_dump().items():
        setattr(event, key, value)
    db.commit()
    return event


@app.delete("/events/{event_id}", status_code=204, tags=["events"], responses=errors(401, 403, 404, 409))
def delete_event(event: Event = Depends(owned), db: Session = Depends(get_db)):
    if event.sold:
        raise HTTPException(409, "Tickets have been sold")
    db.delete(event)
    db.commit()


# ---------- Tickets ----------
@app.post("/events/{event_id}/tickets", response_model=TicketOut, status_code=201, tags=["tickets"], responses=errors(401, 403, 404, 409))
def buy(event: Event = Depends(found), user: User = Depends(require("user")), db: Session = Depends(get_db)):
    result = db.execute(update(Event).where(Event.id == event.id, Event.sold < Event.capacity)
                        .values(sold=Event.sold + 1))
    if not result.rowcount:
        raise HTTPException(409, "Sold out")
    ticket = Ticket(user_id=user.id, event_id=event.id, code=secrets.token_hex(6), price_paid=event.price)
    db.add(ticket)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already have a ticket")
    return {"code": ticket.code, "price_paid": ticket.price_paid, "event": event}


@app.get("/tickets", response_model=list[TicketOut], tags=["tickets"], responses=errors(401, 403))
def my_tickets(user: User = Depends(require("user")), db: Session = Depends(get_db)):
    rows = db.execute(select(Ticket, Event).join(Event).where(Ticket.user_id == user.id))
    return [{"code": t.code, "price_paid": t.price_paid, "event": e} for t, e in rows]


@app.delete("/tickets/{code}", status_code=204, tags=["tickets"], responses=errors(401, 403, 404))
def cancel(code: str, user: User = Depends(require("user")), db: Session = Depends(get_db)):
    ticket = db.scalar(select(Ticket).where(Ticket.code == code, Ticket.user_id == user.id))
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    if db.execute(delete(Ticket).where(Ticket.id == ticket.id)).rowcount:
        db.execute(update(Event).where(Event.id == ticket.event_id).values(sold=Event.sold - 1))
    db.commit()
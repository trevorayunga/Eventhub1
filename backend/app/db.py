import os
from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

url = os.getenv("DATABASE_URL", "sqlite:///./tickets.db")
# Neon gives postgresql://, but SQLAlchemy needs the psycopg 3 driver named
if url.startswith("postgresql://"):
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)

# pre-ping replaces connections dropped while Neon was asleep
engine = create_engine(url, pool_pre_ping=True)

class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]
    role: Mapped[str] = mapped_column(default="user")  # user, organizer, admin
    approved: Mapped[bool] = mapped_column(default=True)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str]
    description: Mapped[str]
    category: Mapped[str]
    venue: Mapped[str]
    city: Mapped[str]
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    price: Mapped[int]  # KES, 0 means free
    capacity: Mapped[int]
    image_url: Mapped[str] = mapped_column(default="")
    sold: Mapped[int] = mapped_column(default=0)

    @property
    def remaining(self) -> int:
        return self.capacity - self.sold


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (UniqueConstraint("user_id", "event_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    code: Mapped[str] = mapped_column(unique=True)
    price_paid: Mapped[int]


def get_db():
    with Session(engine) as db:
        yield db
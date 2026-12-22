import os
from datetime import datetime, timedelta

from dotenv import load_dotenv

load_dotenv()  # must run before app.db reads DATABASE_URL

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Base, Event, User, engine
from app.main import hasher

# title, category, venue, date, start hour, price (KES), capacity
EVENTS = [
    ("Nairobi City Fun Run", "Sports", "Uhuru Gardens", "2027-01-16", 7, 1000, 500),
    ("Five-a-Side Football Cup", "Sports", "Nyayo Stadium", "2027-02-06", 9, 300, 1000),
    ("Contemporary Art Fair", "Arts", "Sarit Expo Centre", "2027-01-23", 10, 500, 300),
    ("Spoken Word Night", "Arts", "Kenya National Theatre", "2027-02-12", 18, 700, 200),
    ("Afrobeats Sundowner", "Music", "Carnivore Grounds", "2027-01-30", 16, 1500, 800),
    ("Jazz Under the Trees", "Music", "Nairobi Arboretum", "2027-02-20", 15, 1200, 250),
    ("Developer Meetup", "Tech", "iHub", "2027-01-21", 17, 0, 120),
    ("AI and Startups Summit", "Tech", "KICC", "2027-03-04", 9, 2500, 600),
    ("Street Food Festival", "Food", "Ngong Racecourse", "2027-02-27", 11, 500, 1500),
    ("Coffee Tasting Morning", "Food", "The Alchemist", "2027-01-24", 10, 800, 60),
    ("Founders Breakfast", "Business", "Westlands", "2027-02-03", 8, 2000, 80),
    ("Family Comedy Afternoon", "Comedy", "Kenya National Theatre", "2027-03-13", 14, 1000, 350),
]

Base.metadata.create_all(engine)
email = os.environ["SEED_EMAIL"].lower()

with Session(engine) as db:
    owner = db.scalar(select(User).where(User.email == email))
    if not owner:
        owner = User(email=email, password_hash=hasher.hash(os.environ["SEED_PASSWORD"]),
                     role="organizer", approved=True)
        db.add(owner)
        db.commit()
    elif owner.role != "organizer" or not owner.approved:
        raise SystemExit("SEED_EMAIL belongs to an account that is not an approved organizer")

    existing = set(db.scalars(select(Event.title)))
    added = 0
    for title, category, venue, day, hour, price, capacity in EVENTS:
        if title in existing:
            continue
        start = datetime.fromisoformat(day).replace(hour=hour)
        db.add(Event(owner_id=owner.id, title=title, category=category, venue=venue,
                     city="Nairobi", starts_at=start, ends_at=start + timedelta(hours=3),
                     price=price, capacity=capacity,
                     description=f"Sample {category.lower()} event for demonstration."))
        added += 1
    db.commit()
    print(f"Added {added} events")
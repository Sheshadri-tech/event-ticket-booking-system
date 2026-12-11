"""Seed the demo accounts and starter events into the configured MongoDB database."""
from datetime import datetime, timedelta, timezone

from app.core.security import hash_password
from app.db.mongodb import get_database


def seed() -> None:
    db = get_database()
    users = db["users"]
    demo_users = [
        {"name": "Demo User", "email": "user@eventhub.com", "password": hash_password("User123"), "role": "USER"},
        {"name": "EventPass Admin", "email": "admin@eventhub.com", "password": hash_password("Admin123"), "role": "ADMIN"},
    ]
    for user in demo_users:
        users.update_one({"email": user["email"]}, {"$setOnInsert": {**user, "created_at": datetime.now(timezone.utc)}}, upsert=True)

    events = db["events"]
    if events.count_documents({}) > 0:
        print("Events collection already has data; skipping event seed.")
        return
    now = datetime.now(timezone.utc)
    samples = [
        ("Future Forward Summit", "A sharp look at the ideas and technologies shaping tomorrow.", "Technology", "The Leela Palace", "Bengaluru", 5, 1200, 240),
        ("Midnight Indie Club", "A high-energy night of new sounds, familiar faces, and good chaos.", "Music", "The Humming Tree", "Bengaluru", 9, 899, 180),
        ("Laugh Riot Live", "India's funniest comics in one room, ready to make your week better.", "Comedy", "The Habitat", "Mumbai", 13, 699, 220),
        ("Founders & Makers", "Conversations, connections, and practical lessons for the next big thing.", "Business", "Taj Lands End", "Mumbai", 17, 1499, 160),
        ("City Lights 10K", "Run, move, and celebrate the city with an electric community of runners.", "Sports", "Cubbon Park", "Bengaluru", 22, 499, 500),
        ("The Sunday Table", "A warm afternoon of local chefs, shared plates, and stories worth tasting.", "Food", "Dhan Mill", "New Delhi", 27, 999, 90),
    ]
    events.insert_many([{"title": title, "description": desc, "category": category, "venue": venue, "city": city, "date": now + timedelta(days=days), "total_seats": seats, "available_seats": seats, "price": price} for title, desc, category, venue, city, days, price, seats in samples])
    print("Seeded demo users and 6 events.")


if __name__ == "__main__":
    seed()

"""Seed demo accounts and rich EventPass experiences."""
from datetime import datetime, timedelta, timezone
from app.core.security import hash_password
from app.db.mongodb import get_database, init_indexes

def seed() -> None:
    db = get_database()
    init_indexes(db)
    now = datetime.now(timezone.utc)
    users = db["users"]
    for user in [
        {"name": "Demo User", "email": "user@eventhub.com", "password": hash_password("User123"), "role": "USER", "wallet_balance": 500.0, "loyalty_points": 200},
        {"name": "EventPass Admin", "email": "admin@eventhub.com", "password": hash_password("Admin123"), "role": "ADMIN"},
        {"name": "EventPass Super Admin", "email": "superadmin@eventhub.com", "password": hash_password("Super123"), "role": "SUPER_ADMIN"},
    ]:
        users.update_one({"email": user["email"]}, {"$set": {**user, "phone": None, "city": "Bengaluru", "wallet_balance": user.get("wallet_balance", 0.0), "loyalty_points": user.get("loyalty_points", 0)}, "$setOnInsert": {"saved_attendees": [], "wishlist": [], "followed_organisers": [], "created_at": now}}, upsert=True)
    common = {"language": "English", "indoor_outdoor": "Outdoor", "age_limit": 16, "entry_rule": "All", "refund_policy": "Refunds available until 24 hours before the event", "lineup": [{"artist": "The Sundowners", "time": "19:00"}, {"artist": "DJ Mira", "time": "21:00"}], "schedule": [{"title": "Gates open", "time": "18:00"}, {"title": "Main show", "time": "19:00"}], "faqs": [{"question": "Is parking available?", "answer": "Yes, at the venue."}, {"question": "Can I get a refund?", "answer": "Until 24 hours before the show."}], "addons": [{"name": "Merch pack", "price": 150}, {"name": "Fast lane", "price": 250}]}
    samples = [
        ("Future Forward Summit", "Ideas shaping tomorrow.", "Technology", "The Leela Palace", "Bengaluru", 5, 1200, 240),
        ("Midnight Indie Club", "New sounds and familiar faces.", "Music", "The Humming Tree", "Bengaluru", 9, 899, 180),
        ("Laugh Riot Live", "India's funniest comics in one room.", "Comedy", "The Habitat", "Mumbai", 13, 699, 220),
        ("Founders & Makers", "Connections and lessons for the next big thing.", "Business", "Taj Lands End", "Mumbai", 17, 1499, 160),
        ("City Lights 10K", "Run, move, and celebrate the city.", "Sports", "Cubbon Park", "Bengaluru", 22, 499, 500),
        ("The Sunday Table", "Local chefs, shared plates, and stories.", "Food", "Dhan Mill", "Delhi", 27, 999, 90),
    ]
    docs = []
    for title, description, category, venue, city, days, price, seats in samples:
        docs.append({**common, "title": title, "description": description, "category": category, "venue": venue, "city": city, "date": now + timedelta(days=days), "total_seats": seats, "available_seats": seats, "price": price, "delivery_mode": "BOX_OFFICE_PICKUP" if title == "City Lights 10K" else "BOTH", "tiers": [{"name": "General", "price": price, "total_seats": seats, "available_seats": seats}, {"name": "VIP", "price": price * 2, "total_seats": max(10, seats // 10), "available_seats": max(10, seats // 10)}], "created_at": now})
    for doc in docs:
        db["events"].update_one({"title": doc["title"]}, {"$set": doc}, upsert=True)
    print("Upserted demo users and 6 rich events with tiers, add-ons, FAQs, lineup, delivery modes, and schedule.")

if __name__ == "__main__":
    seed()

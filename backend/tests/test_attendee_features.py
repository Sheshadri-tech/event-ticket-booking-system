from datetime import datetime, timedelta, timezone


def register_and_login(client, email, role="USER", name=None):
    client.post("/api/auth/register", json={
        "name": name or email.split("@")[0].title(),
        "email": email,
        "password": "Password123",
        "role": role,
    })
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_rich_event(client, admin_headers, available_seats=20):
    response = client.post("/api/events", headers=admin_headers, json={
        "title": "Sunset Indie Festival",
        "description": "Live music by the lake",
        "category": "Music",
        "venue": "Lakeside Arena",
        "city": "Bengaluru",
        "date": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
        "total_seats": available_seats,
        "price": 1000,
        "banner_url": "https://example.com/banner.jpg",
        "language": "English",
        "indoor_outdoor": "Outdoor",
        "age_limit": 18,
        "entry_rule": "All",
        "refund_policy": "Refunds available until 24 hours before the event",
        "lineup": [{"artist": "The Sundowners", "time": "19:00"}],
        "schedule": [{"title": "Gates open", "time": "18:00"}],
        "faqs": [{"question": "Are pets allowed?", "answer": "No"}],
        "tiers": [
            {"name": "General", "price": 1000, "total_seats": available_seats, "available_seats": available_seats},
            {"name": "VIP", "price": 2500, "total_seats": 2, "available_seats": 2},
        ],
        "addons": [{"name": "Merch pack", "price": 150}],
    })
    assert response.status_code == 201
    return response.json()


def test_profile_saved_attendees_and_wishlist(client):
    headers = register_and_login(client, "attendee@example.com")
    profile = client.get("/api/users/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["saved_attendees"] == []

    updated = client.put("/api/users/me", headers=headers, json={"phone": "9876543210", "city": "Mumbai"})
    assert updated.status_code == 200
    assert updated.json()["city"] == "Mumbai"

    saved = client.post("/api/users/me/saved-attendees", headers=headers, json={
        "name": "Parent", "email": "parent@example.com", "phone": "9000000000"
    })
    assert saved.status_code == 201
    assert saved.json()["saved_attendees"][0]["name"] == "Parent"
    removed = client.request("DELETE", "/api/users/me/saved-attendees", headers=headers, json={"email": "parent@example.com"})
    assert removed.status_code == 200
    assert removed.json()["saved_attendees"] == []

    admin = register_and_login(client, "profile-admin@example.com", "ADMIN")
    event = create_rich_event(client, admin)
    wish = client.post(f"/api/users/me/wishlist/{event['id']}", headers=headers)
    assert wish.status_code == 200
    assert event["id"] in wish.json()["wishlist"]


def test_rich_event_filters_waitlist_and_reviews(client):
    admin = register_and_login(client, "event-admin@example.com", "ADMIN")
    attendee = register_and_login(client, "reviewer@example.com")
    event = create_rich_event(client, admin, available_seats=1)

    detail = client.get(f"/api/events/{event['id']}")
    assert detail.status_code == 200
    assert detail.json()["lineup"][0]["artist"] == "The Sundowners"
    filtered = client.get("/api/events", params={"search": "Sundowners", "language": "English", "min_price": 500, "max_price": 1500})
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()] == [event["id"]]

    booking = client.post("/api/bookings", headers=attendee, json={"event_id": event["id"], "seats_booked": 1})
    assert booking.status_code == 201
    waitlist = client.post(f"/api/events/{event['id']}/waitlist", headers=attendee, json={"tier_name": "General"})
    assert waitlist.status_code == 201
    assert waitlist.json()["event_id"] == event["id"]
    review = client.post(f"/api/events/{event['id']}/reviews", headers=attendee, json={"rating": 5, "comment": "Wonderful"})
    assert review.status_code == 201
    reviews = client.get(f"/api/events/{event['id']}/reviews")
    assert reviews.status_code == 200
    assert reviews.json()[0]["rating"] == 5


def test_holds_quote_checkout_and_transfer(client):
    admin = register_and_login(client, "hold-admin@example.com", "ADMIN")
    buyer = register_and_login(client, "buyer@example.com", name="Buyer")
    recipient = register_and_login(client, "recipient@example.com", name="Recipient")
    event = create_rich_event(client, admin)

    hold = client.post("/api/holds", headers=buyer, json={"event_id": event["id"], "seat_numbers": ["A1", "A2"]})
    assert hold.status_code == 201
    assert hold.json()["hold_id"]
    blocked = client.post("/api/holds", headers=recipient, json={"event_id": event["id"], "seat_numbers": ["A2"]})
    assert blocked.status_code == 409

    quote = client.post("/api/bookings/quote", headers=buyer, json={
        "event_id": event["id"], "seats_booked": 4, "promo_code": "WELCOME10", "addons": ["Merch pack"]
    })
    assert quote.status_code == 200
    assert quote.json()["discount_amount"] > 0
    assert quote.json()["gst_amount"] == round(quote.json()["convenience_fee"] * 0.18, 2)

    booking = client.post("/api/bookings", headers=buyer, json={
        "event_id": event["id"], "seats_booked": 2, "hold_id": hold.json()["hold_id"],
        "promo_code": "WELCOME10", "addons": ["Merch pack"],
        "attendee_details": {"name": "Buyer", "email": "buyer@example.com"}, "payment_method": "UPI",
        "seat_numbers": ["A1", "A2"],
    })
    assert booking.status_code == 201
    assert len(booking.json()["ticket_hashes"]) == 2
    assert booking.json()["payment_method"] == "UPI"

    transfer = client.post(f"/api/bookings/{booking.json()['id']}/transfer", headers=buyer, json={
        "recipient_email": "recipient@example.com", "recipient_name": "Recipient"
    })
    assert transfer.status_code == 200
    assert transfer.json()["user_id"] != booking.json()["user_id"]
    assert transfer.json()["ticket_hashes"][0] != booking.json()["ticket_hashes"][0]
    assert client.delete(f"/api/holds/{hold.json()['hold_id']}", headers=buyer).status_code == 404

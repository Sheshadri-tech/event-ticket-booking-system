def _auth_header(client, email, role):
    client.post("/api/auth/register", json={
        "name": f"{role} User",
        "email": email,
        "password": "Password123",
        "role": role
    })
    res = client.post("/api/auth/login", json={
        "email": email,
        "password": "Password123"
    })
    return {"Authorization": f"Bearer {res.json()['access_token']}"}

def test_admin_can_create_event(client):
    headers = _auth_header(client, "admin@events.com", "ADMIN")
    payload = {
        "title": "Bengaluru Tech Summit",
        "description": "Annual developer conference",
        "category": "Technology",
        "venue": "Palace Grounds",
        "city": "Bengaluru",
        "date": "2026-12-25T10:00:00Z",
        "total_seats": 100,
        "price": 499.0
    }
    res = client.post("/api/events", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["title"] == "Bengaluru Tech Summit"
    assert data["available_seats"] == 100
    assert "id" in data

def test_regular_user_cannot_create_event(client):
    headers = _auth_header(client, "user@events.com", "USER")
    payload = {
        "title": "Unauthorized Concert",
        "description": "Should fail",
        "category": "Music",
        "venue": "Arena",
        "city": "Mumbai",
        "date": "2026-12-25T18:00:00Z",
        "total_seats": 50,
        "price": 250.0
    }
    res = client.post("/api/events", json=payload, headers=headers)
    assert res.status_code == 403

def test_list_and_filter_events(client):
    headers = _auth_header(client, "admin2@events.com", "ADMIN")
    client.post("/api/events", json={
        "title": "Indie Rock Night",
        "description": "Live bands",
        "category": "Music",
        "venue": "Indiranagar Club",
        "city": "Bengaluru",
        "date": "2026-12-20T19:00:00Z",
        "total_seats": 80,
        "price": 799.0
    }, headers=headers)
    client.post("/api/events", json={
        "title": "AI Workshop",
        "description": "Hands-on LLMs",
        "category": "Technology",
        "venue": "HSR Hub",
        "city": "Bengaluru",
        "date": "2026-12-22T09:00:00Z",
        "total_seats": 40,
        "price": 1200.0
    }, headers=headers)

    all_res = client.get("/api/events")
    assert all_res.status_code == 200
    assert len(all_res.json()) == 2

    music_res = client.get("/api/events?category=Music&search=Rock")
    assert music_res.status_code == 200
    filtered = music_res.json()
    assert len(filtered) == 1
    assert filtered[0]["title"] == "Indie Rock Night"

def test_admin_update_and_delete_event(client):
    headers = _auth_header(client, "admin3@events.com", "ADMIN")
    create_res = client.post("/api/events", json={
        "title": "Standup Comedy",
        "description": "Evening show",
        "category": "Comedy",
        "venue": "Koramangala",
        "city": "Bengaluru",
        "date": "2026-12-28T20:00:00Z",
        "total_seats": 60,
        "price": 350.0
    }, headers=headers)
    event_id = create_res.json()["id"]

    upd_res = client.put(f"/api/events/{event_id}", json={"price": 450.0}, headers=headers)
    assert upd_res.status_code == 200
    assert upd_res.json()["price"] == 450.0

    del_res = client.delete(f"/api/events/{event_id}", headers=headers)
    assert del_res.status_code == 204

    get_res = client.get(f"/api/events/{event_id}")
    assert get_res.status_code == 404

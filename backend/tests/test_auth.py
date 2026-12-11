def test_register_user_success(client):
    res = client.post("/api/auth/register", json={
        "name": "Alice User",
        "email": "alice@example.com",
        "password": "StrongPass123",
        "role": "USER"
    })
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == "alice@example.com"
    assert data["role"] == "USER"
    assert "password" not in data

def test_register_duplicate_email_rejected(client):
    payload = {
        "name": "Alice User",
        "email": "alice@example.com",
        "password": "StrongPass123",
        "role": "USER"
    }
    client.post("/api/auth/register", json=payload)
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code in (400, 409)

def test_login_success_returns_jwt(client):
    client.post("/api/auth/register", json={
        "name": "Admin User",
        "email": "admin@example.com",
        "password": "AdminPass123",
        "role": "ADMIN"
    })
    res = client.post("/api/auth/login", json={
        "email": "admin@example.com",
        "password": "AdminPass123"
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "ADMIN"

def test_login_invalid_credentials(client):
    client.post("/api/auth/register", json={
        "name": "Bob",
        "email": "bob@example.com",
        "password": "Secret123",
        "role": "USER"
    })
    res = client.post("/api/auth/login", json={
        "email": "bob@example.com",
        "password": "WrongPassword"
    })
    assert res.status_code == 401

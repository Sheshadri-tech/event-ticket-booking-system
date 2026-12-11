from app.db import mongodb


def _auth_header(client, email="split@example.com", role="USER"):
    client.post(
        "/api/auth/register",
        json={
            "name": "Split Buyer",
            "email": email,
            "password": "Password123",
            "role": role,
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _event(client, headers):
    response = client.post(
        "/api/events",
        headers=headers,
        json={
            "title": "Split Payment Night",
            "description": "Payment test event",
            "category": "Music",
            "venue": "Test Hall",
            "city": "Bengaluru",
            "date": "2027-01-01T18:00:00Z",
            "total_seats": 10,
            "price": 1000,
        },
    )
    return response.json()["id"]


def test_validate_bin_returns_bank_offer_discount(client):
    hdfc = client.post("/api/payments/validate-bin", json={"card_number": "4111111234567890"})
    assert hdfc.status_code == 200
    assert hdfc.json() == {
        "eligible": True,
        "bank_name": "HDFC",
        "offer_type": "PERCENTAGE",
        "discount_percent": 15,
        "max_discount": 300,
        "flat_discount": 0,
    }

    icici = client.post("/api/payments/validate-bin", json={"card_number": "5222221234567890"})
    assert icici.json()["bank_name"] == "ICICI"
    assert icici.json()["discount_percent"] == 10

    rupay = client.post("/api/payments/validate-bin", json={"card_number": "6070001234567890"})
    assert rupay.json()["bank_name"] == "RuPay"
    assert rupay.json()["flat_discount"] == 100

    assert client.post("/api/payments/validate-bin", json={"card_number": "123"}).status_code == 400
    assert client.post("/api/payments/validate-bin", json={"card_number": "9999991234567890"}).json()["eligible"] is False


def test_redeem_check_returns_gift_card_balance(client):
    gift = client.post("/api/payments/gift-cards/redeem-check", json={"code": "GIFT500"})
    assert gift.status_code == 200
    assert gift.json() == {"valid": True, "code": "GIFT500", "available_balance": 500}

    assert client.post("/api/payments/gift-cards/redeem-check", json={"code": "NOTREAL"}).json() == {
        "valid": False,
        "code": "NOTREAL",
        "available_balance": 0,
    }


def test_quote_and_booking_apply_split_payment_and_deduct_balances(client):
    user_headers = _auth_header(client)
    user = mongodb.get_database()["users"].find_one({"email": "split@example.com"})
    mongodb.get_database()["users"].update_one(
        {"_id": user["_id"]}, {"$set": {"wallet_balance": 500.0, "loyalty_points": 200}}
    )
    admin_headers = _auth_header(client, "split-admin@example.com", "ADMIN")
    event_id = _event(client, admin_headers)

    quote = client.post(
        "/api/bookings/quote",
        headers=user_headers,
        json={
            "event_id": event_id,
            "seats_booked": 1,
            "gift_card_code": "GIFT500",
            "use_wallet": True,
            "use_loyalty_points": True,
        },
    )
    assert quote.status_code == 200
    data = quote.json()
    assert data["wallet_applied"] == 500
    assert data["loyalty_applied"] == 200
    assert data["gift_card_applied"] == 359
    assert data["payable_amount"] == 0

    booking = client.post(
        "/api/bookings",
        headers=user_headers,
        json={
            "event_id": event_id,
            "seats_booked": 1,
            "gift_card_code": "GIFT500",
            "use_wallet": True,
            "use_loyalty_points": True,
            "payment_method": "UPI",
        },
    )
    assert booking.status_code == 201
    split = booking.json()["payment_split"]
    assert split["wallet"] == 500
    assert split["loyalty_points"] == 200
    assert split["gift_card"] == 359
    assert split["upi_card"] == 0

    updated = mongodb.get_database()["users"].find_one({"_id": user["_id"]})
    assert updated["wallet_balance"] == 0
    assert updated["loyalty_points"] == 0
    assert mongodb.get_database()["gift_cards"].find_one({"code": "GIFT500"})["balance"] == 141

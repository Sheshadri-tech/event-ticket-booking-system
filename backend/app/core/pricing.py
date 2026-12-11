from fastapi import HTTPException

PROMOS = {"WELCOME10": 0.10, "EARLY20": 0.20}

def tier_for_event(event: dict, tier_name: str | None):
    return next((item for item in event.get("tiers", []) if item.get("name") == tier_name), None) if tier_name else None

def quote_booking_amounts(event: dict, seats_booked: int, tier_name: str | None, promo_code: str | None, addons: list) -> dict:
    selected_tier = tier_for_event(event, tier_name)
    if tier_name and not selected_tier:
        raise HTTPException(status_code=400, detail="Tier not found")
    catalog = {item.get("name"): float(item.get("price", 0)) for item in event.get("addons", [])}
    addon_total = sum(catalog.get(item if isinstance(item, str) else item.get("name"), 0) * (item.get("quantity", 1) if isinstance(item, dict) else 1) for item in addons)
    base_amount = float((selected_tier or {}).get("price", event["price"])) * seats_booked + addon_total
    promo = (promo_code or "").upper()
    if promo_code and promo not in PROMOS:
        raise HTTPException(status_code=400, detail="Invalid promo code")
    discount_amount = round(base_amount * (PROMOS.get(promo, 0) + (0.10 if seats_booked >= 4 else 0)), 2)
    net_amount = max(0, base_amount - discount_amount)
    convenience_fee = round(net_amount * 0.05, 2)
    gst_amount = round(convenience_fee * 0.18, 2)
    return {"base_amount": round(base_amount, 2), "discount_amount": discount_amount, "convenience_fee": convenience_fee, "gst_amount": gst_amount, "grand_total": round(net_amount + convenience_fee + gst_amount, 2)}

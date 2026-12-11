from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field

class BookingCreate(BaseModel):
    event_id: str
    seats_booked: int = Field(..., gt=0, le=20)
    seat_numbers: list[str] = Field(default_factory=list)
    hold_id: Optional[str] = None
    tier_name: Optional[str] = None
    promo_code: Optional[str] = None
    addons: list[str | dict] = Field(default_factory=list)
    attendee_details: dict = Field(default_factory=dict)
    payment_method: Literal["UPI", "CARD", "NETBANKING", "WALLET"] = "UPI"
    card_number: Optional[str] = None
    gift_card_code: Optional[str] = None
    use_wallet: bool = False
    wallet_amount: Optional[float] = Field(None, ge=0)
    use_loyalty_points: bool = False
    loyalty_points: Optional[int] = Field(None, ge=0)
    fulfillment_type: Literal["M_TICKET", "BOX_OFFICE_PICKUP"] = "M_TICKET"

class QuoteRequest(BaseModel):
    event_id: str
    seats_booked: int = Field(..., gt=0, le=20)
    tier_name: Optional[str] = None
    promo_code: Optional[str] = None
    addons: list[str | dict] = Field(default_factory=list)
    card_number: Optional[str] = None
    gift_card_code: Optional[str] = None
    use_wallet: bool = False
    wallet_amount: Optional[float] = Field(None, ge=0)
    use_loyalty_points: bool = False
    loyalty_points: Optional[int] = Field(None, ge=0)

class QuoteResponse(BaseModel):
    base_amount: float
    discount_amount: float
    convenience_fee: float
    gst_amount: float
    grand_total: float
    bin_discount: float = 0
    wallet_applied: float = 0
    loyalty_applied: float = 0
    gift_card_applied: float = 0
    payable_amount: float = 0
    payment_split: dict = Field(default_factory=dict)

class TransferRequest(BaseModel):
    recipient_email: str
    recipient_name: str

class BookingResponse(BaseModel):
    id: str
    user_id: str
    event_id: str
    event_title: str
    seats_booked: int
    seat_numbers: list[str]
    total_amount: float
    status: str
    booked_at: datetime
    base_amount: float = 0
    discount_amount: float = 0
    convenience_fee: float = 0
    gst_amount: float = 0
    grand_total: float = 0
    promo_code: Optional[str] = None
    addons: list = Field(default_factory=list)
    attendee_details: dict = Field(default_factory=dict)
    payment_method: str = "UPI"
    ticket_hashes: list[str] = Field(default_factory=list)
    ticket_hash: Optional[str] = None
    payment_split: dict = Field(default_factory=dict)
    fulfillment_type: str = "M_TICKET"
    pickup_code: Optional[str] = None
    pickup_status: Optional[str] = None

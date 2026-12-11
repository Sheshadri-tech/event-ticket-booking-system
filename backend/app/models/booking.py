from datetime import datetime
from pydantic import BaseModel, Field

class BookingCreate(BaseModel):
    event_id: str
    seats_booked: int = Field(..., gt=0, le=20)
    seat_numbers: list[str] = Field(default_factory=list)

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

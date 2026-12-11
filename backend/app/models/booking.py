from datetime import datetime
from pydantic import BaseModel, Field

class BookingCreate(BaseModel):
    event_id: str
    seats_booked: int = Field(..., gt=0, le=20)

class BookingResponse(BaseModel):
    id: str
    user_id: str
    event_id: str
    event_title: str
    seats_booked: int
    total_amount: float
    status: str
    booked_at: datetime

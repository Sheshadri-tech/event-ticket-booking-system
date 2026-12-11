from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, model_validator

class HoldCreate(BaseModel):
    event_id: str
    seat_numbers: list[str] = Field(default_factory=list)
    tier_name: Optional[str] = None
    quantity: int = Field(1, gt=0, le=20)

    @model_validator(mode="after")
    def require_selection(self):
        if not self.seat_numbers and not self.tier_name:
            raise ValueError("Provide seat_numbers or tier_name")
        if self.seat_numbers and self.tier_name:
            raise ValueError("Choose seats or a tier, not both")
        if self.seat_numbers:
            self.quantity = len(self.seat_numbers)
        return self

class HoldResponse(BaseModel):
    hold_id: str
    event_id: str
    seat_numbers: list[str] = Field(default_factory=list)
    tier_name: Optional[str] = None
    quantity: int
    expires_at: datetime

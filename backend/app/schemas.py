"""Request/response shapes shared by the API and (later) the planning graph."""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

MAX_TRIP_DAYS = 30

Currency = Literal["USD", "EUR", "GBP", "PKR", "AED", "SAR", "INR", "TRY", "JPY"]


class TripRequest(BaseModel):
    destination: str = Field(min_length=2, max_length=100)
    start_date: date
    end_date: date
    travelers: int = Field(ge=1, le=20)
    budget: float = Field(gt=0, description="Total budget for the whole group")
    currency: Currency = "USD"

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.start_date < date.today():
            raise ValueError("Start date can't be in the past")
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after the start date")
        if self.days > MAX_TRIP_DAYS:
            raise ValueError(f"Trips can be at most {MAX_TRIP_DAYS} days")
        return self

    @property
    def days(self) -> int:
        return (self.end_date - self.start_date).days + 1


class PlanStub(BaseModel):
    """Placeholder response until the LangGraph planner exists (Phase 3)."""

    message: str
    trip: TripRequest
    days: int
    budget_per_person_per_day: float

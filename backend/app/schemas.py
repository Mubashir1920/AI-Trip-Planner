"""Request/response shapes shared by the API and the planning graph."""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

MAX_TRIP_DAYS = 30

Currency = Literal["USD", "EUR", "GBP", "PKR", "AED", "SAR", "INR", "TRY", "JPY"]


# ---- Input ----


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

    @property
    def nights(self) -> int:
        return self.days - 1


# ---- What the LLMs must return (structured output). Descriptions are part of the prompt. ----


class Accommodation(BaseModel):
    area: str = Field(description="Neighbourhood to stay in")
    suggestion: str = Field(description="Type of place and why this area suits the trip")
    nightly_cost: float = Field(
        ge=0, description="Estimated cost per night for the WHOLE group, in the trip currency"
    )


class DayTheme(BaseModel):
    day: int = Field(ge=1, description="Day number, starting at 1")
    title: str = Field(description="Theme of the day, e.g. 'Old City and bazaars'")


class TripOverview(BaseModel):
    """Output of the overview node."""

    summary: str = Field(description="Two or three sentences describing the trip")
    accommodation: Accommodation
    day_themes: list[DayTheme] = Field(description="One theme per day, in order")
    tips: list[str] = Field(description="Three to five practical, money-saving tips")


class PlanItem(BaseModel):
    time_of_day: Literal["morning", "afternoon", "evening"]
    category: Literal["activity", "food", "transport"]
    title: str = Field(description="Short name, e.g. 'Hagia Sophia' or 'Lunch at a local lokanta'")
    description: str = Field(description="One or two sentences: what it is and why it's worth it")
    estimated_cost: float = Field(
        ge=0, description="Estimated cost for the WHOLE group, in the trip currency. 0 if free."
    )


class DayPlan(BaseModel):
    day: int = Field(ge=1, description="Day number, starting at 1")
    title: str = Field(description="Theme of the day, as given")
    items: list[PlanItem] = Field(description="Activities, meals and local transport, in order")


class DayPlans(BaseModel):
    """Output of the days node."""

    days: list[DayPlan]


# ---- Assembled in Python from the nodes' outputs ----


class Itinerary(BaseModel):
    summary: str
    accommodation: Accommodation
    days: list[DayPlan]
    tips: list[str]


# ---- Calculated in Python from the estimates (never by the LLM) ----


class BudgetBreakdown(BaseModel):
    accommodation: float
    food: float
    activities: float
    transport: float
    total: float
    remaining: float  # negative when the plan is over budget
    over_budget: bool


# ---- Response ----


class TripPlan(BaseModel):
    trip: TripRequest
    itinerary: Itinerary
    budget: BudgetBreakdown

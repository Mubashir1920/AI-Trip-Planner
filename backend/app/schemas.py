"""Request/response shapes shared by the API and the chat graph."""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, ValidationInfo, model_validator

MAX_TRIP_DAYS = 30

Currency = Literal["USD", "EUR", "GBP", "PKR", "AED", "SAR", "INR", "TRY", "JPY"]

# What the agent must know before it can plan; it always asks about each one that's unknown.
RequiredField = Literal["destination", "dates", "travelers", "budget"]
# What Python checks before planning, and asks about when the check fails: the required values,
# and a journey that leaves time at the destination.
CheckedField = RequiredField | Literal["journey"]

# How much of an existing plan a message changes: a new plan, some days, cheaper, or a new budget.
Change = Literal["new", "days", "cheaper", "budget"]


# ---- The trip: worked out by the intake step, checked here ----


class TripRequest(BaseModel):
    destination: str = Field(min_length=2, max_length=100)
    start_date: date
    end_date: date
    travelers: int = Field(ge=1, le=20)
    budget: float = Field(gt=0, description="Total budget for the whole group")
    currency: Currency = "USD"
    transport: str = Field(default="", max_length=300)  # how the group gets there and around, from where
    journey_hours: float = 0  # one way, door to door; 0 when unknown
    preferences: str = Field(default="", max_length=500)  # interests, pace, needs, requests from the chat
    budget_is_estimate: bool = False  # True when the agent assumed the minimum budget
    spend_less: bool = False  # True when the user asked to spend less: the budget is only a ceiling

    @model_validator(mode="after")
    def check_dates(self, info: ValidationInfo) -> Self:
        # The user's date when the caller passes it (context={"today": ...}), else the server's.
        today = (info.context or {}).get("today") or date.today()
        if self.start_date < today:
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


# ---- Chat input ----


class TripDetails(BaseModel):
    """Values the user set in the Trip details panel. All optional; whatever is set is fixed."""

    destination: str = Field(default="", max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    travelers: int | None = Field(default=None, ge=1, le=20)
    budget: float | None = Field(default=None, gt=0)


class ChatRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)  # one per conversation
    message: str = Field(default="", max_length=2000)
    answers: dict[str, str] | None = None  # answers to the agent's questions, by Question.field
    retry: bool = False  # re-run the step that failed
    details: TripDetails = Field(default_factory=TripDetails)
    currency: Currency = "PKR"  # the app-wide currency setting
    today: date | None = None  # the user's local date, for "tomorrow" and past-date checks

    @model_validator(mode="after")
    def check_action(self) -> Self:
        if not self.message.strip() and self.answers is None and not self.retry:
            raise ValueError("Send a message, answers or retry")
        return self


# ---- What the LLMs must return (structured output). Descriptions are part of the prompt. ----


class RequiredQuestion(BaseModel):
    field: RequiredField
    text: str = Field(description="One short, friendly question in your own words")


class Intake(BaseModel):
    """Output of the intake step: the trip as far as the conversation tells.
    Unknown values are "" or 0 (not null), which every provider's structured output supports."""

    destination: str = Field(description='City or country, e.g. "Istanbul". "" if not known yet')
    start_date: str = Field(description='First day, YYYY-MM-DD. "" if not known yet')
    end_date: str = Field(description='Last day, YYYY-MM-DD. "" if not known yet')
    travelers: int = Field(description="Total people traveling, including the user. 0 if not known yet")
    transport: str = Field(
        description='How the group gets there and gets around, and from where, e.g. "driving from Lahore '
        'in their own car" or "flying from Karachi". "" if not known yet'
    )
    journey_hours: float = Field(
        description="Hours from where they start to the destination, one way, door to door. 0 if not known yet"
    )
    budget: float = Field(
        description="Total budget for the whole group, in the trip currency. 0 if not known yet"
    )
    budget_is_estimate: bool = Field(
        description="True when budget is your estimate of the minimum this trip needs"
    )
    spend_less: bool = Field(
        description='True when the user wants to spend less than the budget allows, e.g. "make it cheaper"'
    )
    preferences: str = Field(
        description='Interests, pace, needs (food, kids, accessibility) and requests such as "make it cheaper", '
        'in one or two sentences. "" if none'
    )
    action: Literal["plan", "reply"] = Field(
        description='"plan" if the latest message asks for a plan or changes the trip; "reply" if it only needs an answer'
    )
    change: Change = Field(description='How much of the planned trip the latest message changes (see the instructions)')
    days_to_change: list[int] = Field(description='The day numbers to redo when change is "days", otherwise []')
    reply: str = Field(description='Your answer when action is "reply", otherwise ""')
    questions: list[RequiredQuestion] = Field(
        description="One question for each of destination, dates, travelers and budget that is still unknown"
    )
    extra_questions: list[str] = Field(
        description="Your own questions about what would change the plan and you can't tell yet. [] if none"
    )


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


class RebalancedPlan(BaseModel):
    """Output of the rebalance node: the plan with its costs moved toward the budget."""

    accommodation: Accommodation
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


# ---- Responses ----


class TripPlan(BaseModel):
    trip: TripRequest
    itinerary: Itinerary
    budget: BudgetBreakdown


class Question(BaseModel):
    """A question in the chat. field is a CheckedField, or extra-1, extra-2… for the agent's own questions."""

    field: str
    text: str


class TripOutline(BaseModel):
    """The outline the user checks before the days are planned."""

    trip: TripRequest
    overview: TripOverview


class ChatMessage(BaseModel):
    """One message as the chat UI shows it."""

    id: str
    role: Literal["user", "agent"]
    text: str
    questions: list[Question] = []  # the agent is asking these
    answers: dict[str, str] | None = None  # the user's answers to the questions (or outline) before it
    outline: TripOutline | None = None  # the outline the agent asks the user to check
    plan: TripPlan | None = None  # the agent's plan


class ChatThread(BaseModel):
    """A saved conversation, for restoring the chat after a page reload."""

    messages: list[ChatMessage]
    waiting: bool  # True while the agent waits for answers to its questions
    details: TripDetails | None

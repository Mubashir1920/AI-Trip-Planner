"""Request/response shapes shared by the API and the chat graph."""

from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, ValidationInfo, model_validator

MAX_TRIP_DAYS = 30

Currency = Literal["USD", "EUR", "GBP", "PKR", "AED", "SAR", "INR", "TRY", "JPY"]

# What the agent must know before it can plan; it asks about each one that's unknown. Getting there: the
# start city is asked until it's given; how they travel is asked once, and when it's left out the model
# assumes the usual way (transport_assumed).
RequiredField = Literal["destination", "dates", "travelers", "budget", "getting_there"]
# What Python checks before planning, and asks about when the check fails: the required values,
# a journey that leaves time at the destination, and a destination that's a place the model knows.
CheckedField = RequiredField | Literal["journey", "place"]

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
    origin: str = Field(default="", max_length=100)  # where the group starts from; "" when unknown
    transport: str = Field(default="", max_length=300)  # how the group gets there and around, from where
    transport_assumed: bool = False  # True when transport is the usual way: the user didn't say how they travel
    journey_hours: float = 0  # one way, door to door; 0 when unknown
    journey_source: str = ""  # the web page journey_hours comes from; "" when it's the model's estimate
    journey_km: float = 0  # by road, one way; 0 when unknown or not by road
    journey_km_source: str = ""  # the web page journey_km comes from
    cars: int = Field(default=0, ge=0, le=20)  # cars the group drives there; 0 when not their own car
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
    retry: bool = False  # re-run the step that failed (sent with the turn, in case it wasn't saved)
    new_trip: bool = False  # the first message after "New trip": the agent forgets the trip so far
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
    destination_unrecognised: bool = Field(
        description="True when the destination isn't a real place you know, or looks misspelt"
    )
    destination_suggestion: str = Field(
        description='When destination_unrecognised: the real place you think the user meant, e.g. "Murree" for "Muree". '
        '"" otherwise'
    )
    destination_wish: str = Field(
        description="What the user wants when they describe a place instead of naming one, with any places they ruled "
        'out, e.g. "quiet, cheap hill station near Murree; not Murree or Nathia Gali". "" when they name or pick a place'
    )
    start_date: str = Field(description='First day, YYYY-MM-DD. "" if not known yet')
    end_date: str = Field(description='Last day, YYYY-MM-DD. "" if not known yet')
    travelers: int = Field(
        description='Total people traveling, including the user. 1 when the user speaks only of themselves ("a trip '
        'for me", "I\'m going") and mentions no one else. 0 if not known yet'
    )
    origin: str = Field(description='The city or town they start from, e.g. "Lahore". "" if not known yet')
    transport: str = Field(
        description='How the group gets there and gets around, and from where, e.g. "driving from Lahore '
        'in their own car" or "flying from Karachi". "" if not known yet'
    )
    transport_assumed: bool = Field(
        description="True when transport is the usual way you picked, because the user answered the question about "
        "getting there with where they start but not how they travel"
    )
    journey_hours: float = Field(
        description="Hours from where they start to the destination, one way, door to door. 0 if not known yet"
    )
    own_car: bool = Field(description="True when the group drives there in their own car (or one they rent and drive)")
    cars: int = Field(description='How many cars they drive there, when the user says ("4 friends in one car" is 1). 0 if not said')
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
        description="One question for each of destination, dates, travelers, budget and getting_there that is still unknown"
    )
    extra_questions: list[str] = Field(
        description="Your own questions about what would change the plan and you can't tell yet. [] if none"
    )


class JourneyTime(BaseModel):
    """Output of the journey lookup: how long getting there takes and, by road, how far it is, from web
    search results. The km defaults keep journeys saved before they were looked up loadable."""

    hours: float = Field(description="One way, door to door, as the results give it. 0 if they don't say")
    source_url: str = Field(description='The URL of the result the hours come from. "" if none')
    km: float = Field(
        default=0,
        description="The road distance one way in km, for the route the hours are for. 0 if the results don't say",
    )
    km_source_url: str = Field(default="", description='The URL of the result the km come from. "" if none')


class FuelPrice(BaseModel):
    """Output of the petrol price lookup, from web search results."""

    price_per_litre: float = Field(
        description="What a litre of petrol costs at the pump, in the trip currency. 0 if the results don't say"
    )
    date: str = Field(description='The day that price applies from, YYYY-MM-DD. "" if the result gives no date')
    source_url: str = Field(description='The URL of the result the price comes from. "" if none')


class Fare(BaseModel):
    """Output of the fare lookup: a bus or train ticket there, from web search results."""

    fare: float = Field(
        description="One adult ticket, one way, the whole way there, in the trip currency. 0 if the results don't say"
    )
    route: str = Field(
        description='The service and its legs, e.g. "Daewoo Express to Islamabad, then a van to Murree". "" if none'
    )
    source_url: str = Field(description='The URL of the result the fare comes from. "" if none')
    quote: str = Field(
        description='The words in that result the fare comes from, copied exactly, e.g. "Lahore to Murree Rs 2,100". '
        '"" if none'
    )


class WebPrice(BaseModel):
    """What a plan item costs according to the web (the price check), kept so it isn't searched again."""

    price: float = Field(description="What the results say it costs, in the trip currency. 0 if they give no price for it")
    per: Literal["person", "group"] = Field(
        description='"person" for a price each person pays (a meal, a ticket, an entry fee); '
        '"group" for one price for everyone (a taxi or jeep, a boat)'
    )
    source_url: str = Field(description='The URL of the result the price comes from. "" if none')


class FoundPrice(WebPrice):
    item: int = Field(description="The item's number in the list")
    quote: str = Field(
        description='The words in that result the price comes from, copied exactly, e.g. "PKR 300-700 for a basic '
        'breakfast". "" if none'
    )


class FoundPrices(BaseModel):
    """Output of the price check: what each item costs, from the web search results for it."""

    prices: list[FoundPrice]


class Finding(BaseModel):
    topic: Literal["stay", "sights", "food", "transport", "fuel", "road"]
    name: str = Field(description='The place or thing, e.g. "Shangrila Resort" or "Petrol"')
    detail: str = Field(
        description='What the source says, with what a price covers, e.g. "PKR 8,000-12,000 a night for a '
        'double room" or "Babusar Pass is closed from November to May"'
    )
    source_url: str = Field(description="The URL of the search result it comes from")


class Research(BaseModel):
    """Output of the research node: what the web says about the trip, with sources."""

    findings: list[Finding]


class HotelReview(BaseModel):
    hotel: int = Field(description="The hotel's number in the list")
    summary: str = Field(
        description='What travelers say, the good points then the complaints, e.g. "Quiet rooms, great breakfast, '
        '5 minutes from Hagia Sophia; small rooms, slow wifi". "" if the results have no reviews of it'
    )
    source_url: str = Field(description='The URL of the result the reviews come from. "" if none')


class HotelReviews(BaseModel):
    """Output of the hotel reviews step: what travelers say about each hotel offered, from web search results."""

    reviews: list[HotelReview]


# Plan pieces backed by research link to it (source_url). The "" default keeps plans saved before
# Phase 7 loadable.


class Accommodation(BaseModel):
    area: str = Field(description="Neighbourhood to stay in")
    suggestion: str = Field(description="Type of place and why this area suits the trip")
    nightly_cost: float = Field(
        ge=0, description="Estimated cost per night for the WHOLE group, in the trip currency"
    )
    source_url: str = Field(default="", description='The research link this price comes from; "" if it is your estimate')


class DayTheme(BaseModel):
    day: int = Field(ge=1, description="Day number, starting at 1")
    title: str = Field(description="Theme of the day, e.g. 'Old City and bazaars'")


HotelWish = Literal["other", "cheaper", "better"]  # hotels the user asks for instead of those offered
HotelSort = Literal["relevance", "cheapest", "best_rated"]  # the order a hotel search asks Google for


class HotelPicks(BaseModel):
    """Output of the hotel pick: which of the hotels found to offer."""

    hotels: list[int] = Field(description="The numbers of the hotels to offer, from the list, the best for this trip first")


class StayWish(BaseModel):
    """Output of the stay check on a change asked in the outline: does it ask for other hotels?"""

    stay: Literal["keep", "other", "cheaper", "better"] = Field(
        description='"other" for other or different hotels, "cheaper" for cheaper ones, "better" for nicer or '
        'better-rated ones; "keep" when the change isn\'t about the hotel'
    )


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
        ge=0,
        description="Estimated cost for the WHOLE group, in the trip currency. 0 only if it costs nothing "
        "(a walk, a viewpoint without a ticket); shopping is never 0.",
    )
    source_url: str = Field(default="", description='The research link this price comes from; "" if it is your estimate')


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


# ---- From the web search tool (tools/tavily.py) ----


class WebResult(BaseModel):
    title: str
    url: str
    content: str  # the page's relevant text, trimmed


# ---- Live offers from the hotel and flight search tool (tools/serpapi.py) ----


class HotelOption(BaseModel):
    name: str
    nightly_cost: float  # for the whole group (all its rooms), trip currency
    rooms: int  # rooms of two
    rating: float = 0  # Google rating out of 5; 0 when it has none
    reviews: int = 0
    location_rating: float = 0  # Google's rating of where it is, out of 5; 0 when it has none
    nearby: list[str] = []  # places near it, e.g. "Hagia Sophia (5 min walking)"
    review_summary: str = ""  # what travelers say on the web; "" when no reviews were found
    review_url: str = ""  # the page review_summary comes from
    link: str = ""  # the hotel's site, or its Google Hotels search


class FlightOption(BaseModel):
    airline: str  # every airline on the way there, e.g. "PIA, Qatar Airways"
    price: float  # round trip, whole group, trip currency
    stops: int  # on the way there
    hours: float  # on the way there, first take-off to last landing
    departs: str  # local time, "2026-12-10 08:15"
    arrives: str  # local time at the destination
    link: str = ""  # the search on Google Flights, where it can be booked


class Airports(BaseModel):
    """Output of the airport lookup for the flight search."""

    origin: str = Field(description='IATA codes of the airports serving the city they start from, comma separated, e.g. "LHE" or "IST,SAW"')
    destination: str = Field(description='IATA codes of the airports serving the destination, comma separated')


# ---- Assembled in Python from the nodes' outputs ----


class Itinerary(BaseModel):
    summary: str
    accommodation: Accommodation
    days: list[DayPlan]
    tips: list[str]


# ---- Calculated in Python from the estimates (never by the LLM) ----


class Drive(BaseModel):
    """The drive there and back in the group's own car(s), worked out from the road distance and the petrol
    price found on the web (price_drive() in budget.py)."""

    km: float  # one way, by road
    km_per_litre: float  # what a car is assumed to do
    cars: int
    litres: float  # there and back, all cars
    price_per_litre: float  # petrol, trip currency
    price_date: str  # the day the price applies from; "" when the source doesn't say
    cost: float  # there and back, all cars, trip currency
    km_source: str  # the web page the distance comes from
    price_source: str  # the web page the petrol price comes from


class Tickets(BaseModel):
    """The bus or train there and back, a ticket each way for every traveler, worked out from the fare found
    on the web (price_tickets() in budget.py)."""

    mode: Literal["bus", "train"]
    route: str  # the service and its legs, as the source gives them; "" when it doesn't say
    fare: float  # one adult ticket, one way, trip currency
    travelers: int
    cost: float  # there and back, everyone, trip currency
    source: str  # the web page the fare comes from


class BudgetBreakdown(BaseModel):
    accommodation: float
    drive: float = 0  # the drive there and back (Drive.cost); 0 without one, and in plans made before it
    tickets: float = 0  # the bus or train there and back (Tickets.cost); 0 without them, and in plans made before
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
    hotel: HotelOption | None = None  # the picked hotel when the stay is a live price
    flight: FlightOption | None = None  # the picked flight; not part of the budget
    drive: Drive | None = None  # the drive there and back when it's worked out from web prices
    tickets: Tickets | None = None  # the bus or train there and back when it's worked out from the fare on the web


class PlaceOption(BaseModel):
    """A place suggested for what the user described, to pick in the question card."""

    name: str = Field(description='The place, as it\'s commonly spelled, e.g. "Ayubia"')
    reason: str = Field(description="One short line on why it fits this trip")
    source_url: str = Field(default="", description='The URL of the search result it comes from; "" if none')


class PlaceSuggestions(BaseModel):
    """Output of the suggestion step: places that fit what the user described."""

    places: list[PlaceOption]


class SeasonCheck(BaseModel):
    """Output of the season check for a suggested place, from web search results."""

    closed: bool = Field(
        description="True only when the results say that at that time of year the way there is usually cut off, or "
        "most of the place is shut for the season"
    )
    reason: str = Field(description='Why, in a few words, e.g. "road from Naran closed by snow". "" when not closed')
    source_url: str = Field(description='The URL of the result that says it\'s closed. "" when not closed')


class Question(BaseModel):
    """A question in the chat. field is a CheckedField, or extra-1, extra-2… for the agent's own questions.
    options: places to pick from, when the user described a place instead of naming one."""

    field: str
    text: str
    options: list[PlaceOption] = []


class TripOutline(BaseModel):
    """The outline the user checks before the days are planned, with the live offers to pick from."""

    trip: TripRequest
    overview: TripOverview
    hotels: list[HotelOption] = []
    flights: list[FlightOption] = []
    hotel: int = 0  # the hotel picked so far (the outline's stay), by its place in hotels
    flight: int = 0
    hotels_note: str = ""  # why the hotels didn't change as the user asked, e.g. none cheaper were found


class ChatMessage(BaseModel):
    """One message as the chat UI shows it."""

    id: str
    role: Literal["user", "agent"]
    text: str
    questions: list[Question] = []  # the agent is asking these
    answers: dict[str, str] | None = None  # the user's answers to the questions (or outline) before it
    outline: TripOutline | None = None  # the outline the agent asks the user to check
    plan: TripPlan | None = None  # the agent's plan
    new_trip: bool = False  # the user's first message after "New trip"; the agent starts afresh here


class ChatThread(BaseModel):
    """A saved conversation, for restoring the chat after a page reload."""

    messages: list[ChatMessage]
    waiting: bool  # True while the agent waits for answers to its questions
    details: TripDetails | None


class ChatSummary(BaseModel):
    """A saved chat as the sidebar lists it."""

    id: str  # the thread_id
    title: str  # the trip ("Skardu, 12 Dec") once the agent knows it, until then the first message
    updated_at: datetime  # when the last turn started

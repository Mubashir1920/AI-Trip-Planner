"""What the graph remembers. Each node returns only the keys it changes; LangGraph merges them,
and the checkpointer saves the state after every step, per conversation (thread_id)."""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from app.schemas import (
    BudgetBreakdown,
    Change,
    Currency,
    DayPlan,
    Drive,
    FlightOption,
    HotelOption,
    HotelSort,
    JourneyTime,
    PlaceOption,
    Research,
    Tickets,
    TripDetails,
    TripOverview,
    TripRequest,
    WebPrice,
)


class TripState(TypedDict, total=False):
    # -- From the API, every turn --
    messages: Annotated[list[AnyMessage], add_messages]  # the conversation; new ones are appended
    trip_details: TripDetails  # values the user set in the Trip details panel (ask_questions drops a corrected destination)
    currency: Currency  # the app-wide currency setting

    # -- Set by understand_request (trip, day_plans and cost_breakdown are cleared by "New trip") --
    trip: TripRequest | None  # once everything required is known and valid
    change_type: Change  # how much of an existing plan to redo: "new", "days", "cheaper" or "budget"
    days_to_change: list[int]  # the day numbers to redo when change_type is "days"
    spending_range: tuple[float, float | None]  # what the plan may cost, lowest to highest (None: no highest)
    journey_time: JourneyTime  # the travel time looked up on the web, for journey_route
    journey_route: str  # e.g. "lahore to skardu by road"; a new route gets a new lookup
    suggested_places: list[PlaceOption]  # places suggested for a place the user described, to pick from
    suggested_for: str  # the wish they were suggested for; the same wish isn't searched again

    # -- Set by the searches (each says which trip it's for, so the same trip isn't searched twice) --
    research: Research  # what the web says about the trip, with links
    researched_for: str
    hotel_options: list[HotelOption]  # live offers, the best fits for the budget first (or the other hotels asked for)
    hotels_found: list[HotelOption]  # every hotel the searches found, for "other hotels"
    hotels_shown: list[str]  # the names of the hotels offered so far
    hotel_searches: list[HotelSort]  # the orders searched for this trip (Google's, cheapest or best rated first)
    hotels_searched_for: str
    flight_options: list[FlightOption]  # live offers when the group flies
    flights_searched_for: str
    drive: Drive | None  # the drive there and back in their own car, priced from today's petrol price
    fuel_searched_for: str
    tickets: Tickets | None  # the bus or train there and back, priced from the fare on the web
    fare_searched_for: str

    # -- Set while planning --
    overview: TripOverview  # the outline: summary, where to stay, a theme per day, tips
    picked_hotel: HotelOption | None  # the stay at its live price (the first offer, or the user's pick)
    picked_flight: FlightOption | None  # shown apart from the budget
    outline_change_request: str  # what the user wants changed in the outline ("" = approved)
    day_plans: list[DayPlan] | None  # each day's activities, meals and transport
    price_checks: dict[str, WebPrice]  # the web price of each item looked up, by price_key() (no source_url: none found)
    cost_breakdown: BudgetBreakdown | None  # the plan's costs, added up in Python
    rebalance_count: int  # rebalance passes for the current plan; understand_request resets it to 0

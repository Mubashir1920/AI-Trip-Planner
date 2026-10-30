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
    JourneyTime,
    Research,
    TripDetails,
    TripOverview,
    TripRequest,
)


class TripState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]  # the conversation; new ones are appended
    details: TripDetails  # values the user set in the Trip details panel
    currency: Currency  # the app-wide currency setting
    trip: TripRequest  # set by intake once everything required is known and valid
    overview: TripOverview  # set by overview
    days: list[DayPlan]  # set by days
    budget: BudgetBreakdown  # set by budget
    rebalances: int  # rebalance passes for the current plan; intake resets it to 0
    change: Change  # set by intake: how much of the plan to redo
    days_to_change: list[int]  # set by intake when change is "days"
    spend_range: tuple[float, float]  # set by intake: what the plan may cost, lowest to highest
    outline_change: str  # set by check_outline: what the user wants changed in the outline ("" = approved)
    journey: JourneyTime  # set by intake: the travel time looked up on the web, for journey_route
    journey_route: str  # e.g. "Lahore to Skardu by road"; a new route gets a new lookup
    research: Research  # set by research: what the web says about the trip, with links
    research_for: str  # which trip the research is for; the same trip isn't researched again

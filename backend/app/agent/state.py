"""What the graph remembers. Each node returns only the keys it changes; LangGraph merges them,
and the checkpointer saves the state after every step, per conversation (thread_id)."""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from app.schemas import BudgetBreakdown, Currency, DayPlan, TripDetails, TripOverview, TripRequest


class TripState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]  # the conversation; new ones are appended
    details: TripDetails  # values the user set in the Trip details panel
    currency: Currency  # the app-wide currency setting
    trip: TripRequest  # set by intake once everything required is known and valid
    overview: TripOverview  # set by overview
    days: list[DayPlan]  # set by days
    budget: BudgetBreakdown  # set by budget

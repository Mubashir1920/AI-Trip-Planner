"""The planning graph: overview (Gemini) -> days (Groq) -> budget (Python) -> END.

Each LLM node uses a different provider, so one plan's calls are split across both
rate limits; if a node's provider fails, its request falls back to the other one.
Each node receives the current TripState and returns only the keys it changes;
LangGraph merges that update into the state before running the next node.
"""

from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from app.budget import calculate_budget
from app.llm import structured_llm
from app.schemas import (
    BudgetBreakdown,
    DayPlan,
    DayPlans,
    Itinerary,
    TripOverview,
    TripPlan,
    TripRequest,
)


class TripState(TypedDict, total=False):
    trip: TripRequest  # input
    overview: TripOverview  # set by overview
    days: list[DayPlan]  # set by days
    budget: BudgetBreakdown  # set by budget


class PlannerError(Exception):
    """The planner couldn't produce a usable itinerary; the message is safe to show users."""


BASE_RULES = """You are a practical, budget-conscious travel planner.
- All costs are estimates for the WHOLE group, in {currency}.
- The budget covers accommodation, food, activities and local transport only.
  It does NOT cover flights or travel to the destination.
- Prefer real, well-known places and neighbourhoods. Keep text short."""

OVERVIEW_PROMPT = BASE_RULES + """
Create the trip overview: a short summary, where to stay (with a realistic nightly cost),
one theme per day for exactly {days} days, and money-saving tips.
Leave roughly two thirds of the budget for food, activities and transport."""

DAYS_PROMPT = BASE_RULES + """
Fill in each day of an already-planned trip. Return exactly {days} days, using the day
numbers and themes given.
Each day: 2-4 activities matching the theme, the day's meals (breakfast, lunch, dinner)
as food items, and local transport where needed.
The day-by-day items must total about {spend:g} {currency} or less (the rest pays for the stay)."""


def describe(trip: TripRequest) -> str:
    return (
        f"Destination: {trip.destination}\n"
        f"Dates: {trip.start_date} to {trip.end_date} ({trip.days} days, {trip.nights} nights)\n"
        f"Travelers: {trip.travelers}\n"
        f"Total budget: {trip.budget:g} {trip.currency}"
    )


def overview_node(state: TripState) -> TripState:
    trip = state["trip"]
    llm = structured_llm(TripOverview, primary="gemini", fallback="groq")
    try:
        overview: TripOverview = llm.invoke(
            [
                SystemMessage(OVERVIEW_PROMPT.format(currency=trip.currency, days=trip.days)),
                HumanMessage(describe(trip)),
            ]
        )
    except Exception as exc:
        raise PlannerError("The AI planner couldn't outline your trip right now. Try again.") from exc
    return {"overview": overview}


def days_node(state: TripState) -> TripState:
    trip, overview = state["trip"], state["overview"]
    stay_cost = overview.accommodation.nightly_cost * trip.nights
    themes = "\n".join(f"Day {t.day}: {t.title}" for t in overview.day_themes[: trip.days])
    llm = structured_llm(DayPlans, primary="groq", fallback="gemini")
    messages = [
        SystemMessage(
            DAYS_PROMPT.format(
                currency=trip.currency, days=trip.days, spend=max(trip.budget - stay_cost, 0)
            )
        ),
        HumanMessage(f"{describe(trip)}\nStaying in: {overview.accommodation.area}\n\nDays:\n{themes}"),
    ]

    # The model occasionally skips days on long trips, so allow one more attempt.
    for _ in range(2):
        try:
            result: DayPlans = llm.invoke(messages)
        except Exception as exc:
            raise PlannerError("The AI planner couldn't fill in your days right now. Try again.") from exc
        if len(result.days) >= trip.days:
            return {"days": result.days[: trip.days]}  # drop any extra days
    raise PlannerError("The AI planner returned an incomplete plan. Try again.")


def budget_node(state: TripState) -> TripState:
    return {
        "budget": calculate_budget(state["trip"], state["overview"].accommodation, state["days"])
    }


def build_graph():
    graph = StateGraph(TripState)
    graph.add_node("overview", overview_node)
    graph.add_node("days", days_node)
    graph.add_node("budget", budget_node)
    graph.add_edge(START, "overview")
    graph.add_edge("overview", "days")
    graph.add_edge("days", "budget")
    graph.add_edge("budget", END)
    return graph.compile()


trip_graph = build_graph()


def plan_trip(trip: TripRequest) -> TripPlan:
    state = trip_graph.invoke({"trip": trip})
    overview = state["overview"]
    itinerary = Itinerary(
        summary=overview.summary,
        accommodation=overview.accommodation,
        days=state["days"],
        tips=overview.tips,
    )
    return TripPlan(trip=trip, itinerary=itinerary, budget=state["budget"])

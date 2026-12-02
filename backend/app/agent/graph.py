"""The chat graph: how the steps connect, and the three decisions between them.

    understand_request ─┬─ questions → ask_questions (pause) → understand_request
                        ├─ just a reply → END
                        ├─ new plan → research_trip   ┐
                        │           → find_hotels     ┤
                        │           → find_flights    ┼→ outline_trip → review_outline (pause) ─┬─ change → outline_trip
                        │           → find_fuel_price ┤                                         ├─ currency or Trip details changed → understand_request
                        │           → find_fare       ┘                                         └─ approved → plan_days ─┐
                        │                                                                                                │
                        ├─ change some days → replan_days ───────────────────────────────────────────────────────────────┴→ check_prices ─┐
                        └─ cheaper / new budget ──────────────────────────────────────────────────────────────────────────────────────────┴→ add_up_costs (↺ rebalance_costs → check_prices) → send_plan

intake.py    understand_request works out the trip from the conversation and asks about what's
             missing or invalid (getting there: once a trip), a destination it doesn't know (a misspelt
             name), a journey that leaves no time there, and a few things the model wants to know
             (who's going); ask_questions pauses for the answers.
search.py    a new plan is researched on the web (Tavily) while hotels and, when the group flies,
             flights are searched for live prices (SerpApi); when they drive their own car the drive is
             priced from today's petrol price, and when they take a bus or train the tickets from the fare
             (Tavily), all at the same time; each is optional.
planning.py  outline_trip writes the outline (Gemini), first offering other hotels when a change asks for
             them; review_outline pauses while the user picks a hotel and flight and approves or changes
             it; plan_days fills in each day (Groq);
             replan_days redoes only the days a change asks for.
prices.py    check_prices looks up on the web (Tavily) the price of every item the planner priced
             itself, after the days are planned, changed or rebalanced: AI estimates are what's left.
costs.py     add_up_costs totals the plan in Python; a plan outside its spending range goes to
             rebalance_costs (Gemini) and back, at most twice (a budget the model guessed is no limit);
             send_plan posts the plan.

Each model call uses a primary provider and falls back to the other one, so one plan's calls are
split across both rate limits. State is in state.py, prompts in prompts.py, shared helpers in
common.py.
"""

from typing import Literal

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from app.agent.costs import MAX_REBALANCES, add_up_costs, rebalance_costs, send_plan, spending_gap
from app.agent.intake import ask_questions, understand_request
from app.agent.planning import outline_trip, plan_days, replan_days, review_outline
from app.agent.prices import check_prices
from app.agent.search import find_fare, find_flights, find_fuel_price, find_hotels, research_trip
from app.agent.state import TripState
from app.schemas import TripDetails

# What a new plan looks up on the web, all at the same time, before the outline.
SEARCHES = ["research_trip", "find_hotels", "find_flights", "find_fuel_price", "find_fare"]


def next_step_after_request(state: TripState) -> str | list[str]:
    # understand_request posted a message: questions wait for answers; anything else was a reply.
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage):
        return "ask_questions" if last_message.additional_kwargs.get("questions") else END

    # A new plan is researched, gets hotel and flight offers and the drive's or the tickets' price, all at once.
    if state["change_type"] == "new":
        return SEARCHES
    # A change to some days redoes only those; "cheaper" or a new budget rebalances the plan as it is.
    return "replan_days" if state["change_type"] == "days" else "add_up_costs"


def trip_settings_changed(state: TripState) -> bool:
    """The currency or a Trip details value changed while the outline waited, so the trip and the prices
    searched for it no longer match what the user set."""
    trip, details = state["trip"], state.get("trip_details") or TripDetails()
    if state.get("currency", trip.currency) != trip.currency:
        return True
    set_values = {
        "destination": details.destination.strip(),
        "start_date": details.start_date,
        "end_date": details.end_date,
        "travelers": details.travelers,
        "budget": details.budget,
    }
    return any(value and value != getattr(trip, field) for field, value in set_values.items())


def next_step_after_review(state: TripState) -> Literal["understand_request", "outline_trip", "plan_days"]:
    # The currency or Trip details changed: work out the trip again (and search again for its prices).
    # The user asked for a change: write the outline again. Approved: plan the days.
    if trip_settings_changed(state):
        return "understand_request"
    return "outline_trip" if state.get("outline_change_request") else "plan_days"


def next_step_after_costs(state: TripState) -> Literal["rebalance_costs", "send_plan"]:
    # Outside its spending range, and passes left: rebalance. Otherwise the plan goes out as it is.
    if spending_gap(state) and state.get("rebalance_count", 0) < MAX_REBALANCES:
        return "rebalance_costs"
    return "send_plan"


def build_graph(checkpointer):
    graph = StateGraph(TripState)

    # The steps; each is named after its function.
    for step in (
        understand_request,
        ask_questions,
        research_trip,
        find_hotels,
        find_flights,
        find_fuel_price,
        find_fare,
        outline_trip,
        review_outline,
        plan_days,
        replan_days,
        check_prices,
        add_up_costs,
        rebalance_costs,
        send_plan,
    ):
        graph.add_node(step)

    # Understanding the request, and asking until the trip is complete.
    graph.add_edge(START, "understand_request")
    # The destinations are listed, since the fan-out (a list) can't be spelled out in a return type.
    graph.add_conditional_edges(
        "understand_request",
        next_step_after_request,
        ["ask_questions", *SEARCHES, "replan_days", "add_up_costs", END],
    )
    graph.add_edge("ask_questions", "understand_request")

    # A new plan: the searches, then the outline once they're all done, then the user's review.
    graph.add_edge(SEARCHES, "outline_trip")
    graph.add_edge("outline_trip", "review_outline")
    graph.add_conditional_edges("review_outline", next_step_after_review)

    # The days, their prices checked on the web, then the costs, rebalanced (and checked again) until they fit,
    # then the plan goes out.
    graph.add_edge("plan_days", "check_prices")
    graph.add_edge("replan_days", "check_prices")
    graph.add_edge("check_prices", "add_up_costs")
    graph.add_conditional_edges("add_up_costs", next_step_after_costs)
    graph.add_edge("rebalance_costs", "check_prices")
    graph.add_edge("send_plan", END)

    return graph.compile(checkpointer=checkpointer)

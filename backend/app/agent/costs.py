"""The plan's costs: add_up_costs totals them in Python (never the model); a plan that costs less or
more than its spending range goes to rebalance_costs (Gemini), at most twice; send_plan posts it.
A budget the model guessed is no limit: the plan's own total becomes the minimum the trip needs."""

from typing import Literal

from langchain_core.messages import AIMessage

from app.agent.common import PlannerError, announce, ask_llm, new_message_id
from app.agent.planning import with_real_source, with_real_sources
from app.agent.prompts import (
    KEEP_PICKED_HOTEL,
    REBALANCE_DIRECTION,
    REBALANCE_PROMPT,
    describe_drive,
    describe_research,
    describe_tickets,
    describe_trip,
)
from app.agent.state import TripState
from app.budget import calculate_budget
from app.schemas import Itinerary, RebalancedPlan, TripPlan

# Rebalancing aims at 90% of the most the plan may cost, at most twice per plan.
REBALANCE_TARGET = 0.9
MAX_REBALANCES = 2


def add_up_costs(state: TripState) -> TripState:
    announce("add_up_costs")
    costs = calculate_budget(
        state["trip"], state["overview"].accommodation, state["day_plans"], state.get("drive"), state.get("tickets")
    )
    return {"cost_breakdown": costs}


def spending_gap(state: TripState) -> Literal["under", "over"] | None:
    """Whether the plan costs less or more than its spending range allows; None when it's in range."""
    min_spend, max_spend = state["spending_range"]  # no max_spend: a guessed budget, which is no limit
    total = state["cost_breakdown"].total
    if max_spend is not None and total > max_spend:
        return "over"
    return "under" if total < min_spend else None


def fit_score(total: float, max_spend: float) -> tuple[bool, float]:
    """For comparing plans, lower is better: within the limit beats over it, then closer to the target."""
    return total > max_spend, abs(total - max_spend * REBALANCE_TARGET)


def rebalance_costs(state: TripState) -> TripState:
    announce("rebalance_costs")
    trip, overview, costs = state["trip"], state["overview"], state["cost_breakdown"]
    drive, tickets = state.get("drive"), state.get("tickets")
    hotel_is_picked = state.get("picked_hotel") is not None  # a hotel picked from live prices stays
    count_update = {"rebalance_count": state.get("rebalance_count", 0) + 1}

    # The target, and how far the plan is from it ("that's 40,000 PKR more: upgrade where..."). There's a
    # max_spend: without one, nothing is out of range.
    _, max_spend = state["spending_range"]
    target_cost = round(max_spend * REBALANCE_TARGET)
    direction = REBALANCE_DIRECTION[spending_gap(state)].format(gap=abs(target_cost - costs.total), currency=trip.currency)
    prompt = REBALANCE_PROMPT.format(
        currency=trip.currency,
        days=trip.days,
        total=costs.total,
        target=target_cost,
        direction=direction,
        keep_hotel=KEEP_PICKED_HOTEL if hotel_is_picked else "",
    )

    # What the model gets: the trip, the drive or the tickets, the costs by category, the whole plan, and research.
    current_plan = RebalancedPlan(accommodation=overview.accommodation, days=state["day_plans"])
    journey_cost = f"the drive {costs.drive:g} (fixed), " if drive else ""
    journey_cost += f"the {tickets.mode} tickets {costs.tickets:g} (fixed), " if tickets else ""
    request = (
        f"{describe_trip(trip)}{describe_drive(drive, trip.currency)}{describe_tickets(tickets, trip.currency)}"
        f"\n\nCosts now: stay {costs.accommodation:g}, {journey_cost}food {costs.food:g}, activities {costs.activities:g}, transport {costs.transport:g}.\n\n"
        f"The plan:\n{current_plan.model_dump_json()}" + describe_research(state.get("research"))
    )

    # Gemini first: it rewrites all the days, and Gemini returned complete days in testing.
    # The plan is already usable, so a failed answer keeps the plan as it is.
    try:
        rebalanced = ask_llm(RebalancedPlan, prompt, request, "The AI planner couldn't rebalance your plan.", primary="gemini")
    except PlannerError:
        return count_update

    # The new plan, with the picked hotel kept and only real source links.
    new_stay = overview.accommodation if hotel_is_picked else with_real_source(rebalanced.accommodation, state)
    new_days = with_real_sources(rebalanced.days[: trip.days], state)

    # Keep it only if it has every day and fits better (models overshoot).
    new_total = calculate_budget(trip, new_stay, new_days, drive, tickets).total
    if len(new_days) < trip.days or fit_score(new_total, max_spend) >= fit_score(costs.total, max_spend):
        return count_update
    return {**count_update, "overview": overview.model_copy(update={"accommodation": new_stay}), "day_plans": new_days}


def send_plan(state: TripState) -> TripState:
    trip, overview, costs = state["trip"], state["overview"], state["cost_breakdown"]
    picked_flight, drive, tickets = state.get("picked_flight"), state.get("drive"), state.get("tickets")

    # A budget the model guessed becomes the plan's own total: the minimum this trip needs.
    state_update: TripState = {}
    if trip.budget_is_estimate:
        trip = trip.model_copy(update={"budget": costs.total})
        costs = calculate_budget(trip, overview.accommodation, state["day_plans"], drive, tickets)
        state_update = {"trip": trip, "cost_breakdown": costs}

    # The full plan, for the plan view.
    plan = TripPlan(
        trip=trip,
        itinerary=Itinerary(summary=overview.summary, accommodation=overview.accommodation, days=state["day_plans"], tips=overview.tips),
        budget=costs,
        hotel=state.get("picked_hotel"),
        flight=picked_flight,
        drive=drive,
        tickets=tickets,
    )

    def money(amount: float) -> str:
        return f"{trip.currency} {amount:,.0f}"

    # The chat text: what was planned or changed, then how it compares with the budget.
    people = f"{trip.travelers} {'person' if trip.travelers == 1 else 'people'}"
    text = f"Here's your {trip.days}-day plan for {trip.destination} for {people}."
    if state.get("change_type") == "days":
        day_numbers = state["days_to_change"]
        text = f"I've changed day{'s' if len(day_numbers) > 1 else ''} {', '.join(map(str, day_numbers))}."
    if state.get("change_type") == "cheaper" and spending_gap(state) == "over":
        text += " I couldn't make it much cheaper without dropping the main parts of the trip."
    if trip.budget_is_estimate and state.get("change_type") == "new":
        text += f" You didn't give a budget, so I planned for the minimum this trip needs: about {money(costs.total)}."
    elif trip.budget_is_estimate:
        text += f" It now comes to about {money(costs.total)}."
    elif costs.over_budget:
        text += f" It comes to about {money(costs.total)}, over your {money(trip.budget)} budget."
    else:
        text += f" It comes to about {money(costs.total)} of your {money(trip.budget)} budget."
    # A new plan says what it leaves out: flights aren't in the budget, and without where they start or
    # how they travel, neither is the journey.
    if state.get("change_type") == "new":
        if picked_flight:
            text += f" Flights are on top of that: about {money(picked_flight.price)} return for {people}."
        if not (trip.origin and trip.transport):
            text += " I left out getting there and back, since I don't know where you're starting from or how you're travelling."
    message = AIMessage(text, id=new_message_id(), additional_kwargs={"plan": plan.model_dump(mode="json")})
    return {**state_update, "messages": [message]}

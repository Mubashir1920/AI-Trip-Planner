"""Planning: the outline (with the hotel and flight picked from live offers), the user's review of it,
then the day-by-day plan; and replanning some days of a plan. A price keeps its source link only
when the web really gave it (research, or the price check)."""

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.types import interrupt

from app.agent.common import PlannerError, announce, ask_llm, new_message_id
from app.agent.prompts import (
    DAYS_PROMPT,
    DAYS_SPEND_LIMIT,
    DAYS_SPEND_MINIMUM,
    OVERVIEW_PROMPT,
    REDO_DAYS_PROMPT,
    STAY_WISH_PROMPT,
    describe_drive,
    describe_flight,
    describe_research,
    describe_tickets,
    describe_trip,
)
from app.agent.search import offer_other_hotels
from app.agent.state import TripState
from app.schemas import (
    Accommodation,
    DayPlan,
    DayPlans,
    FlightOption,
    HotelOption,
    PlanItem,
    StayWish,
    TripOutline,
    TripOverview,
)

# If the stay takes (nearly) all of the budget, the days still get this share to plan with;
# add_up_costs then reports the plan as over budget.
MIN_DAY_SHARE = 1 / 3


def web_sources(state: TripState) -> set[str]:
    """The links a price may come from: the research findings, and the prices the price check found."""
    research = state.get("research")
    sources = {finding.source_url for finding in research.findings} if research else set()
    return sources | {price.source_url for price in (state.get("price_checks") or {}).values() if price.source_url}


def with_real_source[T: (Accommodation, PlanItem)](piece: T, state: TripState) -> T:
    """Keeps a piece's source link only if the web gave it: models make links up."""
    if not piece.source_url or piece.source_url in web_sources(state):
        return piece
    return piece.model_copy(update={"source_url": ""})


def with_real_sources(day_plans: list[DayPlan], state: TripState) -> list[DayPlan]:
    return [day.model_copy(update={"items": [with_real_source(item, state) for item in day.items]}) for day in day_plans]


def previous_pick_or_first[T: (HotelOption, FlightOption)](options: list[T], previous_pick: T | None) -> T | None:
    """The option picked before while it's still offered, else the first (the best fit)."""
    if previous_pick in options:
        return previous_pick
    return options[0] if options else None


def users_pick[T: (HotelOption, FlightOption)](options: list[T], answer: str | None, current: T | None) -> T | None:
    """The option the user picked in the outline card (by its place in the list), else the current one."""
    try:
        position = int(answer or "")
    except ValueError:
        return current
    return options[position] if 0 <= position < len(options) else current


def stay_from_hotel(hotel: HotelOption) -> Accommodation:
    """The picked hotel as the plan's stay, at its live price."""
    rooms = f"{hotel.rooms} room{'s' if hotel.rooms > 1 else ''}"
    rated = f"Rated {hotel.rating:.1f} from {hotel.reviews:,} reviews on Google" if hotel.rating and hotel.reviews else ""
    if rated:
        rated += f", {hotel.location_rating:.1f} for its location. " if hotel.location_rating else ". "
    return Accommodation(
        area=hotel.name,
        suggestion=f"{rated}The price is for {rooms}.",
        nightly_cost=hotel.nightly_cost,
        source_url=hotel.link,
    )


def read_stay_wish(change_request: str) -> StayWish:
    return ask_llm(StayWish, STAY_WISH_PROMPT, change_request, "The planner couldn't read your change right now. Try again.", primary="groq")


def outline_trip(state: TripState) -> TripState:
    # A change asking for other, cheaper or better hotels offers them first (or says why it can't).
    hotels_update, hotels_note = {}, ""
    if state.get("outline_change_request") and state.get("hotel_options"):
        wish = read_stay_wish(state["outline_change_request"]).stay
        if wish != "keep":
            hotels_update, hotels_note = offer_other_hotels(state, wish)

    announce("outline_trip")
    trip = state["trip"]

    # The hotel and flight to show as picked: the user's earlier pick while still offered, else the best fit.
    hotel_options = hotels_update.get("hotel_options", state.get("hotel_options", []))
    flight_options = state.get("flight_options", [])
    picked_hotel = previous_pick_or_first(hotel_options, state.get("picked_hotel"))
    picked_flight = previous_pick_or_first(flight_options, state.get("picked_flight"))

    # What the model gets: the trip, what research found, the flight, the drive or the tickets, the hotel, and a change
    # the user asked for.
    request = describe_trip(trip, state.get("cost_breakdown")) + describe_research(state.get("research"))
    request += describe_flight(picked_flight) + describe_drive(state.get("drive"), trip.currency)
    request += describe_tickets(state.get("tickets"), trip.currency)
    if picked_hotel:
        request += (
            f"\n\nWhere they stay, picked from live prices: {picked_hotel.name}, {picked_hotel.nightly_cost:g} "
            f"{trip.currency} a night. Describe this stay, never another kind of place."
        )
    if state.get("outline_change_request"):
        request += (
            f"\n\nThe traveler saw this outline:\n{state['overview'].model_dump_json()}\n"
            f"and asked: {state['outline_change_request']}\nChange it as they ask, and keep the rest."
        )

    # The model writes the outline: summary, where to stay, a theme per day, tips.
    overview = ask_llm(
        TripOverview,
        OVERVIEW_PROMPT.format(currency=trip.currency, days=trip.days),
        request,
        "The AI planner couldn't outline your trip right now. Try again.",
        primary="gemini",
    )

    # A live hotel replaces the model's estimate of the stay; otherwise keep only a real source link.
    stay = stay_from_hotel(picked_hotel) if picked_hotel else with_real_source(overview.accommodation, state)
    overview = overview.model_copy(update={"accommodation": stay})

    # Post the outline, with the offers to pick from, for review_outline.
    outline = TripOutline(
        trip=trip,
        overview=overview,
        hotels=hotel_options,
        flights=flight_options,
        hotel=hotel_options.index(picked_hotel) if picked_hotel else 0,
        flight=flight_options.index(picked_flight) if picked_flight else 0,
        hotels_note=hotels_note,
    )
    message = AIMessage(
        f"Here's the outline for your {trip.days}-day trip to {trip.destination}. Plan the days, or tell me what to change.",
        id=new_message_id(),
        additional_kwargs={"outline": outline.model_dump(mode="json")},
    )
    return {
        **hotels_update,
        "overview": overview,
        "messages": [message],
        "picked_hotel": picked_hotel,
        "picked_flight": picked_flight,
    }


def review_outline(state: TripState) -> TripState:
    # Like ask_questions: the graph pauses until the user approves the outline or says what to
    # change, with the hotel and flight they picked. The slow day-by-day step only runs on an
    # outline the user is happy with.
    answers: dict[str, str] = interrupt({"outline": True})

    # Read the decision: a change to the outline ("" = approved), and the hotel and flight picked.
    change_request = answers.get("outline", "").strip()
    picked_hotel = users_pick(state.get("hotel_options", []), answers.get("hotel"), state.get("picked_hotel"))
    picked_flight = users_pick(state.get("flight_options", []), answers.get("flight"), state.get("picked_flight"))

    # Record it in the conversation, and make the picked hotel the stay.
    message = HumanMessage(change_request or "Plan the days.", id=new_message_id(), additional_kwargs={"answers": answers})
    state_update: TripState = {
        "messages": [message],
        "outline_change_request": change_request,
        "picked_hotel": picked_hotel,
        "picked_flight": picked_flight,
    }
    if picked_hotel:
        state_update["overview"] = state["overview"].model_copy(update={"accommodation": stay_from_hotel(picked_hotel)})
    return state_update


def plan_days(state: TripState) -> TripState:
    announce("plan_days")
    trip, overview = state["trip"], state["overview"]

    # What the days may cost: what the plan may cost minus the stay and the journey there when it's priced
    # (the drive or the tickets), at least a third of it. A budget the model guessed is no limit: the days are
    # then the cheapest realistic ones.
    _, max_spend = state["spending_range"]  # the budget, or less when the user asked for a cheaper plan
    drive, tickets = state.get("drive"), state.get("tickets")
    if max_spend is None:
        spend_rule = DAYS_SPEND_MINIMUM
    else:
        journey_cost = (drive.cost if drive else 0) + (tickets.cost if tickets else 0)
        fixed_costs = overview.accommodation.nightly_cost * trip.nights + journey_cost
        days_budget = max(max_spend - fixed_costs, max_spend * MIN_DAY_SHARE)
        fixed = "the stay and the journey there and back" if journey_cost else "the stay"
        spend_rule = DAYS_SPEND_LIMIT.format(spend=days_budget, currency=trip.currency, fixed=fixed)

    # What the model gets: the trip, where they stay, the flight, the drive or the tickets, the day themes, and research.
    day_themes = "\n".join(f"Day {theme.day}: {theme.title}" for theme in overview.day_themes[: trip.days])
    conversation: list[AnyMessage] = [
        HumanMessage(
            f"{describe_trip(trip, state.get('cost_breakdown'))}\nStaying in: {overview.accommodation.area}"
            f"{describe_flight(state.get('picked_flight'))}{describe_drive(drive, trip.currency)}"
            f"{describe_tickets(tickets, trip.currency)}\n\nDays:\n{day_themes}"
            + describe_research(state.get("research"))
        )
    ]

    # Groq occasionally skips days (more often when asked to cut costs). The second try shows the
    # model its short answer and says what went wrong; the third goes to Gemini, which returned
    # complete days in testing.
    for provider in ("groq", "groq", "gemini"):
        answer = ask_llm(
            DayPlans,
            DAYS_PROMPT.format(currency=trip.currency, days=trip.days, spend_rule=spend_rule),
            conversation,
            "The AI planner couldn't fill in your days right now. Try again.",
            primary=provider,
        )
        if len(answer.days) >= trip.days:
            return {"day_plans": with_real_sources(answer.days[: trip.days], state)}  # drop extra days
        conversation += [
            AIMessage(answer.model_dump_json()),
            HumanMessage(f"You returned {len(answer.days)} days. Return all {trip.days} days, numbered 1 to {trip.days}."),
        ]
    raise PlannerError("The AI planner returned an incomplete plan. Try again.")


def replan_days(state: TripState) -> TripState:
    announce("replan_days")
    trip, day_numbers = state["trip"], state["days_to_change"]
    failure_message = "The AI planner couldn't change those days. Try again."

    # The model gets the whole plan and the user's request, and returns only the days to change.
    answer = ask_llm(
        DayPlans,
        REDO_DAYS_PROMPT.format(currency=trip.currency, numbers=", ".join(map(str, day_numbers))),
        f"{describe_trip(trip)}\nStaying in: {state['overview'].accommodation.area}"
        f"{describe_drive(state.get('drive'), trip.currency)}{describe_tickets(state.get('tickets'), trip.currency)}\n\n"
        f"The plan:\n{DayPlans(days=state['day_plans']).model_dump_json()}\n\n"
        f"The traveler asks: {state['messages'][-1].content}" + describe_research(state.get("research")),
        failure_message,
        primary="groq",
    )

    # Swap in the new days; every day asked for must come back.
    redone_days = {day.day: day for day in with_real_sources(answer.days, state) if day.day in day_numbers}
    if len(redone_days) < len(day_numbers):
        raise PlannerError(failure_message)
    return {"day_plans": [redone_days.get(day.day, day) for day in state["day_plans"]]}

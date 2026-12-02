"""Understanding the request: what does the user want, and what's still missing?

understand_request works in four steps:
  1. read_with_model()    the model reads the conversation                  → Intake
  2. check_trip()         Python merges it with Trip details and checks it    → TripRequest, or problems
  3. build_questions()    one question per problem, plus the model's own questions (a place the user
                          described instead of naming gets places to pick from: suggest.py)
  4. classify_change()    for a planned trip: how much of the plan the message changes
Then it asks (ask_questions pauses the graph for the answers), answers without re-planning, or
hands the trip to the planning steps."""

from datetime import date
from math import ceil

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agent.common import announce, ask_llm, new_message_id
from app.agent.prompts import (
    FALLBACK_QUESTIONS,
    INTAKE_PROMPT,
    START_CITY_NEEDED,
    SUGGEST_AFTER_START,
    calendar_text,
    current_trip_messages,
    describe_fixed_details,
    recent_conversation,
)
from app.agent.search import look_up_journey_time
from app.agent.state import TripState
from app.agent.suggest import suggestion_text, suggestions_for, trip_days
from app.schemas import (
    BudgetBreakdown,
    Change,
    CheckedField,
    Currency,
    Intake,
    JourneyTime,
    PlaceOption,
    Question,
    TripDetails,
    TripRequest,
)

# The model's own questions get one round per trip, of at most this many questions.
MAX_EXTRA_QUESTIONS = 3
EXTRA_QUESTION_PREFIX = "extra"  # their fields are extra-1, extra-2, ...; Python's checks use CheckedField names

# A day has about this many hours for travelling or seeing places. A trip that leaves less than
# MIN_HOURS_THERE at the destination gets the journey question. Looked-up times are off by a few
# hours either way, so only clear cases are asked about (a 2-day Murree weekend isn't one).
HOURS_PER_DAY = 12
MIN_HOURS_THERE = 6

# A plan should use 80-100% of the budget; "make it cheaper" must cost at most 85% of the current plan.
MIN_BUDGET_USE = 0.8
MAX_SHARE_WHEN_CHEAPER = 0.85

# A group driving its own cars fills one car per this many travelers, unless the user says how many.
TRAVELERS_PER_CAR = 5

# TripRequest validation errors, by the question that fixes them. Model-level errors are about dates.
QUESTION_FOR_FIELD: dict[str, CheckedField] = {
    "destination": "destination",
    "start_date": "dates",
    "end_date": "dates",
    "travelers": "travelers",
    "budget": "budget",
}


# -- Step 1: the model reads the conversation --


def read_with_model(state: TripState, trip_details: TripDetails, currency: Currency, today: date) -> Intake:
    # Groq first: in testing it read requests correctly in ~1 s, while Gemini took ~8 s and
    # guessed values the user hadn't given.
    prompt = INTAKE_PROMPT.format(
        calendar=calendar_text(today),
        currency=currency,
        max_extra=MAX_EXTRA_QUESTIONS,
        fixed=describe_fixed_details(trip_details),
    )
    return ask_llm(
        Intake, prompt, recent_conversation(state), "The planner couldn't read your message right now. Try again.", primary="groq"
    )


# -- Step 2: Python checks the trip --


def parse_date(text: str) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def choose_budget(
    reading: Intake,
    trip_details: TripDetails,
    destination: str,
    budget_asked: bool,
    previous_trip: TripRequest | None,
) -> tuple[float, bool]:
    """The budget to plan with, and whether it's the model's estimate of the minimum (0 = ask).

    The user is always asked for a budget first. The model's estimate is accepted only after that
    (the answer gave no usable amount), or when changing a plan already built on an estimate. It
    never replaces an amount the user gave for this trip ("make it cheaper" can read as "cheapest")."""
    # An amount in Trip details, or one the user gave: use it.
    if trip_details.budget:
        return trip_details.budget, False
    if not reading.budget_is_estimate:
        return reading.budget, False

    # The model estimated it. Keep an amount the user gave earlier for this destination instead.
    planned_before = previous_trip is not None and previous_trip.destination.lower() == destination.lower()
    if planned_before and not previous_trip.budget_is_estimate:
        return previous_trip.budget, False

    # Accept the estimate only once the budget was asked for (or the plan was built on one).
    if budget_asked or planned_before:
        return reading.budget, True
    return 0, False  # not asked for this trip yet: ask before estimating


def cars_driven(reading: Intake, travelers: int) -> int:
    """How many cars the group drives there: as many as the user said, else one per TRAVELERS_PER_CAR
    travelers; 0 when they don't drive their own car."""
    if not reading.own_car:
        return 0
    return min(reading.cars, travelers) if reading.cars > 0 else ceil(travelers / TRAVELERS_PER_CAR)


def check_trip(
    reading: Intake,
    trip_details: TripDetails,
    currency: Currency,
    today: date,
    asked_fields: set[str],
    answered_fields: set[str],
    previous_trip: TripRequest | None,
    journey_time: JourneyTime | None,
) -> tuple[TripRequest | None, dict[CheckedField, str]]:
    """The trip as the model read it, with the user's Trip details winning, and the travel time
    from the web when it was looked up. Returns the checked trip, or the problems:
    field -> reason ("" when the value is just missing)."""
    # Trip details win over what the model read.
    destination = trip_details.destination.strip() or reading.destination.strip()
    start = trip_details.start_date or parse_date(reading.start_date)
    end = trip_details.end_date or parse_date(reading.end_date)
    travelers = trip_details.travelers or reading.travelers
    budget, budget_is_estimate = choose_budget(reading, trip_details, destination, "budget" in asked_fields, previous_trip)
    origin, transport = reading.origin.strip()[:100], reading.transport.strip()[:300]
    planned_here = previous_trip is not None and previous_trip.destination.lower() == destination.lower()

    # Anything required still missing: ask for it. The start city is asked until it's given: it decides the
    # journey, its cost, and which places can be reached. How they travel is asked once: when they leave it
    # out, the model assumes the usual way. A plan already made here was made with what it had: not asked again.
    has_value: dict[CheckedField, bool] = {
        "destination": bool(destination),
        "dates": bool(start and end),
        "travelers": travelers >= 1,
        "budget": budget > 0,
        "getting_there": planned_here or bool(origin and (transport or "getting_there" in answered_fields)),
    }
    problems: dict[CheckedField, str] = {}
    # A destination the model doesn't know (likely misspelt) is asked about once a trip, with the place it
    # thinks was meant; never corrected silently. After the answer, or a plan made for it, it stands.
    if destination and reading.destination_unrecognised and not ("place" in asked_fields or planned_here):
        suggestion = reading.destination_suggestion.strip()
        if suggestion and suggestion.lower() != destination.lower():
            problems["place"] = f"I couldn't find a place called {destination}. Did you mean {suggestion}?"
        else:
            problems["place"] = f"I couldn't find a place called {destination}. Could you check the spelling?"
    problems |= {field: "" for field, known in has_value.items() if not known}
    if "getting_there" in problems and "getting_there" in answered_fields:  # left blank: say why it's asked again
        problems["getting_there"] = START_CITY_NEEDED
    if problems:
        return None, problems

    # Build the trip; TripRequest's rules catch invalid values (past dates, a trip too long).
    try:
        trip = TripRequest.model_validate(
            {
                "destination": destination,
                "start_date": start,
                "end_date": end,
                "travelers": travelers,
                "budget": budget,
                "currency": currency,
                "origin": origin,
                "transport": transport,
                "transport_assumed": reading.transport_assumed and bool(transport),
                "journey_hours": journey_time.hours if journey_time else max(reading.journey_hours, 0),
                "journey_source": journey_time.source_url if journey_time else "",
                "journey_km": journey_time.km if journey_time else 0,
                "journey_km_source": journey_time.km_source_url if journey_time else "",
                "cars": cars_driven(reading, travelers),
                "preferences": reading.preferences[:500],
                "budget_is_estimate": budget_is_estimate,
                "spend_less": reading.spend_less,
            },
            context={"today": today},  # "in the past" means before the user's today
        )
    except ValidationError as exc:
        invalid: dict[CheckedField, str] = {}
        for error in exc.errors():
            field = QUESTION_FOR_FIELD.get(str(error["loc"][0]) if error["loc"] else "", "dates")
            invalid[field] = error["msg"].removeprefix("Value error, ")
        return None, invalid

    # A journey that leaves almost no time there is asked about once. After the answer, or once a
    # plan for this destination and length was made, the user has decided, and planning gives the
    # journey its own days.
    hours_there = trip.days * HOURS_PER_DAY - 2 * trip.journey_hours
    planned_at_this_length = planned_here and previous_trip.days == trip.days
    if hours_there < MIN_HOURS_THERE and not ("journey" in asked_fields or planned_at_this_length):
        days_text = f"{trip.days} day{'s' if trip.days > 1 else ''}"
        if trip.journey_source:  # looked up on the web, so the hours can be quoted
            reason = f"Getting from {trip.origin} to {trip.destination} takes about {trip.journey_hours:.0f} hours each way"
        else:  # the model's guess: too rough to quote
            reason = f"{trip.destination} is a long way to travel"
        return None, {"journey": f"{reason}, so {days_text} would leave almost no time there"}
    return trip, {}


# -- Step 3: what to ask --


def fields_asked_since_last_plan(messages: list[AnyMessage]) -> set[str]:
    """The fields of every question asked about the trip being worked out now."""
    asked_fields: set[str] = set()
    for message in reversed(messages):
        if not isinstance(message, AIMessage):
            continue
        if "plan" in message.additional_kwargs:
            break  # questions before the last plan were about an earlier trip
        asked_fields.update(question["field"] for question in message.additional_kwargs.get("questions", []))
    return asked_fields


def fields_answered_since_last_plan(messages: list[AnyMessage]) -> set[str]:
    """The fields of the question cards the user answered about the trip being worked out now (an answer
    can be blank). A card the user moved past with a new message wasn't answered."""
    answered_fields: set[str] = set()
    for message, reply in zip(messages, messages[1:]):
        if isinstance(message, AIMessage) and "plan" in message.additional_kwargs:
            answered_fields = set()  # questions before the last plan were about an earlier trip
        elif message.additional_kwargs.get("questions") and "answers" in reply.additional_kwargs:
            answered_fields.update(question["field"] for question in message.additional_kwargs["questions"])
    return answered_fields


def build_questions(
    problems: dict[CheckedField, str],
    reading: Intake,
    currency: Currency,
    may_add_own_questions: bool,
    suggestion: Question | None,
) -> list[Question]:
    """A question for each problem, in the model's words when it wrote one (invalid values say why),
    then the model's own questions when it may still ask them. When places were looked for a place the user
    described, the destination question is suggestion: the places found to pick from, or that none were."""
    # One question per problem: the model's wording, or ours; the reason first when there is one.
    model_wording = {question.field: question.text for question in reading.questions if question.text.strip()}
    questions = []
    for field, reason in problems.items():
        if field == "destination" and suggestion:
            questions.append(suggestion)
            continue
        text = model_wording.get(field) or FALLBACK_QUESTIONS[field].format(currency=currency)
        lead = reason if reason.endswith("?") else f"{reason.rstrip('.')}."  # a reason can end in its own question
        questions.append(Question(field=field, text=f"{lead} {text}" if reason else text))

    # Then the model's own questions (who's going, special needs), capped.
    if may_add_own_questions:
        own_questions = [text.strip() for text in reading.extra_questions if text.strip()]
        for number, text in enumerate(own_questions[:MAX_EXTRA_QUESTIONS], start=1):
            questions.append(Question(field=f"{EXTRA_QUESTION_PREFIX}-{number}", text=text))
    return questions


def as_conversation_text(question: Question) -> str:
    """A question as the conversation records it for the model to read next turn, with the places it offers:
    the model reads text, not the card, and an answer like "the second one" needs the list."""
    if not question.options:
        return question.text
    return f"{question.text} ({', '.join(option.name for option in question.options)})"


def places_left_unpicked(messages: list[AnyMessage]) -> bool:
    """Whether the card just answered offered places and the user picked none (the destination left blank)."""
    if len(messages) < 2:
        return False
    card, reply = messages[-2], messages[-1]
    offered = any(
        question["field"] == "destination" and question.get("options")
        for question in card.additional_kwargs.get("questions", [])
    )
    answers = reply.additional_kwargs.get("answers")
    return offered and answers is not None and not answers.get("destination", "").strip()


def was_suggested(destination: str, state: TripState) -> bool:
    """Whether the destination is one of the places suggested for what the user described. Places saved before
    the checkpointer knew PlaceOption load back as dicts, hence model_validate."""
    suggested = {PlaceOption.model_validate(place).name.strip().lower() for place in state.get("suggested_places", [])}
    return bool(destination.strip()) and destination.strip().lower() in suggested


# -- Step 4: how much of an existing plan to redo --


def is_same_trip(a: TripRequest | None, b: TripRequest, ignore: tuple[str, ...] = ()) -> bool:
    # These are the model's reading of the chat, redone each turn, so only the hard values count.
    model_readings = {
        "origin",
        "transport",
        "transport_assumed",
        "journey_hours",
        "journey_source",
        "journey_km",
        "journey_km_source",
        "cars",
        "preferences",
        "spend_less",
        *ignore,
    }
    return a is not None and a.model_dump(exclude=model_readings) == b.model_dump(exclude=model_readings)


def classify_change(reading: Intake, trip: TripRequest, state: TripState) -> Change:
    """The model's reading of the change, checked against what actually changed in the trip."""
    previous_trip = state.get("trip")
    if not state.get("day_plans"):
        return "new"  # nothing planned yet (or since "New trip")

    # "Swap day 3": only when those days exist and nothing else about the trip changed.
    if reading.change == "days":
        day_numbers = set(reading.days_to_change)
        if day_numbers and day_numbers <= set(range(1, trip.days + 1)) and is_same_trip(previous_trip, trip):
            return "days"

    # "Make it cheaper" or a new budget: only when nothing but the budget changed.
    if reading.change in ("cheaper", "budget") and is_same_trip(previous_trip, trip, ignore=("budget",)):
        return reading.change
    return "new"


def spending_range_for(
    trip: TripRequest, change_type: Change, asked_cheaper: bool, current_costs: BudgetBreakdown | None
) -> tuple[float, float | None]:
    """What the plan may cost, lowest to highest (None: no highest). A new plan or budget should use most
    of the budget, unless the budget is only a ceiling; a budget the model guessed is no limit, since the
    plan's own total is then the minimum the trip needs; a request to spend less must come in clearly
    under the current plan, even with other changes; and changing some days never upgrades the rest."""
    max_spend = None if trip.budget_is_estimate else trip.budget
    if asked_cheaper and current_costs:
        cheaper = current_costs.total * MAX_SHARE_WHEN_CHEAPER
        max_spend = cheaper if max_spend is None else min(max_spend, cheaper)
    should_fill_budget = change_type in ("new", "budget") and not (trip.budget_is_estimate or trip.spend_less)
    min_spend = trip.budget * MIN_BUDGET_USE if should_fill_budget else 0.0
    return min_spend, max_spend


# -- The nodes --


def understand_request(state: TripState, config: RunnableConfig) -> TripState:
    announce("understand_request")
    trip_details = state.get("trip_details") or TripDetails()
    currency = state.get("currency", "PKR")
    # The user's date, sent by /api/chat with each run; the server's date when it's missing.
    today = parse_date(config["configurable"].get("today", "")) or date.today()
    trip_messages = current_trip_messages(state["messages"])
    asked_fields = fields_asked_since_last_plan(trip_messages)
    answered_fields = fields_answered_since_last_plan(trip_messages)

    # 1. The model reads the conversation. A place picked from the suggestions came from the search, so it
    # stands even when the model doesn't know it (no "Did you mean...?" about the agent's own suggestion).
    reading = read_with_model(state, trip_details, currency, today)
    if was_suggested(reading.destination, state):
        reading = reading.model_copy(update={"destination_unrecognised": False})

    # The real travel time from the web, for the journey check (kept in state for later turns).
    destination = trip_details.destination.strip() or reading.destination.strip()
    journey_update = look_up_journey_time(reading.origin.strip(), destination, reading.transport, state)

    # 2. Python checks the trip.
    trip, problems = check_trip(
        reading,
        trip_details,
        currency,
        today,
        asked_fields,
        answered_fields,
        state.get("trip"),
        journey_update.get("journey_time"),
    )

    # 3. Questions: one per problem, plus the model's own (only on the way to a plan, one round per trip).
    may_add_own_questions = reading.action == "plan" and not any(
        field.startswith(EXTRA_QUESTION_PREFIX) for field in asked_fields
    )
    # A place the user described instead of naming one: places that fit, to pick from. Not when the Trip
    # details panel names the destination: that one is used. Until the start city is given, the places wait
    # for it: for a short trip, how far a place is decides most (and "north" alone found north India for a
    # traveler in Lahore).
    suggestion, suggestion_update = None, {}
    if "destination" in problems and reading.destination_wish.strip() and not trip_details.destination.strip():
        if not reading.origin.strip() and "getting_there" in problems:
            problems = {field: reason for field, reason in problems.items() if field != "destination"}
            problems["getting_there"] = SUGGEST_AFTER_START
        else:
            left_unpicked = places_left_unpicked(trip_messages)
            places, suggestion_update = suggestions_for(reading, currency, state, parse_date(reading.start_date), left_unpicked)
            text = suggestion_text(len(places), reading.origin.strip(), trip_days(reading))
            suggestion = Question(field="destination", text=text, options=places)
    # A budget the user wasn't sure of becomes an estimate of the minimum only once there's a place (the model
    # reads 0 until then): it isn't asked again beside the question about where to go.
    if "destination" in problems and "budget" in problems and "budget" in asked_fields:
        problems = {field: reason for field, reason in problems.items() if field != "budget"}
    questions = build_questions(problems, reading, currency, may_add_own_questions, suggestion)
    if questions:
        message = AIMessage(
            " ".join(as_conversation_text(question) for question in questions),
            id=new_message_id(),
            additional_kwargs={"questions": [question.model_dump() for question in questions]},
        )
        return {"messages": [message], **journey_update, **suggestion_update}

    # Nothing to re-plan (a thank-you, a question about the plan): just answer.
    if (
        reading.action == "reply"
        and reading.reply.strip()
        and state.get("cost_breakdown")
        and is_same_trip(state.get("trip"), trip)
    ):
        return {"messages": [AIMessage(reading.reply, id=new_message_id())], **journey_update}

    # 4. How much of the plan to redo, and what the new plan may cost.
    change_type = classify_change(reading, trip, state)
    # With other changes it's a new plan that must also cost less. The model often reads such a
    # message as "new", so spend_less switching on counts too.
    previous_trip = state.get("trip")
    asked_cheaper = reading.change == "cheaper" or (trip.spend_less and not (previous_trip and previous_trip.spend_less))
    return {
        "trip": trip,
        "change_type": change_type,
        "days_to_change": sorted(set(reading.days_to_change)) if change_type == "days" else [],
        "spending_range": spending_range_for(trip, change_type, asked_cheaper, state.get("cost_breakdown")),
        "rebalance_count": 0,
        "outline_change_request": "",
        **journey_update,
    }


def ask_questions(state: TripState) -> TripState:
    questions = state["messages"][-1].additional_kwargs["questions"]
    # The graph pauses here and is saved. /api/chat resumes it with Command(resume={field: answer});
    # the node then runs again from the top, and interrupt() returns those answers.
    answers: dict[str, str] = interrupt({"questions": questions})

    # The answers go into the conversation as "question → answer" lines, for the model to read next.
    lines = [f"{question['text']} → {answers.get(question['field'], '').strip() or '(no answer)'}" for question in questions]
    message = HumanMessage("\n".join(lines), id=new_message_id(), additional_kwargs={"answers": answers})

    # An answer about a place the agent couldn't find decides the destination, over the one in Trip details
    # (the panel drops it too): otherwise "yes, Khanaspur" would be overruled by the misspelt name.
    trip_details = state.get("trip_details")
    if answers.get("place", "").strip() and trip_details and trip_details.destination:
        return {"messages": [message], "trip_details": trip_details.model_copy(update={"destination": ""})}
    return {"messages": [message]}

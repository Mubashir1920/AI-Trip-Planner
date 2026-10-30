"""The chat graph.

    intake ─┬─ questions → ask (pause) → intake
            ├─ just a reply → END
            ├─ new plan → research → overview → check_outline (pause) ─┬─ change → overview
            │                                                           └─ approved → days ─┐
            ├─ change some days → redo_days ──────────────────────────────────────────────────┤
            └─ cheaper / new budget ──────────────────────────────────────────────────────────┴→ budget (↺ rebalance) → reply

intake reads the conversation and works out the trip. It asks about every required value that is
missing or invalid, about a journey that leaves no time at the destination (its travel time looked
up on the web), and the model can add a few questions of its own (how they travel, where from,
who's going). ask pauses the graph (interrupt) until the user answers, and intake runs again.
A new plan is researched on the web (Tavily; optional), then gets an outline (Gemini) the user
approves or changes before the slow days step (Groq). Prices from research link to their source.
A change to an existing plan redoes only what it needs. budget adds the plan up in Python; a plan
outside its spending range goes to rebalance (Gemini) and back, at most twice. reply posts it.

Each LLM step uses a primary provider and falls back to the other one, so one plan's calls are
split across both rate limits. The state is in state.py, prompts in prompts.py, shared helpers
in common.py.
"""

from datetime import date, timedelta
from typing import Literal

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agent.common import PlannerError, announce, ask_llm, new_id
from app.agent.prompts import (
    DAYS_PROMPT,
    FALLBACK_QUESTIONS,
    INTAKE_PROMPT,
    JOURNEY_PROMPT,
    OVERVIEW_PROMPT,
    REBALANCE_CHANGES,
    REBALANCE_PROMPT,
    REDO_DAYS_PROMPT,
    RESEARCH_PROMPT,
    describe,
    describe_research,
    describe_results,
)
from app.agent.state import TripState
from app.budget import calculate_budget
from app.schemas import (
    Accommodation,
    BudgetBreakdown,
    Change,
    CheckedField,
    Currency,
    DayPlan,
    DayPlans,
    Intake,
    Itinerary,
    JourneyTime,
    PlanItem,
    Question,
    RebalancedPlan,
    Research,
    TripDetails,
    TripOutline,
    TripOverview,
    TripPlan,
    TripRequest,
)
from app.tools import tavily

# ---- Intake: what does the user want, and what's still missing? ----
#
# intake_node works in three steps:
#   1. read_request()     the model reads the conversation                → Intake
#   2. check_trip()       Python merges it with Trip details and checks it  → TripRequest, or problems
#   3. questions_to_ask() one question per problem, plus the model's own questions
#   4. change_of()        for a planned trip: how much of the plan the message changes
# Then it asks, answers without re-planning, or hands the trip to the planning steps.

# Intake reads only the latest messages, so long conversations don't grow its cost.
RECENT_MESSAGES = 20

# The model's own questions get one round per trip, of at most this many questions.
MAX_EXTRA_QUESTIONS = 3
EXTRA = "extra"  # their fields are extra-1, extra-2, ...; Python's checks use CheckedField names

# A day has about this many hours for travelling or seeing places. A trip that leaves less than
# MIN_HOURS_THERE at the destination gets the journey question. Looked-up times are off by a few
# hours either way, so only clear cases are asked about (a 2-day Murree weekend isn't one).
HOURS_PER_DAY = 12
MIN_HOURS_THERE = 6
# A looked-up journey longer than this is a misreading, e.g. a "7-day road trip" taken as travel time.
MAX_JOURNEY_HOURS = 48

# TripRequest validation errors, by the question that fixes them. Model-level errors are about dates.
FIELD_OF_ERROR: dict[str, CheckedField] = {
    "destination": "destination",
    "start_date": "dates",
    "end_date": "dates",
    "travelers": "travelers",
    "budget": "budget",
}


# -- Step 1: the model reads the conversation --


def calendar_for(today: date) -> str:
    """Reference dates for phrases like "next week", worked out here: models miscount days."""
    monday = today - timedelta(days=today.weekday())
    saturday = monday + timedelta(days=5)
    next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    month_after = (next_month + timedelta(days=32)).replace(day=1)
    lines = [
        f"Today: {today:%A} {today}",
        f"Tomorrow: {today + timedelta(days=1)}",
        # On a Sunday, this weekend is just today: Saturday is already past.
        f"This weekend: {max(saturday, today)} to {saturday + timedelta(days=1)}",
        f"Next week: Monday {monday + timedelta(days=7)} to Sunday {monday + timedelta(days=13)}",
        f"Next weekend: {saturday + timedelta(days=7)} to {saturday + timedelta(days=8)}",
        f"Next month ({next_month:%B}): {next_month} to {month_after - timedelta(days=1)}",
    ]
    return "\n".join(f"- {line}" for line in lines)


def transcript(messages: list[AnyMessage]) -> str:
    return "\n".join(
        f"{'User' if isinstance(m, HumanMessage) else 'Agent'}: {m.content}" for m in messages
    )


def conversation(state: TripState) -> str:
    """The latest messages, after the trip as last planned when there is one. Without it, the model
    re-reads every value each turn and can change ones the user didn't ("end of November" moved)."""
    messages = state["messages"]
    recent = transcript(messages[-RECENT_MESSAGES:])
    if "trip" not in state:
        return recent
    trip = state["trip"]
    summary = describe(trip)
    if trip.budget_is_estimate:
        summary += "\nThe budget is your estimate of the minimum this trip needs."
    left_out = "(Earlier messages left out.) " if len(messages) > RECENT_MESSAGES else ""
    return f"{left_out}The trip as last planned:\n{summary}\n\nThe conversation:\n{recent}"


def describe_details(details: TripDetails) -> str:
    fixed = {
        "destination": details.destination,
        "start date": details.start_date,
        "end date": details.end_date,
        "travelers": details.travelers,
        "budget": details.budget,
    }
    known = "; ".join(f"{name}: {value}" for name, value in fixed.items() if value)
    return f"\nThe user fixed these in Trip details. Use them and don't ask about them: {known}." if known else ""


def read_request(state: TripState, details: TripDetails, currency: Currency, today: date) -> Intake:
    # Groq first: in testing it read requests correctly in ~1 s, while Gemini took ~8 s and
    # guessed values the user hadn't given.
    prompt = INTAKE_PROMPT.format(
        calendar=calendar_for(today),
        currency=currency,
        max_extra=MAX_EXTRA_QUESTIONS,
        fixed=describe_details(details),
    )
    return ask_llm(
        Intake,
        [SystemMessage(prompt), HumanMessage(conversation(state))],
        "The planner couldn't read your message right now. Try again.",
        primary="groq",
        fallback="gemini",
    )


# -- Step 2: Python checks the trip --


def parse_date(text: str) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def choose_budget(
    intake: Intake,
    details: TripDetails,
    destination: str,
    budget_asked: bool,
    previous: TripRequest | None,
) -> tuple[float, bool]:
    """The budget to plan with, and whether it's the model's estimate of the minimum (0 = ask).

    The user is always asked for a budget first. The model's estimate is accepted only after that
    (the answer gave no usable amount), or when changing a plan already built on an estimate. It
    never replaces an amount the user gave for this trip ("make it cheaper" can read as "cheapest")."""
    if details.budget:
        return details.budget, False
    if not intake.budget_is_estimate:
        return intake.budget, False
    planned_before = previous is not None and previous.destination.lower() == destination.lower()
    if planned_before and not previous.budget_is_estimate:
        return previous.budget, False
    if budget_asked or planned_before:
        return intake.budget, True
    return 0, False  # not asked for this trip yet: ask before estimating


def leaves_no_time(trip: TripRequest) -> bool:
    """True when getting there and back leaves almost no time at the destination."""
    return trip.days * HOURS_PER_DAY - 2 * trip.journey_hours < MIN_HOURS_THERE


def travel_mode(transport: str) -> str:
    text = transport.lower()
    if any(word in text for word in ("fly", "flight", "plane")):
        return "by air"
    return "by train" if "train" in text else "by road"


def look_up_journey(origin: str, destination: str, transport: str, state: TripState) -> tuple[str, JourneyTime | None]:
    """The real travel time from the web, for a route like "lahore to skardu by road", once per route.
    None without Tavily, before the route is known, or when the lookup fails or names no source:
    then the model's own estimate is used."""
    if not (origin and destination and tavily.configured()):
        return "", None
    route = f"{origin} to {destination} {travel_mode(transport)}".lower()
    if state.get("journey_route") == route:
        return route, state.get("journey")
    try:
        mode = travel_mode(transport)
        how_long = "flight time" if mode == "by air" else "train journey time" if mode == "by train" else "driving time"
        results = tavily.search(f"{origin} to {destination} {mode} {how_long} hours")
        found = ask_llm(
            JourneyTime,
            [SystemMessage(JOURNEY_PROMPT.format(route=route)), HumanMessage(describe_results(results))],
            "The travel time lookup failed.",
            primary="groq",
            fallback="gemini",
        )
    except Exception:
        return route, None
    if not 0 < found.hours <= MAX_JOURNEY_HOURS or found.source_url not in {r.url for r in results}:
        return route, None
    return route, found


def check_trip(
    intake: Intake,
    details: TripDetails,
    currency: Currency,
    today: date,
    asked: set[str],
    previous: TripRequest | None,
    journey: JourneyTime | None,
) -> tuple[TripRequest | None, dict[CheckedField, str]]:
    """The trip as the model read it, with the user's Trip details winning, and the travel time
    from the web when it was looked up. Returns the checked trip, or the problems:
    field -> reason ("" when the value is just missing)."""
    destination = details.destination.strip() or intake.destination.strip()
    start = details.start_date or parse_date(intake.start_date)
    end = details.end_date or parse_date(intake.end_date)
    travelers = details.travelers or intake.travelers
    budget, estimated = choose_budget(intake, details, destination, "budget" in asked, previous)

    known: dict[CheckedField, bool] = {
        "destination": bool(destination),
        "dates": bool(start and end),
        "travelers": travelers >= 1,
        "budget": budget > 0,
    }
    missing = {field: "" for field, ok in known.items() if not ok}
    if missing:
        return None, missing

    try:
        trip = TripRequest.model_validate(
            {
                "destination": destination,
                "start_date": start,
                "end_date": end,
                "travelers": travelers,
                "budget": budget,
                "currency": currency,
                "origin": intake.origin.strip()[:100],
                "transport": intake.transport[:300],
                "journey_hours": journey.hours if journey else max(intake.journey_hours, 0),
                "journey_source": journey.source_url if journey else "",
                "preferences": intake.preferences[:500],
                "budget_is_estimate": estimated,
                "spend_less": intake.spend_less,
            },
            context={"today": today},  # "in the past" means before the user's today
        )
    except ValidationError as exc:
        invalid: dict[CheckedField, str] = {}
        for error in exc.errors():
            field = FIELD_OF_ERROR.get(str(error["loc"][0]) if error["loc"] else "", "dates")
            invalid[field] = error["msg"].removeprefix("Value error, ")
        return None, invalid

    # Asked once. After the answer, or once a plan for this destination and length was made, the
    # user has decided, and planning gives the journey its own days.
    seen = previous is not None and previous.destination.lower() == trip.destination.lower() and previous.days == trip.days
    if leaves_no_time(trip) and not ("journey" in asked or seen):
        days = f"{trip.days} day{'s' if trip.days > 1 else ''}"
        if trip.journey_source:  # looked up on the web, so the hours can be quoted
            reason = f"Getting from {trip.origin} to {trip.destination} takes about {trip.journey_hours:.0f} hours each way"
        else:  # the model's guess: too rough to quote
            reason = f"{trip.destination} is a long way to travel"
        return None, {"journey": f"{reason}, so {days} would leave almost no time there"}
    return trip, {}


# -- Step 3: what to ask --


def asked_since_last_plan(messages: list[AnyMessage]) -> set[str]:
    """The fields of every question asked about the trip being worked out now."""
    asked: set[str] = set()
    for message in reversed(messages):
        if not isinstance(message, AIMessage):
            continue
        if "plan" in message.additional_kwargs:
            break
        asked.update(q["field"] for q in message.additional_kwargs.get("questions", []))
    return asked


def questions_to_ask(
    problems: dict[CheckedField, str],
    intake: Intake,
    currency: Currency,
    extras_allowed: bool,
) -> list[Question]:
    """A question for each problem, in the model's words when it wrote one (invalid values say why),
    then the model's own questions when it may still ask them."""
    written = {q.field: q.text for q in intake.questions if q.text.strip()}
    questions = []
    for field, reason in problems.items():
        text = written.get(field) or FALLBACK_QUESTIONS[field].format(currency=currency)
        questions.append(Question(field=field, text=f"{reason.rstrip('.')}. {text}" if reason else text))

    if extras_allowed:
        extras = [text.strip() for text in intake.extra_questions if text.strip()]
        for n, text in enumerate(extras[:MAX_EXTRA_QUESTIONS], start=1):
            questions.append(Question(field=f"{EXTRA}-{n}", text=text))
    return questions


def same_trip(a: TripRequest | None, b: TripRequest, ignore: tuple[str, ...] = ()) -> bool:
    # These are the model's reading of the chat, redone each turn, so only the hard values count.
    readings = {"origin", "transport", "journey_hours", "journey_source", "preferences", "spend_less", *ignore}
    return a is not None and a.model_dump(exclude=readings) == b.model_dump(exclude=readings)


# -- Step 4: how much of an existing plan to redo --

# A plan should use 80-100% of the budget; "make it cheaper" must cost at most 85% of the current plan.
MIN_BUDGET_USE = 0.8
CHEAPER_SHARE = 0.85


def change_of(intake: Intake, trip: TripRequest, state: TripState) -> Change:
    """The model's reading of the change, checked against what actually changed in the trip."""
    previous = state.get("trip")
    if "days" not in state:
        return "new"
    if intake.change == "days":
        numbers = set(intake.days_to_change)
        if numbers and numbers <= set(range(1, trip.days + 1)) and same_trip(previous, trip):
            return "days"
    if intake.change in ("cheaper", "budget") and same_trip(previous, trip, ignore=("budget",)):
        return intake.change
    return "new"


def spend_range(
    trip: TripRequest, change: Change, asked_cheaper: bool, current: BudgetBreakdown | None
) -> tuple[float, float]:
    """What the plan may cost, lowest to highest. A new plan or budget should use most of the budget,
    unless the budget is only a ceiling; a request to spend less must come in clearly under the
    current plan, even with other changes; and changing some days never upgrades the rest."""
    high = trip.budget
    if asked_cheaper and current:
        high = min(high, current.total * CHEAPER_SHARE)
    fills_budget = change in ("new", "budget") and not (trip.budget_is_estimate or trip.spend_less)
    return (trip.budget * MIN_BUDGET_USE if fills_budget else 0.0, high)


def intake_node(state: TripState, config: RunnableConfig) -> TripState:
    announce("intake")
    details = state.get("details") or TripDetails()
    currency = state.get("currency", "PKR")
    # The user's date, sent by /api/chat with each run; the server's date when it's missing.
    today = parse_date(config["configurable"].get("today", "")) or date.today()
    asked = asked_since_last_plan(state["messages"])

    intake = read_request(state, details, currency, today)
    destination = details.destination.strip() or intake.destination.strip()
    route, journey = look_up_journey(intake.origin.strip(), destination, intake.transport, state)
    looked_up = {"journey_route": route, "journey": journey} if journey else {}  # saved for later turns
    trip, problems = check_trip(intake, details, currency, today, asked, state.get("trip"), journey)
    # The model's own questions: only on the way to a plan, and one round per trip.
    extras_allowed = intake.action == "plan" and not any(field.startswith(EXTRA) for field in asked)
    questions = questions_to_ask(problems, intake, currency, extras_allowed)

    if questions:
        message = AIMessage(
            " ".join(q.text for q in questions),
            id=new_id(),
            additional_kwargs={"questions": [q.model_dump() for q in questions]},
        )
        return {"messages": [message], **looked_up}

    # Nothing to re-plan (a thank-you, a question about the plan): just answer.
    if intake.action == "reply" and intake.reply.strip() and "budget" in state and same_trip(state.get("trip"), trip):
        return {"messages": [AIMessage(intake.reply, id=new_id())], **looked_up}

    change = change_of(intake, trip, state)
    # With other changes it's a new plan that must also cost less. The model often reads such a
    # message as "new", so spend_less switching on counts too.
    previous = state.get("trip")
    asked_cheaper = intake.change == "cheaper" or (trip.spend_less and not (previous and previous.spend_less))
    return {
        "trip": trip,
        "change": change,
        "days_to_change": sorted(set(intake.days_to_change)) if change == "days" else [],
        "spend_range": spend_range(trip, change, asked_cheaper, state.get("budget")),
        "rebalances": 0,
        "outline_change": "",
        **looked_up,
    }


def after_intake(state: TripState) -> Literal["ask", "research", "redo_days", "budget", "__end__"]:
    last = state["messages"][-1]
    if isinstance(last, AIMessage):
        return "ask" if last.additional_kwargs.get("questions") else END
    # A new plan is researched, then outlined; a change to some days redoes only those; "cheaper"
    # or a new budget goes straight to the budget check, which rebalances the plan as it is.
    return {"new": "research", "days": "redo_days"}.get(state["change"], "budget")


def ask_node(state: TripState) -> TripState:
    questions = state["messages"][-1].additional_kwargs["questions"]
    # The graph pauses here and is saved. /api/chat resumes it with Command(resume={field: answer});
    # the node then runs again from the top, and interrupt() returns those answers.
    answers: dict[str, str] = interrupt({"questions": questions})
    lines = [f"{q['text']} → {answers.get(q['field'], '').strip() or '(no answer)'}" for q in questions]
    return {"messages": [HumanMessage("\n".join(lines), id=new_id(), additional_kwargs={"answers": answers})]}


# ---- Research: what the web says about the trip ----


def research_queries(trip: TripRequest) -> list[tuple[str, bool]]:
    """(query, recent only) for each search."""
    place, year = trip.destination, trip.start_date.year
    queries = [
        (f"{place} best areas to stay hotel guesthouse price per night {year}", False),
        (f"{place} top things to do entry fee ticket price {year}", False),
        (f"{place} food prices meal cost restaurants", False),
        (f"{place} local transport taxi fare", False),
    ]
    if trip.transport and travel_mode(trip.transport) == "by road":
        queries.append((f"{trip.origin} to {place} road conditions".strip(), True))
        if any(word in trip.transport.lower() for word in ("car", "driv")):
            queries.append((f"current petrol price per litre {trip.currency}", False))
    return queries


def research_node(state: TripState) -> TripState:
    """Places to stay, sights, food and transport prices, and for road trips fuel and road
    conditions, each with its link. Optional: without Tavily, or when it finds nothing or fails,
    planning goes on from the models' own knowledge, and the plan shows its prices as estimates."""
    trip = state["trip"]
    key = f"{trip.destination}|{trip.origin}|{travel_mode(trip.transport)}|{trip.start_date:%Y-%m}".lower()
    if state.get("research_for") == key:
        return {}  # this trip was researched already (e.g. "we are 4 now")
    nothing = {"research": Research(findings=[]), "research_for": ""}
    if not tavily.configured():
        return nothing

    announce("research")
    results = tavily.search_all(research_queries(trip))
    if not results:
        return nothing
    try:
        research = ask_llm(
            Research,
            [
                SystemMessage(RESEARCH_PROMPT.format(currency=trip.currency)),
                HumanMessage(f"{describe(trip)}\n\nSearch results:\n\n{describe_results(results)}"),
            ],
            "The research step failed.",
            primary="gemini",
            fallback="groq",
        )
    except PlannerError:
        return nothing
    urls = {r.url for r in results}
    findings = [f for f in research.findings if f.source_url in urls]  # drop made-up links
    return {"research": Research(findings=findings), "research_for": key}


def research_links(state: TripState) -> set[str]:
    research = state.get("research")
    return {f.source_url for f in research.findings} if research else set()


def checked_source[T: (Accommodation, PlanItem)](piece: T, links: set[str]) -> T:
    """Keeps a piece's source link only if it's one of the research links: models make links up."""
    if not piece.source_url or piece.source_url in links:
        return piece
    return piece.model_copy(update={"source_url": ""})


def checked_days(days: list[DayPlan], links: set[str]) -> list[DayPlan]:
    return [day.model_copy(update={"items": [checked_source(i, links) for i in day.items]}) for day in days]


# ---- Planning ----


def overview_node(state: TripState) -> TripState:
    announce("overview")
    trip = state["trip"]
    request = describe(trip, state.get("budget")) + describe_research(state.get("research"))
    if state.get("outline_change"):
        request += (
            f"\n\nThe traveler saw this outline:\n{state['overview'].model_dump_json()}\n"
            f"and asked: {state['outline_change']}\nChange it as they ask, and keep the rest."
        )
    overview = ask_llm(
        TripOverview,
        [
            SystemMessage(OVERVIEW_PROMPT.format(currency=trip.currency, days=trip.days)),
            HumanMessage(request),
        ],
        "The AI planner couldn't outline your trip right now. Try again.",
        primary="gemini",
        fallback="groq",
    )
    stay = checked_source(overview.accommodation, research_links(state))
    overview = overview.model_copy(update={"accommodation": stay})
    outline = TripOutline(trip=trip, overview=overview)
    message = AIMessage(
        f"Here's the outline for your {trip.days}-day trip to {trip.destination}. "
        "Plan the days, or tell me what to change.",
        id=new_id(),
        additional_kwargs={"outline": outline.model_dump(mode="json")},
    )
    return {"overview": overview, "messages": [message]}


def check_outline_node(state: TripState) -> TripState:
    # Like ask: the graph pauses until the user approves the outline or says what to change.
    # The slow day-by-day step only runs on an outline the user is happy with.
    answers: dict[str, str] = interrupt({"outline": True})
    change = answers.get("outline", "").strip()
    message = HumanMessage(change or "Plan the days.", id=new_id(), additional_kwargs={"answers": {"outline": change}})
    return {"messages": [message], "outline_change": change}


def after_outline(state: TripState) -> Literal["overview", "days"]:
    return "overview" if state.get("outline_change") else "days"


# If the stay takes (nearly) all of the budget, the days still get this share to plan with;
# the budget step then reports the plan as over budget.
MIN_DAY_SHARE = 1 / 3


def days_node(state: TripState) -> TripState:
    announce("days")
    trip, overview = state["trip"], state["overview"]
    _, most = spending_limits(state)  # the budget, or less when the user asked for a cheaper plan
    stay_cost = overview.accommodation.nightly_cost * trip.nights
    spend = max(most - stay_cost, most * MIN_DAY_SHARE)
    themes = "\n".join(f"Day {t.day}: {t.title}" for t in overview.day_themes[: trip.days])
    messages: list[AnyMessage] = [
        SystemMessage(DAYS_PROMPT.format(currency=trip.currency, days=trip.days, spend=spend)),
        HumanMessage(
            f"{describe(trip, state.get('budget'))}\nStaying in: {overview.accommodation.area}\n\nDays:\n{themes}"
            + describe_research(state.get("research"))
        ),
    ]

    # Groq occasionally skips days (more often when asked to cut costs). The second try shows the
    # model its short answer and says what went wrong; the third goes to Gemini, which returned
    # complete days in testing.
    for primary, fallback in [("groq", "gemini"), ("groq", "gemini"), ("gemini", "groq")]:
        result = ask_llm(
            DayPlans,
            messages,
            "The AI planner couldn't fill in your days right now. Try again.",
            primary=primary,
            fallback=fallback,
        )
        if len(result.days) >= trip.days:
            return {"days": checked_days(result.days[: trip.days], research_links(state))}  # drop extra days
        messages += [
            AIMessage(result.model_dump_json()),
            HumanMessage(
                f"You returned {len(result.days)} days. Return all {trip.days} days, numbered 1 to {trip.days}."
            ),
        ]
    raise PlannerError("The AI planner returned an incomplete plan. Try again.")


def redo_days_node(state: TripState) -> TripState:
    announce("redo_days")
    trip, overview = state["trip"], state["overview"]
    numbers = state["days_to_change"]
    request = state["messages"][-1].content  # the user's message that asked for the change
    messages: list[AnyMessage] = [
        SystemMessage(REDO_DAYS_PROMPT.format(currency=trip.currency, numbers=", ".join(map(str, numbers)))),
        HumanMessage(
            f"{describe(trip)}\nStaying in: {overview.accommodation.area}\n\n"
            f"The plan:\n{DayPlans(days=state['days']).model_dump_json()}\n\nThe traveler asks: {request}"
            + describe_research(state.get("research"))
        ),
    ]
    result = ask_llm(
        DayPlans,
        messages,
        "The AI planner couldn't change those days. Try again.",
        primary="groq",
        fallback="gemini",
    )
    redone = {day.day: day for day in checked_days(result.days, research_links(state)) if day.day in numbers}
    if len(redone) < len(numbers):
        raise PlannerError("The AI planner couldn't change those days. Try again.")
    return {"days": [redone.get(day.day, day) for day in state["days"]]}


def budget_node(state: TripState) -> TripState:
    announce("budget")
    return {
        "budget": calculate_budget(state["trip"], state["overview"].accommodation, state["days"])
    }


# ---- Rebalance: move the plan's costs into its spending range ----

# Rebalancing aims at 90% of the most the plan may cost, at most twice per plan.
REBALANCE_TARGET = 0.9
MAX_REBALANCES = 2


def spending_limits(state: TripState) -> tuple[float, float]:
    # Plans saved before spend_range existed may only spend up to the budget.
    low, high = state.get("spend_range") or (0.0, state["trip"].budget)
    return low, high


def budget_gap(state: TripState) -> Literal["under", "over"] | None:
    """Whether the plan costs less or more than spend_range allows; None when it's in range."""
    low, high = spending_limits(state)
    total = state["budget"].total
    if total > high:
        return "over"
    if total < low:
        return "under"
    return None


def after_budget(state: TripState) -> Literal["rebalance", "reply"]:
    if budget_gap(state) and state.get("rebalances", 0) < MAX_REBALANCES:
        return "rebalance"
    return "reply"


def plan_fit(total: float, high: float) -> tuple[bool, float]:
    """For comparing plans, lower is better: within the limit beats over it, then closer to the target."""
    return total > high, abs(total - high * REBALANCE_TARGET)


def rebalance_node(state: TripState) -> TripState:
    announce("rebalance")
    trip, overview, budget = state["trip"], state["overview"], state["budget"]
    _, high = spending_limits(state)
    target = round(high * REBALANCE_TARGET)
    change = REBALANCE_CHANGES[budget_gap(state)].format(gap=abs(target - budget.total), currency=trip.currency)
    current = RebalancedPlan(accommodation=overview.accommodation, days=state["days"])
    messages: list[AnyMessage] = [
        SystemMessage(
            REBALANCE_PROMPT.format(
                currency=trip.currency,
                days=trip.days,
                total=budget.total,
                target=target,
                change=change,
            )
        ),
        HumanMessage(
            f"{describe(trip)}\n\nCosts now: stay {budget.accommodation:g}, food {budget.food:g}, "
            f"activities {budget.activities:g}, transport {budget.transport:g}.\n\n"
            f"The plan:\n{current.model_dump_json()}" + describe_research(state.get("research"))
        ),
    ]
    passes = state.get("rebalances", 0) + 1

    # Gemini first: it rewrites all the days, and Gemini returned complete days in testing.
    # The plan is already usable, so a failed answer, or one that misses some days or fits the
    # budget worse (models overshoot), keeps the plan as it is.
    try:
        result = ask_llm(
            RebalancedPlan,
            messages,
            "The AI planner couldn't rebalance your plan.",
            primary="gemini",
            fallback="groq",
        )
    except PlannerError:
        return {"rebalances": passes}
    links = research_links(state)
    stay, days = checked_source(result.accommodation, links), checked_days(result.days[: trip.days], links)
    new_total = calculate_budget(trip, stay, days).total
    if len(days) < trip.days or plan_fit(new_total, high) >= plan_fit(budget.total, high):
        return {"rebalances": passes}
    return {
        "rebalances": passes,
        "overview": overview.model_copy(update={"accommodation": stay}),
        "days": days,
    }


def reply_node(state: TripState) -> TripState:
    trip, overview, budget = state["trip"], state["overview"], state["budget"]
    plan = TripPlan(
        trip=trip,
        itinerary=Itinerary(
            summary=overview.summary,
            accommodation=overview.accommodation,
            days=state["days"],
            tips=overview.tips,
        ),
        budget=budget,
    )

    def money(amount: float) -> str:
        return f"{trip.currency} {amount:,.0f}"

    people = f"{trip.travelers} {'person' if trip.travelers == 1 else 'people'}"
    text = f"Here's your {trip.days}-day plan for {trip.destination} for {people}."
    if state.get("change") == "days":
        numbers = state["days_to_change"]
        text = f"I've changed day{'s' if len(numbers) > 1 else ''} {', '.join(map(str, numbers))}."
    if state.get("change") == "cheaper" and budget_gap(state) == "over":
        text += " I couldn't make it much cheaper without dropping the main parts of the trip."
    if trip.budget_is_estimate:
        text += f" You didn't give a budget, so I planned around the minimum this trip needs: about {money(trip.budget)}."
    elif budget.over_budget:
        text += f" It comes to about {money(budget.total)}, over your {money(trip.budget)} budget."
    else:
        text += f" It comes to about {money(budget.total)} of your {money(trip.budget)} budget."
    return {"messages": [AIMessage(text, id=new_id(), additional_kwargs={"plan": plan.model_dump(mode="json")})]}


def build_graph(checkpointer):
    graph = StateGraph(TripState)

    graph.add_node("intake", intake_node)
    graph.add_node("ask", ask_node)
    graph.add_node("research", research_node)
    graph.add_node("overview", overview_node)
    graph.add_node("check_outline", check_outline_node)
    graph.add_node("days", days_node)
    graph.add_node("redo_days", redo_days_node)
    graph.add_node("budget", budget_node)
    graph.add_node("rebalance", rebalance_node)
    graph.add_node("reply", reply_node)

    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", after_intake)
    graph.add_edge("ask", "intake")
    graph.add_edge("research", "overview")
    graph.add_edge("overview", "check_outline")
    graph.add_conditional_edges("check_outline", after_outline)
    graph.add_edge("days", "budget")
    graph.add_edge("redo_days", "budget")
    graph.add_conditional_edges("budget", after_budget)
    graph.add_edge("rebalance", "budget")
    graph.add_edge("reply", END)

    return graph.compile(checkpointer=checkpointer)

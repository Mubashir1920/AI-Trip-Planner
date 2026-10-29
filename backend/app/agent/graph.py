"""The chat graph: intake → (ask ↺ intake) → overview → days → budget → reply.

intake reads the conversation and works out the trip. It asks about every required value that is
missing or invalid, and the model can add a few questions of its own (how they travel, where from,
who's going). ask pauses the graph (interrupt) until the user answers, and intake runs again.
Once the trip is complete, the planning steps run: overview (Gemini) → days (Groq) → budget
(Python), and reply posts the plan into the conversation.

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
from app.agent.prompts import DAYS_PROMPT, FALLBACK_QUESTIONS, INTAKE_PROMPT, OVERVIEW_PROMPT, describe
from app.agent.state import TripState
from app.budget import calculate_budget
from app.schemas import (
    Currency,
    DayPlans,
    Intake,
    Itinerary,
    Question,
    RequiredField,
    TripDetails,
    TripOverview,
    TripPlan,
    TripRequest,
)

# ---- Intake: what does the user want, and what's still missing? ----
#
# intake_node works in three steps:
#   1. read_request()     the model reads the conversation                → Intake
#   2. check_trip()       Python merges it with Trip details, validates it → TripRequest, or problems
#   3. questions_to_ask() one question per problem, plus the model's own questions
# Then it asks, answers without re-planning, or hands the trip to the planning steps.

# Intake reads only the latest messages, so long conversations don't grow its cost.
RECENT_MESSAGES = 20

# The model's own questions get one round per trip, of at most this many questions.
MAX_EXTRA_QUESTIONS = 3
EXTRA = "extra"  # their fields are extra-1, extra-2, ...; the required ones are RequiredField names

# TripRequest validation errors, by the question that fixes them. Model-level errors are about dates.
FIELD_OF_ERROR: dict[str, RequiredField] = {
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
    """The latest messages; when older ones are left out, the last planned trip stands in for them."""
    messages = state["messages"]
    recent = transcript(messages[-RECENT_MESSAGES:])
    if len(messages) <= RECENT_MESSAGES or "trip" not in state:
        return recent
    trip = state["trip"]
    summary = describe(trip)
    if trip.budget_is_estimate:
        summary += "\nThe budget is your estimate of the minimum this trip needs."
    return f"(Earlier messages left out.) The trip as last planned:\n{summary}\n\n{recent}"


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
    (the answer gave no usable amount), or when changing a plan already built on an estimate."""
    if details.budget:
        return details.budget, False
    if not intake.budget_is_estimate:
        return intake.budget, False
    kept_estimate = (
        previous is not None
        and previous.budget_is_estimate
        and previous.destination.lower() == destination.lower()
    )
    if budget_asked or kept_estimate:
        return intake.budget, True
    return 0, False  # not asked for this trip yet: ask before estimating


def check_trip(
    intake: Intake,
    details: TripDetails,
    currency: Currency,
    today: date,
    budget_asked: bool,
    previous: TripRequest | None,
) -> tuple[TripRequest | None, dict[RequiredField, str]]:
    """The trip as the model read it, with the user's Trip details winning.
    Returns the valid trip, or the problems: field -> reason ("" when the value is just missing)."""
    destination = details.destination.strip() or intake.destination.strip()
    start = details.start_date or parse_date(intake.start_date)
    end = details.end_date or parse_date(intake.end_date)
    travelers = details.travelers or intake.travelers
    budget, estimated = choose_budget(intake, details, destination, budget_asked, previous)

    known: dict[RequiredField, bool] = {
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
                "transport": intake.transport[:300],
                "preferences": intake.preferences[:500],
                "budget_is_estimate": estimated,
            },
            context={"today": today},  # "in the past" means before the user's today
        )
    except ValidationError as exc:
        invalid: dict[RequiredField, str] = {}
        for error in exc.errors():
            field = FIELD_OF_ERROR.get(str(error["loc"][0]) if error["loc"] else "", "dates")
            invalid[field] = error["msg"].removeprefix("Value error, ")
        return None, invalid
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
    problems: dict[RequiredField, str],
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


def same_trip(a: TripRequest | None, b: TripRequest) -> bool:
    # Transport and preferences are rewritten by the model each turn, so only the hard values count.
    free_text = {"transport", "preferences"}
    return a is not None and a.model_dump(exclude=free_text) == b.model_dump(exclude=free_text)


def intake_node(state: TripState, config: RunnableConfig) -> TripState:
    announce("intake")
    details = state.get("details") or TripDetails()
    currency = state.get("currency", "PKR")
    # The user's date, sent by /api/chat with each run; the server's date when it's missing.
    today = parse_date(config["configurable"].get("today", "")) or date.today()
    asked = asked_since_last_plan(state["messages"])

    intake = read_request(state, details, currency, today)
    trip, problems = check_trip(intake, details, currency, today, "budget" in asked, state.get("trip"))
    # The model's own questions: only on the way to a plan, and one round per trip.
    extras_allowed = intake.action == "plan" and not any(field.startswith(EXTRA) for field in asked)
    questions = questions_to_ask(problems, intake, currency, extras_allowed)

    if questions:
        message = AIMessage(
            " ".join(q.text for q in questions),
            id=new_id(),
            additional_kwargs={"questions": [q.model_dump() for q in questions]},
        )
        return {"messages": [message]}

    # Nothing to re-plan (a thank-you, a question about the plan): just answer.
    if intake.action == "reply" and intake.reply.strip() and "budget" in state and same_trip(state.get("trip"), trip):
        return {"messages": [AIMessage(intake.reply, id=new_id())]}
    return {"trip": trip}


def after_intake(state: TripState) -> Literal["ask", "overview", "__end__"]:
    last = state["messages"][-1]
    if isinstance(last, AIMessage):
        return "ask" if last.additional_kwargs.get("questions") else END
    return "overview"


def ask_node(state: TripState) -> TripState:
    questions = state["messages"][-1].additional_kwargs["questions"]
    # The graph pauses here and is saved. /api/chat resumes it with Command(resume={field: answer});
    # the node then runs again from the top, and interrupt() returns those answers.
    answers: dict[str, str] = interrupt({"questions": questions})
    lines = [f"{q['text']} → {answers.get(q['field'], '').strip() or '(no answer)'}" for q in questions]
    return {"messages": [HumanMessage("\n".join(lines), id=new_id(), additional_kwargs={"answers": answers})]}


# ---- Planning ----


def overview_node(state: TripState) -> TripState:
    announce("overview")
    trip = state["trip"]
    overview = ask_llm(
        TripOverview,
        [
            SystemMessage(OVERVIEW_PROMPT.format(currency=trip.currency, days=trip.days)),
            HumanMessage(describe(trip, state.get("budget"))),
        ],
        "The AI planner couldn't outline your trip right now. Try again.",
        primary="gemini",
        fallback="groq",
    )
    return {"overview": overview}


# If the stay takes (nearly) all of the budget, the days still get this share to plan with;
# the budget step then reports the plan as over budget.
MIN_DAY_SHARE = 1 / 3


def days_node(state: TripState) -> TripState:
    announce("days")
    trip, overview = state["trip"], state["overview"]
    stay_cost = overview.accommodation.nightly_cost * trip.nights
    spend = max(trip.budget - stay_cost, trip.budget * MIN_DAY_SHARE)
    themes = "\n".join(f"Day {t.day}: {t.title}" for t in overview.day_themes[: trip.days])
    messages: list[AnyMessage] = [
        SystemMessage(DAYS_PROMPT.format(currency=trip.currency, days=trip.days, spend=spend)),
        HumanMessage(
            f"{describe(trip, state.get('budget'))}\nStaying in: {overview.accommodation.area}\n\nDays:\n{themes}"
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
            return {"days": result.days[: trip.days]}  # drop any extra days
        messages += [
            AIMessage(result.model_dump_json()),
            HumanMessage(
                f"You returned {len(result.days)} days. Return all {trip.days} days, numbered 1 to {trip.days}."
            ),
        ]
    raise PlannerError("The AI planner returned an incomplete plan. Try again.")


def budget_node(state: TripState) -> TripState:
    announce("budget")
    return {
        "budget": calculate_budget(state["trip"], state["overview"].accommodation, state["days"])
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
    graph.add_node("overview", overview_node)
    graph.add_node("days", days_node)
    graph.add_node("budget", budget_node)
    graph.add_node("reply", reply_node)

    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", after_intake)
    graph.add_edge("ask", "intake")
    graph.add_edge("overview", "days")
    graph.add_edge("days", "budget")
    graph.add_edge("budget", "reply")
    graph.add_edge("reply", END)

    return graph.compile(checkpointer=checkpointer)

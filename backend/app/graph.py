"""The chat graph: intake → (ask ↺ intake) → overview → days → budget → reply.

intake reads the conversation and works out the trip. If something required is missing or
invalid, ask pauses the graph (interrupt) until the user answers, and intake runs again.
Once the trip is complete, the planning steps run: overview (Gemini) → days (Groq) → budget
(Python), and reply posts the plan into the conversation.

Each LLM step uses a primary provider and falls back to the other one, so one plan's calls are
split across both rate limits. Each node returns only the state keys it changes; LangGraph merges
them, and the checkpointer saves the state after every step, per conversation (thread_id).
"""

from datetime import date
from typing import Annotated, Literal, TypedDict
from uuid import uuid4

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt
from pydantic import ValidationError

from app.budget import calculate_budget
from app.llm import structured_llm
from app.schemas import (
    BudgetBreakdown,
    Currency,
    DayPlan,
    DayPlans,
    Intake,
    Itinerary,
    Question,
    QuestionField,
    TripDetails,
    TripOverview,
    TripPlan,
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


class PlannerError(Exception):
    """The planner couldn't finish a step; the message is safe to show users."""


def new_id() -> str:
    # Messages get ids up front so streamed and reloaded messages match in the UI.
    return str(uuid4())


# Steps shown in the activity panel while the graph runs.
STEP_LABELS = {
    "intake": "Reading your message",
    "overview": "Outlining your trip",
    "days": "Planning each day",
    "budget": "Adding up the budget",
}


def announce(step: str) -> None:
    """Tell the browser which step is running (/api/chat sends it as a "step" event)."""
    get_stream_writer()({"id": step, "label": STEP_LABELS[step]})


# ---- Intake: what does the user want, and what's still missing? ----

INTAKE_PROMPT = """You are the intake step of a trip planner. Today is {today}.
Read the conversation and work out the trip so far. For each value, use the latest thing the user said.
- Amounts are in {currency}. If the user gives an amount in another currency, convert it to {currency} at a rough current rate.
- Resolve dates like "next month" or "for 5 days" using today's date. If you know the length but not when, leave both dates empty.
- Count travelers including the user ("me and my wife" is 2).
- The budget is the total for the whole group: stay, food, activities and local transport, not flights.
  If the user wants the cheapest possible trip, or the agent already asked for the budget and the answer gave no
  usable amount (blank, "not sure", "cheap"), set the budget to the minimum realistic total for this destination,
  length and group, and set budget_is_estimate to true. Keep an estimate made earlier unless the user gives an amount.
- Ask only about destination, dates, travelers and budget, and only when still unknown. Write each question
  yourself, short and friendly. Never offer choices or example amounts. When asking for the budget, mention
  {currency} and that you'll plan for the minimum the trip needs if they're not sure.{fixed}"""

# Used when the model leaves out a question for something that's missing.
FALLBACK_QUESTIONS: dict[QuestionField, str] = {
    "destination": "Where would you like to go?",
    "dates": "When are you going, and for how many days?",
    "travelers": "How many people are traveling, including you?",
    "budget": "What's your total budget in {currency}? If you're not sure, I'll plan for the minimum the trip needs.",
}

# TripRequest validation errors, by the question that fixes them. Model-level errors are about dates.
FIELD_OF_ERROR: dict[str, QuestionField] = {
    "destination": "destination",
    "start_date": "dates",
    "end_date": "dates",
    "travelers": "travelers",
    "budget": "budget",
}


def transcript(messages: list[AnyMessage]) -> str:
    return "\n".join(
        f"{'User' if isinstance(m, HumanMessage) else 'Agent'}: {m.content}" for m in messages
    )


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


def parse_date(text: str) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def asked_about(messages: list[AnyMessage], field: QuestionField) -> bool:
    return any(
        q["field"] == field
        for m in messages
        if isinstance(m, AIMessage)
        for q in m.additional_kwargs.get("questions", [])
    )


def build_trip(
    intake: Intake, details: TripDetails, currency: Currency, budget_asked: bool
) -> tuple[TripRequest | None, dict[QuestionField, str]]:
    """Merge the conversation with the user's fixed Trip details (which win).
    Returns the checked trip, or what's missing or invalid: field -> reason ("" when just missing)."""
    destination = details.destination.strip() or intake.destination.strip()
    start = details.start_date or parse_date(intake.start_date)
    end = details.end_date or parse_date(intake.end_date)
    travelers = details.travelers or intake.travelers
    # The user is always asked for a budget first; the minimum-budget estimate is only a fallback
    # for an answer that didn't give a usable amount.
    estimated = intake.budget_is_estimate and not details.budget
    budget = details.budget or (0 if estimated and not budget_asked else intake.budget)

    problems: dict[QuestionField, str] = {}
    if not destination:
        problems["destination"] = ""
    if not (start and end):
        problems["dates"] = ""
    if travelers < 1:
        problems["travelers"] = ""
    if budget <= 0:
        problems["budget"] = ""
    if problems:
        return None, problems

    try:
        trip = TripRequest(
            destination=destination,
            start_date=start,
            end_date=end,
            travelers=travelers,
            budget=budget,
            currency=currency,
            preferences=intake.preferences[:500],
            budget_is_estimate=estimated,
        )
    except ValidationError as exc:
        for error in exc.errors():
            field = FIELD_OF_ERROR.get(str(error["loc"][0]) if error["loc"] else "", "dates")
            problems[field] = error["msg"].removeprefix("Value error, ")
        return None, problems
    return trip, {}


def ask_for(problems: dict[QuestionField, str], intake: Intake, currency: Currency) -> list[Question]:
    """One question per problem, in the model's words when it wrote one; invalid values say why."""
    written = {q.field: q.text for q in intake.questions if q.text.strip()}
    questions = []
    for field, reason in problems.items():
        text = written.get(field) or FALLBACK_QUESTIONS[field].format(currency=currency)
        questions.append(Question(field=field, text=f"{reason.rstrip('.')}. {text}" if reason else text))
    return questions


def same_trip(a: TripRequest | None, b: TripRequest) -> bool:
    # Preferences are rewritten by the model each turn, so only the hard values are compared.
    return a is not None and a.model_dump(exclude={"preferences"}) == b.model_dump(exclude={"preferences"})


def intake_node(state: TripState) -> TripState:
    announce("intake")
    details = state.get("details") or TripDetails()
    currency = state.get("currency", "PKR")
    # Groq first: in testing it read requests correctly in ~1 s, while Gemini took ~8 s and
    # guessed values the user hadn't given.
    llm = structured_llm(Intake, primary="groq", fallback="gemini")
    try:
        intake: Intake = llm.invoke(
            [
                SystemMessage(
                    INTAKE_PROMPT.format(
                        today=f"{date.today():%A %d %B %Y}",
                        currency=currency,
                        fixed=describe_details(details),
                    )
                ),
                HumanMessage(transcript(state["messages"])),
            ]
        )
    except Exception as exc:
        raise PlannerError("The planner couldn't read your message right now. Try again.") from exc

    trip, problems = build_trip(intake, details, currency, asked_about(state["messages"], "budget"))
    if problems:
        questions = ask_for(problems, intake, currency)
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

BASE_RULES = """You are a practical, budget-conscious travel planner.
- All costs are estimates for the WHOLE group, in {currency}.
- The budget covers accommodation, food, activities and local transport only.
  It does NOT cover flights or travel to the destination.
- Follow the traveler's preferences and requests when given.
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


def describe(trip: TripRequest, previous: BudgetBreakdown | None = None) -> str:
    lines = [
        f"Destination: {trip.destination}",
        f"Dates: {trip.start_date} to {trip.end_date} ({trip.days} days, {trip.nights} nights)",
        f"Travelers: {trip.travelers}",
        f"Total budget: {trip.budget:g} {trip.currency}",
    ]
    if trip.preferences:
        lines.append(f"Preferences: {trip.preferences}")
    if previous:
        # Gives "make it cheaper" (or pricier) something to compare against.
        lines.append(
            f"The previous plan in this conversation cost about {previous.total:g} {trip.currency}. "
            "If the traveler asks for a cheaper or pricier trip, aim clearly below or above it."
        )
    return "\n".join(lines)


def overview_node(state: TripState) -> TripState:
    announce("overview")
    trip = state["trip"]
    llm = structured_llm(TripOverview, primary="gemini", fallback="groq")
    try:
        overview: TripOverview = llm.invoke(
            [
                SystemMessage(OVERVIEW_PROMPT.format(currency=trip.currency, days=trip.days)),
                HumanMessage(describe(trip, state.get("budget"))),
            ]
        )
    except Exception as exc:
        raise PlannerError("The AI planner couldn't outline your trip right now. Try again.") from exc
    return {"overview": overview}


def days_node(state: TripState) -> TripState:
    announce("days")
    trip, overview = state["trip"], state["overview"]
    stay_cost = overview.accommodation.nightly_cost * trip.nights
    themes = "\n".join(f"Day {t.day}: {t.title}" for t in overview.day_themes[: trip.days])
    messages = [
        SystemMessage(
            DAYS_PROMPT.format(
                currency=trip.currency, days=trip.days, spend=max(trip.budget - stay_cost, 0)
            )
        ),
        HumanMessage(
            f"{describe(trip, state.get('budget'))}\nStaying in: {overview.accommodation.area}\n\nDays:\n{themes}"
        ),
    ]

    # Groq occasionally skips days (more often when asked to cut costs). The second try says what
    # went wrong; the third goes to Gemini, which returned complete days in testing.
    for primary, fallback in [("groq", "gemini"), ("groq", "gemini"), ("gemini", "groq")]:
        llm = structured_llm(DayPlans, primary=primary, fallback=fallback)
        try:
            result: DayPlans = llm.invoke(messages)
        except Exception as exc:
            raise PlannerError("The AI planner couldn't fill in your days right now. Try again.") from exc
        if len(result.days) >= trip.days:
            return {"days": result.days[: trip.days]}  # drop any extra days
        messages.append(
            HumanMessage(f"You returned {len(result.days)} days. Return all {trip.days} days, numbered 1 to {trip.days}.")
        )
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

"""Helpers every node uses: step announcements, model calls, errors users can see, message ids."""

import re
from uuid import uuid4

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.config import get_stream_writer
from pydantic import BaseModel

from app.llm import Provider, structured_llm


class PlannerError(Exception):
    """The planner couldn't finish a step; the message is safe to show users."""


def new_message_id() -> str:
    # Messages get ids up front so streamed and reloaded messages match in the UI.
    return str(uuid4())


def quoted_in(quote: str, text: str) -> bool:
    """Whether a price's quote (the words it comes from) is really in its source's text, give or take case,
    spacing and punctuation (dashes, a table's "|"): a real link with someone else's price on it is still made up."""

    def plain(words: str) -> str:
        return " ".join(re.sub(r"\W+", " ", words.lower()).split())

    return len(quote) >= 4 and any(char.isdigit() for char in quote) and f" {plain(quote)} " in f" {plain(text)} "


# Steps shown in the activity panel while the graph runs, by node name.
STEP_LABELS = {
    "understand_request": "Reading your message",
    "suggest_places": "Finding places that fit",
    "research_trip": "Looking up places and prices",
    "find_hotels": "Finding hotels and reading reviews",
    "find_flights": "Finding flights",
    "find_fuel_price": "Checking today's petrol price",
    "find_fare": "Checking the fare there",
    "other_hotels": "Finding other hotels",
    "outline_trip": "Outlining your trip",
    "plan_days": "Planning each day",
    "check_prices": "Checking prices on the web",
    "add_up_costs": "Adding up the budget",
    "rebalance_costs": "Balancing the budget",
    "replan_days": "Changing those days",
}


def announce(step: str) -> None:
    """Tell the browser which step is running (/api/chat sends it as a "step" event)."""
    get_stream_writer()({"id": step, "label": STEP_LABELS[step]})


def ask_llm[T: BaseModel](
    schema: type[T],
    prompt: str,
    request: str | list[AnyMessage],
    failure: str,
    primary: Provider,
) -> T:
    """Ask `primary` for a `schema` object, falling back to the other provider; if both fail,
    raise `failure` as a PlannerError users can see. `request` is the user turn, or for a retry
    the conversation after the prompt."""
    fallback: Provider = "gemini" if primary == "groq" else "groq"
    # The prompt first, then the user turn (or the retry conversation).
    messages = [SystemMessage(prompt), *([HumanMessage(request)] if isinstance(request, str) else request)]
    try:
        return structured_llm(schema, primary=primary, fallback=fallback).invoke(messages)
    except Exception as exc:
        raise PlannerError(failure) from exc

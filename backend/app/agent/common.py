"""Helpers every node uses: step announcements, model calls, errors users can see, message ids."""

from uuid import uuid4

from langchain_core.messages import AnyMessage
from langgraph.config import get_stream_writer
from pydantic import BaseModel

from app.llm import Provider, structured_llm


class PlannerError(Exception):
    """The planner couldn't finish a step; the message is safe to show users."""


def new_id() -> str:
    # Messages get ids up front so streamed and reloaded messages match in the UI.
    return str(uuid4())


# Steps shown in the activity panel while the graph runs.
STEP_LABELS = {
    "intake": "Reading your message",
    "research": "Looking up places and prices",
    "overview": "Outlining your trip",
    "days": "Planning each day",
    "budget": "Adding up the budget",
    "rebalance": "Balancing the budget",
    "redo_days": "Changing those days",
}


def announce(step: str) -> None:
    """Tell the browser which step is running (/api/chat sends it as a "step" event)."""
    get_stream_writer()({"id": step, "label": STEP_LABELS[step]})


def ask_llm[T: BaseModel](
    schema: type[T],
    messages: list[AnyMessage],
    failure: str,
    primary: Provider,
    fallback: Provider,
) -> T:
    """Ask `primary` for a `schema` object, falling back to `fallback`; if both fail,
    raise `failure` as a PlannerError users can see."""
    try:
        return structured_llm(schema, primary=primary, fallback=fallback).invoke(messages)
    except Exception as exc:
        raise PlannerError(failure) from exc

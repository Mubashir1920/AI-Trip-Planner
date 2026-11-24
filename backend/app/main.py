import json
import logging
from contextlib import asynccontextmanager
from datetime import date

import anyio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.types import Command
from starlette.concurrency import iterate_in_threadpool

from app.config import get_settings
from app.agent import PlannerError, build_graph, new_message_id
from app.llm import providers_configured
from app.memory import open_checkpointer
from app.schemas import ChatMessage, ChatRequest, ChatThread
from app.tools import serpapi, tavily

settings = get_settings()
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One graph for the app's lifetime; it saves every conversation through the checkpointer.
    with open_checkpointer() as checkpointer:
        app.state.graph = build_graph(checkpointer)
        yield


app = FastAPI(title="AI Trip Planner API", lifespan=lifespan)

# The browser blocks cross-origin requests (localhost:3000 -> localhost:8010)
# unless the API explicitly allows that origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_providers": providers_configured(),
        "web_research": tavily.configured(),
        "live_prices": serpapi.configured(),
        "memory": "postgres" if settings.database_url else "in-memory",
    }


def sse(event: str, data: dict) -> str:
    """One server-sent event: a named event with a JSON payload."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def to_chat_message(message: AnyMessage) -> ChatMessage:
    extra = message.additional_kwargs
    return ChatMessage(
        id=message.id or new_message_id(),
        role="user" if isinstance(message, HumanMessage) else "agent",
        text=message.content if isinstance(message.content, str) else "",
        questions=extra.get("questions", []),
        answers=extra.get("answers"),
        outline=extra.get("outline"),
        plan=extra.get("plan"),
        new_trip=extra.get("new_trip", False),
    )


def user_today(today: date | None) -> date:
    """The user's date (their time zone), unless it's missing or more than a day off the server's."""
    server = date.today()
    return today if today and abs((today - server).days) <= 1 else server


def turn_input(req: ChatRequest, graph, config: dict):
    """What the graph runs for this turn. "Try again" re-runs only the step that failed when the turn
    was saved; when nothing of it was (the database was unreachable), the turn is sent again."""
    # "Try again" after a step failed with the turn saved: re-run from that step.
    if req.retry:
        saved_state = graph.get_state(config)
        if saved_state.next and not saved_state.interrupts:
            return None
    # Answers to questions or the outline: resume the paused step with them.
    if req.answers is not None:
        return Command(resume=req.answers)
    # A new message, with the Trip details and currency as they are now. The first one after "New
    # trip" is marked and clears the trip so far, so the agent reads only from there on.
    message = HumanMessage(req.message.strip(), id=new_message_id(), additional_kwargs={"new_trip": True} if req.new_trip else {})
    fresh_start = {"trip": None, "day_plans": None, "cost_breakdown": None} if req.new_trip else {}
    return {"messages": [message], "trip_details": req.details, "currency": req.currency, **fresh_start}


@app.post("/api/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    """Runs one turn of the conversation and streams what happens.

    Events: step (a step started), message (the agent said something), waiting (the agent asked
    questions and the graph is paused for answers), error, done. The browser stops a turn (Stop) by
    disconnecting.
    """
    graph = app.state.graph
    # thread_id picks the saved conversation; today is read by understand_request.
    config = {"configurable": {"thread_id": req.thread_id, "today": user_today(req.today).isoformat()}}

    def events():
        try:
            run_input = turn_input(req, graph, config)
            for mode, chunk in graph.stream(run_input, config, stream_mode=["custom", "updates"]):
                # A step started (announce() in the node).
                if mode == "custom":
                    yield sse("step", chunk)
                    continue
                # A step finished: a pause means it waits for answers; agent messages go to the chat.
                for step_name, state_update in chunk.items():
                    if step_name == "__interrupt__":
                        yield sse("waiting", {})
                    elif isinstance(state_update, dict):
                        for message in state_update.get("messages", []):
                            if isinstance(message, AIMessage):
                                yield sse("message", to_chat_message(message).model_dump(mode="json"))
        except PlannerError as exc:
            # The user sees the friendly message; the log keeps the provider's real error.
            logger.warning("Planner step failed: %s", exc, exc_info=exc.__cause__)
            yield sse("error", {"message": str(exc)})
        except Exception:
            logger.exception("Chat turn failed")
            yield sse("error", {"message": "Something went wrong on our side. Try again."})
        yield sse("done", {})

    async def stream():
        turn = events()
        try:
            # The graph runs in worker threads, so slow LLM calls don't block other requests.
            async for event in iterate_in_threadpool(turn):
                yield event
        finally:
            # The browser disconnected (Stop, or the page closed): end the run in a worker thread. A step
            # already running finishes first; nothing after it runs. Left alone, the stopped run would
            # linger until garbage collection.
            with anyio.CancelScope(shield=True):
                await anyio.to_thread.run_sync(turn.close)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/chat/{thread_id}")
def load_chat(thread_id: str) -> ChatThread:
    snapshot = app.state.graph.get_state({"configurable": {"thread_id": thread_id}})
    saved_state = snapshot.values or {}
    return ChatThread(
        messages=[to_chat_message(message) for message in saved_state.get("messages", [])],
        waiting=bool(snapshot.interrupts),
        details=saved_state.get("trip_details"),
    )

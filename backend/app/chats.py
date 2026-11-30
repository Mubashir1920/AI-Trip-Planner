"""The list of chats for the sidebar: each conversation's title and when it last changed.

The conversations themselves are LangGraph checkpoints (memory.py); this list sits beside them, in
a `chats` table in Postgres, or in memory without DATABASE_URL.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from langchain_core.messages import HumanMessage
from psycopg_pool import ConnectionPool

from app.schemas import ChatSummary, TripRequest

logger = logging.getLogger("uvicorn.error")

TITLE_LENGTH = 80
UNTITLED = "Untitled chat"


def trip_title(trip: TripRequest) -> str:
    """A chat is named after its trip once the agent knows it: "Skardu, 12 Dec"."""
    return f"{trip.destination}, {trip.start_date.day} {trip.start_date:%b}"


def message_title(text: str) -> str:
    """Until then, after its first message (on one line, cut to TITLE_LENGTH)."""
    text = " ".join(text.split())
    return text if len(text) <= TITLE_LENGTH else text[: TITLE_LENGTH - 1].rstrip() + "…"


def saved_title(state: dict[str, Any]) -> str:
    """The title for a conversation saved before the chat list existed."""
    if trip := state.get("trip"):
        return trip_title(trip)
    for message in state.get("messages", []):
        if isinstance(message, HumanMessage) and isinstance(message.content, str) and message.content.strip():
            return message_title(message.content)
    return UNTITLED


class ChatList(Protocol):
    def touch(self, thread_id: str, title: str) -> None:
        """A turn started: list the chat (named `title` if it's new) as the most recent."""

    def rename(self, thread_id: str, title: str) -> None: ...

    def delete(self, thread_id: str) -> None: ...

    def exists(self, thread_id: str) -> bool: ...

    def recent(self, limit: int) -> list[ChatSummary]:
        """The most recently active chats first."""

    def add_missing(self, load_state: Callable[[str], dict[str, Any]]) -> int:
        """Lists conversations saved before the chat list existed; returns how many."""


class MemoryChatList:
    """Without a database: lost on restart, like the conversations."""

    def __init__(self) -> None:
        self._chats: dict[str, ChatSummary] = {}
        self._lock = threading.Lock()

    def touch(self, thread_id: str, title: str) -> None:
        with self._lock:
            saved = self._chats.get(thread_id)
            self._chats[thread_id] = ChatSummary(
                id=thread_id, title=saved.title if saved else title, updated_at=datetime.now(UTC)
            )

    def rename(self, thread_id: str, title: str) -> None:
        with self._lock:
            if saved := self._chats.get(thread_id):
                self._chats[thread_id] = saved.model_copy(update={"title": title})

    def delete(self, thread_id: str) -> None:
        with self._lock:
            self._chats.pop(thread_id, None)

    def exists(self, thread_id: str) -> bool:
        with self._lock:
            return thread_id in self._chats

    def recent(self, limit: int) -> list[ChatSummary]:
        with self._lock:
            return sorted(self._chats.values(), key=lambda chat: chat.updated_at, reverse=True)[:limit]

    def add_missing(self, load_state: Callable[[str], dict[str, Any]]) -> int:
        return 0  # memory starts empty, so nothing was saved before


class PostgresChatList:
    """The `chats` table, in the same database (and connection pool) as the checkpoints."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def setup(self) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chats (
                    thread_id text PRIMARY KEY,
                    title text NOT NULL,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS chats_updated_at ON chats (updated_at DESC)")
            # Supabase also serves public tables through its REST API. With row level security on and
            # no policies, only this backend (the table's owner) can read it.
            conn.execute("ALTER TABLE chats ENABLE ROW LEVEL SECURITY")

    def touch(self, thread_id: str, title: str) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO chats (thread_id, title) VALUES (%s, %s)
                ON CONFLICT (thread_id) DO UPDATE SET updated_at = now()
                """,
                (thread_id, title),
            )

    def rename(self, thread_id: str, title: str) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "UPDATE chats SET title = %s WHERE thread_id = %s AND title <> %s", (title, thread_id, title)
            )

    def delete(self, thread_id: str) -> None:
        with self._pool.connection() as conn:
            conn.execute("DELETE FROM chats WHERE thread_id = %s", (thread_id,))

    def exists(self, thread_id: str) -> bool:
        with self._pool.connection() as conn:
            return conn.execute("SELECT 1 FROM chats WHERE thread_id = %s", (thread_id,)).fetchone() is not None

    def recent(self, limit: int) -> list[ChatSummary]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT thread_id AS id, title, updated_at FROM chats ORDER BY updated_at DESC LIMIT %s",
                (limit,),
            ).fetchall()
        return [ChatSummary(**row) for row in rows]

    def add_missing(self, load_state: Callable[[str], dict[str, Any]]) -> int:
        # Each conversation's last change is the time of its newest checkpoint.
        with self._pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT thread_id, max((checkpoint->>'ts')::timestamptz) AS updated_at
                FROM checkpoints
                WHERE checkpoint_ns = '' AND thread_id NOT IN (SELECT thread_id FROM chats)
                GROUP BY thread_id
                """
            ).fetchall()
        for row in rows:
            try:
                title = saved_title(load_state(row["thread_id"]))
            except Exception:
                logger.warning("Couldn't read saved chat %s for its title", row["thread_id"], exc_info=True)
                title = UNTITLED
            with self._pool.connection() as conn:
                conn.execute(
                    "INSERT INTO chats (thread_id, title, updated_at) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                    (row["thread_id"], title, row["updated_at"]),
                )
        return len(rows)

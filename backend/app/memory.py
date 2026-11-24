"""Where conversations are saved: Supabase Postgres when DATABASE_URL is set, otherwise memory."""

from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings
from app.schemas import (
    BudgetBreakdown,
    DayPlan,
    Drive,
    FlightOption,
    HotelOption,
    JourneyTime,
    Research,
    TripDetails,
    TripOverview,
    TripRequest,
)

# Checkpoints are saved with msgpack. Naming the app's own state models allows exactly these
# (plus LangGraph's built-in safe types, like messages and dates) to be loaded back.
SERDE = JsonPlusSerializer(
    allowed_msgpack_modules=[
        TripDetails,
        TripRequest,
        TripOverview,
        DayPlan,
        Drive,
        BudgetBreakdown,
        JourneyTime,
        Research,
        HotelOption,
        FlightOption,
    ]
)


@contextmanager
def open_checkpointer() -> Iterator[BaseCheckpointSaver]:
    url = get_settings().database_url
    if not url:
        yield InMemorySaver(serde=SERDE)  # lost on restart
        return

    # The connection settings PostgresSaver.from_conn_string uses, but pooled so concurrent
    # requests each get a connection. Small pool: Supabase limits connections per project.
    kwargs = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    with ConnectionPool(url, min_size=1, max_size=5, kwargs=kwargs) as pool:
        saver = PostgresSaver(pool, serde=SERDE)
        saver.setup()  # creates the checkpoint tables on first run, then applies any migrations
        yield saver

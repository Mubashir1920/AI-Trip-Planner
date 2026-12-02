"""Suggesting places when the user describes the kind of place they want instead of naming one ("near Murree,
but not Murree"), for them to pick in the question card.

Two web searches (Tavily): the wish, and places near the start city; the model picks places from the results that
fit the trip, each with the result it comes from. A place is kept only when its link really is one of the results
and that result names it: models make links up, and which places are worth visiting (and open) changes faster than
a model's knowledge. Then each place is checked on the web, and dropped when it's too far for the trip's days or
cut off or shut for the season at its dates. Few or none left, and the card says so: they aren't topped up from the
model's knowledge.
Only with no search results at all does the model suggest from what it knows, without links."""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.agent.common import PlannerError, announce, ask_llm
from app.agent.prompts import (
    FEW_PLACES_QUESTIONS,
    SEASON_PROMPT,
    SUGGEST_PLACES_PROMPT,
    SUGGESTION_QUESTION,
    describe_search_results,
)
from app.agent.search import find_journey_time
from app.agent.state import TripState
from app.schemas import Currency, Intake, PlaceOption, PlaceSuggestions, SeasonCheck, WebResult
from app.tools import tavily

logger = logging.getLogger(__name__)

SUGGESTIONS = 4  # places offered to pick from
MAX_WISH_IN_QUERY = 200  # characters of the wish in the search query: a long one would be cut off by the search
# A place fits when getting there takes at most this many hours, one way, per day of the trip: the journey there
# and back is then at most half of the trip's waking hours (9 hours each way for Friday to Sunday).
MAX_JOURNEY_HOURS_PER_TRIP_DAY = 3


def suggestion_query(wish: str, start: date | None, origin: str = "", days: int = 0) -> str:
    """The web search for places that fit the wish, from where they start, for how long and in the month they
    travel, when those are known. The start city also says which country ("north" alone found north India for
    Lahore), and the length keeps a weekend from getting valleys 12 hours away."""
    query = f"{wish[:MAX_WISH_IN_QUERY]}: places to visit"
    if origin:
        query += f" from {origin}"
    if days:
        query += f" for {days} day{'s' if days > 1 else ''}"
    return f"{query} in {start:%B}" if start else query


def suggestion_queries(wish: str, start: date | None, origin: str = "", days: int = 0) -> list[str]:
    """The web searches for places that fit the wish: the wish itself, and places near the start city. Alone,
    the first found Pakistan-wide guides for "north" from Lahore, with one place close enough for a weekend."""
    queries = [suggestion_query(wish, start, origin, days)]
    if origin:
        length = f" for a {days}-day trip" if days else ""
        queries.append(f"places near {origin}{length}: {wish[:MAX_WISH_IN_QUERY]}")
    return queries


def trip_days(reading: Intake) -> int:
    """How many days the trip is, from the dates read; 0 while they aren't known."""
    try:
        return max((date.fromisoformat(reading.end_date) - date.fromisoformat(reading.start_date)).days + 1, 0)
    except ValueError:
        return 0


def describe_wish(reading: Intake, currency: Currency) -> str:
    """What the model is told: the wish, and what's known of the trip so far."""
    lines = [f"What they want: {reading.destination_wish}"]
    if reading.start_date:
        lines.append(f"Dates: {reading.start_date} to {reading.end_date or 'not said'}")
    if reading.origin or reading.transport:
        lines.append(f"Starting from: {reading.origin or 'not said'}; getting there: {reading.transport or 'not said'}")
    if reading.travelers:
        lines.append(f"Travelers: {reading.travelers}")
    if reading.budget:
        lines.append(f"Budget: {reading.budget:g} {currency} for the whole trip")
    if reading.preferences:
        lines.append(f"Preferences: {reading.preferences}")
    return "\n".join(lines)


def ask_for_places(request: str, source: str) -> list[PlaceOption]:
    """The model's places for the request; source says where they come from ("the web search results")."""
    answer = ask_llm(
        PlaceSuggestions,
        SUGGEST_PLACES_PROMPT.format(count=SUGGESTIONS, source=source),
        request,
        "The planner couldn't suggest places right now.",
        primary="gemini",
    )
    return answer.places


def names_place(result: WebResult, name: str) -> bool:
    """Whether a search result names the place, give or take case, punctuation and spacing ("Dungagali" is
    "Dunga Gali"): a real link that says nothing about the place doesn't back it up."""

    def plain(words: str) -> str:
        return " ".join(re.sub(r"\W+", " ", words.lower()).split())

    place, text = plain(name), plain(f"{result.title} {result.content}")
    return bool(place) and (f" {place} " in f" {text} " or place.replace(" ", "") in text.replace(" ", ""))


def first_of_each(places: list[PlaceOption]) -> list[PlaceOption]:
    """The places without repeats (the same name, whatever its case), at most SUGGESTIONS."""
    kept: dict[str, PlaceOption] = {}
    for place in places:
        kept.setdefault(place.name.strip().lower(), place)
    return [place for name, place in kept.items() if name][:SUGGESTIONS]


def suggest_places(reading: Intake, currency: Currency, start: date | None) -> list[PlaceOption]:
    """Up to SUGGESTIONS places that fit what the user described (reading.destination_wish), each with the search
    result it comes from. Only those: few or none, and the card says so (suggestion_text). From the model's own
    knowledge, without links, only when there are no search results to go on. [] when the model can't answer."""
    announce("suggest_places")
    trip = describe_wish(reading, currency)

    results: list[WebResult] = []
    if tavily.configured():
        queries = suggestion_queries(reading.destination_wish, start, reading.origin.strip(), trip_days(reading))
        results = tavily.search_all([(query, False) for query in queries])  # at the same time; a failed one is skipped
        if not results:
            logger.warning("The searches for places found nothing; suggesting from the model's knowledge")

    try:
        if results:
            found = ask_for_places(
                f"{trip}\n\nSearch results:\n\n{describe_search_results(results)}",
                "the web search results (only places they name)",
            )
            # Keep only places named by the result they link to: models make links up, or put a real one on a
            # place from their own knowledge.
            by_url = {result.url: result for result in results}
            places = first_of_each(
                [place for place in found if place.source_url in by_url and names_place(by_url[place.source_url], place.name)]
            )
        else:
            known = ask_for_places(trip, "what you know")
            places = [place.model_copy(update={"source_url": ""}) for place in first_of_each(known)]
    except PlannerError:
        logger.warning("The model couldn't suggest places", exc_info=True)
        return []
    return open_and_close_enough(places, reading, start)


def open_and_close_enough(places: list[PlaceOption], reading: Intake, start: date | None) -> list[PlaceOption]:
    """The places that work for this trip, each checked on the web, all at the same time: close enough to enjoy
    in its days, by the travel time from the start city (the model's own sense of distance let Kalam and Naran
    into a weekend from Lahore), and not cut off or shut for the season at its dates (season_closure). A place
    the web says nothing about is kept; a check waits until what it needs (start city, dates) is known."""
    origin, days = reading.origin.strip(), trip_days(reading)
    check_distance, check_season = bool(origin and days), start is not None
    if not (places and (check_distance or check_season)):
        return places
    max_hours = days * MAX_JOURNEY_HOURS_PER_TRIP_DAY
    kept = []
    with ThreadPoolExecutor(max_workers=2 * len(places)) as pool:
        times = [pool.submit(find_journey_time, origin, place.name, reading.transport) if check_distance else None for place in places]
        closures = [pool.submit(season_closure, place.name, start) if check_season else None for place in places]
        for place, time, closure in zip(places, times, closures):
            time, closure = time and time.result(), closure and closure.result()
            if time and time.hours > max_hours:
                logger.info("Dropped %s: %.1f hours from %s, more than %d for %d days", place.name, time.hours, origin, max_hours, days)
            elif closure:
                logger.info("Dropped %s: %s in %s <%s>", place.name, closure.reason, f"{start:%B}", closure.source_url)
            else:
                kept.append(place)
    return kept


def season_closure(place: str, start: date) -> SeasonCheck | None:
    """What the web says when place is cut off or shut for the season in start's month (the model doesn't know:
    with "never suggest a place shut for the season" it still offered Saiful Muluk in January, for its frozen lake).
    None when it's open, the results don't say, their link is made up, or the search or the model fails."""
    if not tavily.configured():
        return None
    month = f"{start:%B}"
    try:
        results = tavily.search(f"{place} in {month}: roads open or closed, snow, hotels open")
        check = ask_llm(
            SeasonCheck,
            SEASON_PROMPT.format(place=place, month=month),
            describe_search_results(results),
            "The season check failed.",
            primary="groq",
        )
    except Exception:
        logger.warning("The season check for %s failed; keeping it", place, exc_info=True)
        return None
    return check if check.closed and check.source_url in {result.url for result in results} else None


def trip_wording(origin: str, days: int) -> str:
    """The trip the places had to fit, as the card says it: "a 3-day trip from Lahore"."""
    if not origin:
        return "what you described"
    length = "a day trip" if days == 1 else f"a {days}-day trip" if days else "a trip"
    return f"{length} from {origin}"


def suggestion_text(count: int, origin: str, days: int) -> str:
    """The destination question for count places found: it says so when there are few, or none."""
    template = FEW_PLACES_QUESTIONS.get(count)
    return template.format(trip=trip_wording(origin, days)) if template else SUGGESTION_QUESTION


def suggestion_key(reading: Intake) -> str:
    """What suggestions are kept by: the wish and where they start (another start city, other places)."""
    return f"{reading.destination_wish.strip()}|{reading.origin.strip()}".lower()


def suggestions_for(
    reading: Intake, currency: Currency, state: TripState, start: date | None, left_unpicked: bool
) -> tuple[list[PlaceOption], TripState]:
    """The places for the user's wish, and the state update that keeps them. Places left unpicked in the card
    just answered (left_unpicked) are offered again as they were, without another search: the model words the
    same wish differently from turn to turn. So is a wish worded exactly as before, from the same start city."""
    key = suggestion_key(reading)
    if left_unpicked and state.get("suggested_places"):
        return state["suggested_places"], {}
    if state.get("suggested_for") == key:
        return state.get("suggested_places", []), {}
    places = suggest_places(reading, currency, start)
    return places, {"suggested_for": key, "suggested_places": places}

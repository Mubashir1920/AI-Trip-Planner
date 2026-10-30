"""What the web says about a trip: the travel time (for understand_request), research with links
(Tavily), and live hotel and flight offers (SerpApi). research_trip, find_hotels and find_flights
run at the same time.

Each is optional: without its key, or when a search fails, that part is left out and the plan uses
the models' estimates. The same trip isn't searched twice (the *_searched_for keys)."""

import logging
import re

from app.agent.common import PlannerError, announce, ask_llm
from app.agent.prompts import AIRPORTS_PROMPT, JOURNEY_PROMPT, RESEARCH_PROMPT, describe_search_results, describe_trip
from app.agent.state import TripState
from app.schemas import Airports, HotelOption, JourneyTime, Research, TripRequest
from app.tools import serpapi, tavily

logger = logging.getLogger(__name__)

# A looked-up journey longer than this is a misreading, e.g. a "7-day road trip" taken as travel time.
MAX_JOURNEY_HOURS = 48

OFFERS_SHOWN = 3  # hotels and flights offered in the outline
# The outline leaves about two thirds of the budget for the rest, so a hotel fits the budget
# when it costs at most a third of what the plan may cost.
MAX_STAY_SHARE = 1 / 3
# A rating from fewer reviews says little: a new rental with ten 5-star reviews isn't the best hotel.
MIN_REVIEWS = 50
AIRPORT_CODES_FORMAT = re.compile(r"[A-Z]{3}(,[A-Z]{3}){0,2}")  # "LHE" or "IST,SAW"


def travel_mode(transport: str) -> str:
    """How the group gets there, as "by air", "by train" or "by road" (e.g. from "driving their own car")."""
    text = transport.lower()
    if any(word in text for word in ("fly", "flight", "plane")):
        return "by air"
    return "by train" if "train" in text else "by road"


# ---- Travel time: understand_request asks about a journey that leaves no time there ----


def look_up_journey_time(origin: str, destination: str, transport: str, state: TripState) -> TripState:
    """The real travel time for a route like "lahore to skardu by road", looked up once per route,
    as a state update. {} without Tavily, before the route is known, or when the lookup fails or
    names no source: then the model's own estimate is used."""
    if not (origin and destination and tavily.configured()):
        return {}

    # The same route as before: keep the time already found.
    mode = travel_mode(transport)
    route = f"{origin} to {destination} {mode}".lower()
    if state.get("journey_route") == route:
        return {"journey_route": route, "journey_time": state["journey_time"]}

    # Search the web, and let the model read the hours out of the results.
    how_long = {"by air": "flight time", "by train": "train journey time"}.get(mode, "driving time")
    try:
        search_results = tavily.search(f"{origin} to {destination} {mode} {how_long} hours")
        journey_time = ask_llm(
            JourneyTime,
            JOURNEY_PROMPT.format(route=route),
            describe_search_results(search_results),
            "The travel time lookup failed.",
            primary="groq",
        )
    except Exception:
        return {}

    # Use it only when it's sensible and its source is one of the results (not made up).
    is_sensible = 0 < journey_time.hours <= MAX_JOURNEY_HOURS
    if not is_sensible or journey_time.source_url not in {result.url for result in search_results}:
        return {}
    return {"journey_route": route, "journey_time": journey_time}


# ---- Research: places, prices and conditions, with links ----


def research_queries(trip: TripRequest) -> list[tuple[str, bool]]:
    """(query, recent only) for each search."""
    place, year = trip.destination, trip.start_date.year
    queries = [
        (f"{place} best areas to stay hotel guesthouse price per night {year}", False),
        (f"{place} top things to do entry fee ticket price {year}", False),
        (f"{place} food prices meal cost restaurants", False),
        (f"{place} local transport taxi fare", False),
    ]
    # Road trips also need the road news (only recent: it goes stale) and, by car, the fuel price.
    if trip.transport and travel_mode(trip.transport) == "by road":
        queries.append((f"{trip.origin} to {place} road conditions".strip(), True))
        if any(word in trip.transport.lower() for word in ("car", "driv")):
            queries.append((f"current petrol price per litre {trip.currency}", False))
    return queries


def research_trip(state: TripState) -> TripState:
    """Places to stay, sights, food and transport prices, and for road trips fuel and road
    conditions, each with its link."""
    trip = state["trip"]

    # Researched already for this trip: keep it.
    trip_key = f"{trip.destination}|{trip.origin}|{travel_mode(trip.transport)}|{trip.start_date:%Y-%m}".lower()
    if state.get("researched_for") == trip_key:
        return {}
    no_research = {"research": Research(findings=[]), "researched_for": ""}
    if not tavily.configured():
        return no_research

    # Run all the searches at once.
    announce("research_trip")
    search_results = tavily.search_all(research_queries(trip))
    if not search_results:
        return no_research

    # The model turns the results into short findings, each with its link.
    try:
        research = ask_llm(
            Research,
            RESEARCH_PROMPT.format(currency=trip.currency),
            f"{describe_trip(trip)}\n\nSearch results:\n\n{describe_search_results(search_results)}",
            "The research step failed.",
            primary="gemini",
        )
    except PlannerError:
        return no_research

    # Drop findings whose link isn't one of the results: models make links up.
    result_urls = {result.url for result in search_results}
    findings = [finding for finding in research.findings if finding.source_url in result_urls]
    return {"research": Research(findings=findings), "researched_for": trip_key}


# ---- Live offers: hotels and flights to pick from in the outline ----


def pick_best_hotels(hotels: list[HotelOption], max_per_night: float) -> list[HotelOption]:
    """The best-rated hotels that fit the budget, then the cheapest of the rest."""
    within_budget = sorted(
        (hotel for hotel in hotels if hotel.nightly_cost <= max_per_night),
        key=lambda hotel: (hotel.reviews >= MIN_REVIEWS, hotel.rating, hotel.reviews),
        reverse=True,
    )
    over_budget = sorted((hotel for hotel in hotels if hotel.nightly_cost > max_per_night), key=lambda hotel: hotel.nightly_cost)
    return (within_budget + over_budget)[:OFFERS_SHOWN]


def find_hotels(state: TripState) -> TripState:
    """Live hotel offers for the dates and group (Google Hotels), the best fits for the budget first."""
    trip = state["trip"]

    # Searched already for this trip: keep the offers.
    trip_key = f"{trip.destination}|{trip.start_date}|{trip.end_date}|{trip.travelers}|{trip.budget:g}|{trip.currency}".lower()
    if state.get("hotels_searched_for") == trip_key:
        return {}
    no_offers = {"hotel_options": [], "hotels_searched_for": ""}
    if not (trip.nights and serpapi.configured()):
        return no_offers  # a day trip needs no hotel

    # One search for the destination, dates and group.
    announce("find_hotels")
    try:
        hotels_found = serpapi.hotels(trip.destination, trip.start_date, trip.end_date, trip.travelers, trip.currency)
    except Exception:
        logger.warning("Hotel search failed", exc_info=True)
        return no_offers

    # Keep the best few for the budget: the stay may take about a third of what the plan may cost.
    _, max_spend = state["spending_range"]
    best = pick_best_hotels(hotels_found, max_spend * MAX_STAY_SHARE / trip.nights)
    return {"hotel_options": best, "hotels_searched_for": trip_key}


def find_flights(state: TripState) -> TripState:
    """Live round trips when the group flies (Google Flights): Google's best picks, then the
    cheapest. Shown apart from the budget, which doesn't cover flights."""
    trip = state["trip"]

    # Searched already for this trip: keep the offers. Only a trip by air with a known start gets a search.
    trip_key = f"{trip.origin}|{trip.destination}|{trip.start_date}|{trip.end_date}|{trip.travelers}|{trip.currency}".lower()
    if state.get("flights_searched_for") == trip_key:
        return {}
    no_offers = {"flight_options": [], "flights_searched_for": ""}
    if not (travel_mode(trip.transport) == "by air" and trip.origin and serpapi.configured()):
        return no_offers

    announce("find_flights")
    try:
        # The search needs airport codes: the model knows them, Python checks their format.
        airports = ask_llm(
            Airports, AIRPORTS_PROMPT, f"From: {trip.origin}\nTo: {trip.destination}", "The airport lookup failed.", primary="groq"
        )
        airport_codes = [airports.origin.replace(" ", ""), airports.destination.replace(" ", "")]
        if not all(AIRPORT_CODES_FORMAT.fullmatch(codes) for codes in airport_codes):
            return no_offers

        # One round-trip search for the dates and group.
        flights_found = serpapi.flights(*airport_codes, trip.start_date, trip.end_date, trip.travelers, trip.currency)
    except Exception:
        logger.warning("Flight search failed", exc_info=True)
        return no_offers
    return {"flight_options": flights_found[:OFFERS_SHOWN], "flights_searched_for": trip_key}

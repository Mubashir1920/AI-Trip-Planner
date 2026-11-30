"""What the web says about a trip: the travel time and road distance (for understand_request),
research with links (Tavily), live hotel and flight offers (SerpApi) with what travelers say about the
hotels (Tavily), today's petrol price for a drive in their own car (Tavily), and the fare for a bus or
train there (Tavily). research_trip, find_hotels, find_flights, find_fuel_price and find_fare run at the
same time.

Each is optional: without its key, or when a search fails, that part is left out and the plan uses
the models' estimates. The same trip isn't searched twice (the *_searched_for keys)."""

import logging
import re
from datetime import date
from typing import Literal

from langchain_core.runnables import RunnableConfig

from app.agent.common import PlannerError, announce, ask_llm, quoted_in
from app.agent.prompts import (
    AIRPORTS_PROMPT,
    FARE_PROMPT,
    FUEL_PRICE_PROMPT,
    JOURNEY_PROMPT,
    RESEARCH_PROMPT,
    REVIEWS_PROMPT,
    describe_search_results,
    describe_trip,
)
from app.agent.state import TripState
from app.budget import price_drive, price_tickets
from app.schemas import Airports, Fare, FuelPrice, HotelOption, HotelReviews, JourneyTime, Research, TripRequest
from app.tools import serpapi, tavily

logger = logging.getLogger(__name__)

# A looked-up journey longer than this is a misreading, e.g. a "7-day road trip" taken as travel time.
MAX_JOURNEY_HOURS = 48
MAX_JOURNEY_KM = 3000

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


def public_transport(trip: TripRequest) -> Literal["bus", "train"] | None:
    """The bus or train the group takes there; None for their own car, a flight, a hired car or when unknown."""
    text = trip.transport.lower()
    if trip.cars or travel_mode(trip.transport) == "by air":
        return None
    if "train" in text:
        return "train"
    return "bus" if any(word in text for word in ("bus", "coach", "coaster", "public transport")) else None


# ---- Travel time: understand_request asks about a journey that leaves no time there ----


def look_up_journey_time(origin: str, destination: str, transport: str, state: TripState) -> TripState:
    """The real travel time for a route like "lahore to skardu by road", and by road its distance for
    pricing the drive, looked up once per route, as a state update. {} without Tavily, before the route
    is known, or when the lookup fails or names no source: then the model's own estimate is used."""
    if not (origin and destination and tavily.configured()):
        return {}

    # The same route as before: keep the time already found.
    mode = travel_mode(transport)
    route = f"{origin} to {destination} {mode}".lower()
    if state.get("journey_route") == route:
        return {"journey_route": route, "journey_time": state["journey_time"]}

    # Search the web, and let the model read the hours out of the results.
    how_long = {"by air": "flight time", "by train": "train journey time"}.get(mode, "distance km driving time")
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

    # Use it only when it's sensible and its source is one of the results (not made up). The same goes
    # for the distance, which only a trip by road needs.
    result_urls = {result.url for result in search_results}
    is_sensible = 0 < journey_time.hours <= MAX_JOURNEY_HOURS
    if not is_sensible or journey_time.source_url not in result_urls:
        return {}
    km_is_sensible = 0 < journey_time.km <= MAX_JOURNEY_KM and journey_time.km_source_url in result_urls
    if mode != "by road" or not km_is_sensible:
        journey_time = journey_time.model_copy(update={"km": 0, "km_source_url": ""})
    return {"journey_route": route, "journey_time": journey_time}


# ---- Research: places, prices and conditions, with links ----


def research_queries(trip: TripRequest) -> list[tuple[str, bool]]:
    """(query, recent only) for each search."""
    place, year = trip.destination, trip.start_date.year
    queries = [
        (f"{place} best areas to stay hotel guesthouse price per night {year}", False),
        (f"{place} top things to do entry fee ticket price {year}", False),
        # Not "{place} food prices": for Murree that finds talk about prices without any, and "Murree price" the
        # brewery's shares. This finds travel budget guides with meal prices.
        (f"cost of food in {place} per day for tourists", False),
        (f"{place} local transport taxi fare", False),
    ]
    # Road trips also need the road news (only recent: it goes stale). The petrol price is find_fuel_price's.
    if trip.transport and travel_mode(trip.transport) == "by road":
        queries.append((f"{trip.origin} to {place} road conditions".strip(), True))
    return queries


def research_trip(state: TripState) -> TripState:
    """Places to stay, sights, food and transport prices, and for road trips road conditions, each
    with its link."""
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


def with_reviews(hotels: list[HotelOption], destination: str) -> list[HotelOption]:
    """The hotels with what travelers say about them, from reviews on the web. A hotel keeps no
    summary without Tavily, or when no reviews of it are found."""
    if not (hotels and tavily.configured()):
        return hotels

    # One search per hotel, all at once.
    search_results = tavily.search_all([(f"{hotel.name} {destination} hotel reviews", False) for hotel in hotels])
    if not search_results:
        return hotels

    # The model sums up each hotel's reviews, with the link it used. Gemini, because the results are
    # ~3,000 tokens and Groq's 8,000 a minute already go to reading the request, the journey time and
    # the airport codes (over the limit, Groq waits ~25 s).
    hotel_list = "\n".join(f"{number}. {hotel.name}" for number, hotel in enumerate(hotels, start=1))
    try:
        answer = ask_llm(
            HotelReviews,
            REVIEWS_PROMPT,
            f"Hotels in {destination}:\n{hotel_list}\n\nSearch results:\n\n{describe_search_results(search_results)}",
            "The hotel reviews step failed.",
            primary="gemini",
        )
    except PlannerError:
        return hotels

    # Keep a summary only when its link is one of the results: models make links up.
    result_urls = {result.url for result in search_results}
    reviewed = list(hotels)
    for review in answer.reviews:
        if 1 <= review.hotel <= len(hotels) and review.summary and review.source_url in result_urls:
            reviewed[review.hotel - 1] = hotels[review.hotel - 1].model_copy(
                update={"review_summary": review.summary, "review_url": review.source_url}
            )
    return reviewed


def find_hotels(state: TripState) -> TripState:
    """Live offers for the dates and group from hotels rated 4.0 or more (Google Hotels), the best
    fits for the budget first, with what travelers say about them."""
    trip = state["trip"]

    # Searched already for this trip: keep the offers.
    trip_key = f"{trip.destination}|{trip.start_date}|{trip.end_date}|{trip.travelers}|{trip.budget:g}|{trip.currency}".lower()
    if state.get("hotels_searched_for") == trip_key:
        return {}
    no_offers = {"hotel_options": [], "hotels_searched_for": ""}
    if not (trip.nights and serpapi.configured()):
        return no_offers  # a day trip needs no hotel

    # One search for the destination, dates and group, among hotels rated 4.0 or more.
    announce("find_hotels")
    try:
        hotels_found = serpapi.hotels(trip.destination, trip.start_date, trip.end_date, trip.travelers, trip.currency)
    except Exception:
        logger.warning("Hotel search failed", exc_info=True)
        return no_offers

    # Keep the best few for the budget: the stay may take about a third of what the plan may cost.
    # A budget the model guessed sets no limit (None), but as the minimum the trip needs it still
    # shows what a realistic stay costs, so the offers are measured against it.
    _, max_spend = state["spending_range"]
    spend_guide = trip.budget if max_spend is None else max_spend
    best = pick_best_hotels(hotels_found, spend_guide * MAX_STAY_SHARE / trip.nights)

    # Add what travelers say about each, to help the user pick.
    return {"hotel_options": with_reviews(best, trip.destination), "hotels_searched_for": trip_key}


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


# ---- The drive: their own car there and back, at today's petrol price ----


def find_fuel_price(state: TripState, config: RunnableConfig) -> TripState:
    """Today's petrol price, when the group drives its own car and the road distance is known, and the
    drive there and back worked out from it in Python. Without it the planner estimates the fuel."""
    trip = state["trip"]
    today = config["configurable"].get("today") or date.today().isoformat()

    # Priced already today for this drive: keep it. Prices change every few days, so another day searches again.
    trip_key = f"{trip.destination}|{trip.journey_km:g}|{trip.cars}|{trip.currency}|{today}".lower()
    if state.get("fuel_searched_for") == trip_key:
        return {}
    no_drive = {"drive": None, "fuel_searched_for": ""}
    if not (trip.cars and trip.journey_km and tavily.configured()):
        return no_drive

    # Search the past month's news, and let the model read out the latest price. Gemini, because Groq's
    # 8,000 tokens a minute already go to reading the request and the journey time.
    announce("find_fuel_price")
    try:
        search_results = tavily.search(f"petrol price in {trip.destination} today per litre", recent=True)
        fuel = ask_llm(
            FuelPrice,
            FUEL_PRICE_PROMPT.format(place=trip.destination, currency=trip.currency, today=today),
            describe_search_results(search_results),
            "The petrol price lookup failed.",
            primary="gemini",
        )
    except Exception:
        logger.warning("Petrol price lookup failed", exc_info=True)
        return no_drive

    # Use it only when it names a price and its source is one of the results (not made up). A date
    # that isn't a real one is left out.
    if fuel.price_per_litre <= 0 or fuel.source_url not in {result.url for result in search_results}:
        return no_drive
    try:
        date.fromisoformat(fuel.date)
    except ValueError:
        fuel = fuel.model_copy(update={"date": ""})
    return {"drive": price_drive(trip, fuel), "fuel_searched_for": trip_key}


# ---- The bus or train: a ticket each way for every traveler, at the fare on the web ----


def find_fare(state: TripState) -> TripState:
    """The fare for the bus or train there, when the group takes one, and the tickets there and back
    worked out from it in Python. Without it the planner prices the journey as an item."""
    trip = state["trip"]
    mode = public_transport(trip)

    # Priced already this month for this journey and group: keep it.
    trip_key = f"{trip.origin}|{trip.destination}|{mode}|{trip.travelers}|{trip.currency}|{trip.start_date:%Y-%m}".lower()
    if state.get("fare_searched_for") == trip_key:
        return {}
    no_tickets = {"tickets": None, "fare_searched_for": ""}
    if not (mode and trip.origin and tavily.configured()):
        return no_tickets

    # Search the fare, and let the model read it out (adding up the legs when no service goes the whole way).
    # Gemini, like the petrol price: Groq's tokens go to reading the request and the journey time.
    announce("find_fare")
    try:
        search_results = tavily.search(f"{trip.origin} to {trip.destination} {mode} fare ticket price {trip.start_date.year}")
        fare = ask_llm(
            Fare,
            FARE_PROMPT.format(mode=mode, origin=trip.origin, destination=trip.destination, currency=trip.currency),
            describe_search_results(search_results),
            "The fare lookup failed.",
            primary="gemini",
        )
    except Exception:
        logger.warning("Fare lookup failed", exc_info=True)
        return no_tickets

    # Use it only when it names a fare, its source is one of the results (not made up), and the words it comes
    # from are in that result.
    source = next((result for result in search_results if result.url == fare.source_url), None)
    if fare.fare <= 0 or not source or not quoted_in(fare.quote, f"{source.title}\n{source.content}"):
        return no_tickets
    return {"tickets": price_tickets(trip, mode, fare), "fare_searched_for": trip_key}

"""Live hotel and flight prices from Google Hotels and Google Flights, through SerpApi. Optional:
without SERP_API_KEY, configured() is False and the plan uses estimates.

Each search counts toward the monthly quota (250 on the free plan); the exact same search
within an hour comes from SerpApi's cache and is free."""

from datetime import date
from math import ceil, inf

import httpx

from app.config import get_settings
from app.schemas import FlightOption, HotelOption, HotelSort

URL = "https://serpapi.com/search.json"
TIMEOUT_SECONDS = 30  # Google Flights searches take ~5-10 s
# Google Hotels' sort orders, by HotelSort; "relevance" is Google's own order (no sort_by).
SORT_BY = {"cheapest": 3, "best_rated": 8}
NEARBY_SHOWN = 2  # places near a hotel, in Google's order


def configured() -> bool:
    return bool(get_settings().serp_api_key)


def search(params: dict) -> dict:
    """One SerpApi search. Raises on network or API errors (e.g. the monthly quota is used up)."""
    response = httpx.get(URL, params={**params, "api_key": get_settings().serp_api_key}, timeout=TIMEOUT_SECONDS)
    results = response.json()
    if results.get("error"):
        raise RuntimeError(f"SerpApi: {results['error']}")
    response.raise_for_status()
    return results


def hotels(
    destination: str, check_in: date, check_out: date, travelers: int, currency: str, sort: HotelSort = "relevance"
) -> list[HotelOption]:
    """Hotels of every rating with a live price, for the group in rooms of two, in Google's order, the cheapest
    first or the best rated first. Google prices a room for the guests searched, so the search is for one room
    and the price is multiplied by the rooms."""
    rooms = ceil(travelers / 2)
    results = search(
        {
            "engine": "google_hotels",
            "q": f"{destination} hotels",
            "check_in_date": check_in.isoformat(),
            "check_out_date": check_out.isoformat(),
            "adults": min(travelers, 2),
            **({"sort_by": SORT_BY[sort]} if sort in SORT_BY else {}),
            "currency": currency,
            "hl": "en",
        }
    )
    # Hotels without their own site link to the search on Google Hotels.
    google_hotels_page = results.get("search_metadata", {}).get("google_hotels_url", "")

    hotel_options = []
    for listing in results.get("properties", []):
        price_per_room = (listing.get("rate_per_night") or {}).get("extracted_lowest")
        if not price_per_room:
            continue  # no price for these dates
        hotel_options.append(
            HotelOption(
                name=listing["name"],
                nightly_cost=round(price_per_room * rooms),
                rooms=rooms,
                rating=listing.get("overall_rating") or 0,
                reviews=listing.get("reviews") or 0,
                location_rating=listing.get("location_rating") or 0,
                nearby=nearby_places(listing),
                link=listing.get("link") or google_hotels_page,
            )
        )
    return hotel_options


def nearby_places(listing: dict) -> list[str]:
    """Places near a hotel with how to get there, e.g. "Hagia Sophia (5 min walking)". Airports are
    left out: Google lists the nearest big one even when it's 13 hours away (Skardu)."""
    described = []
    for place in listing.get("nearby_places", []):
        if "airport" in place["name"].lower():
            continue
        ways_there = place.get("transportations") or []
        way = f" ({ways_there[0]['duration']} {ways_there[0]['type'].lower()})" if ways_there else ""
        described.append(place["name"] + way)
    return described[:NEARBY_SHOWN]


def flights(origin: str, destination: str, outbound: date, back: date, travelers: int, currency: str) -> list[FlightOption]:
    """Round trips, Google's best picks first, then the rest from the cheapest.
    origin and destination are airport codes, comma separated ("IST,SAW")."""
    results = search(
        {
            "engine": "google_flights",
            "departure_id": origin,
            "arrival_id": destination,
            "outbound_date": outbound.isoformat(),
            "return_date": back.isoformat(),
            "type": 1,  # round trip
            "adults": travelers,
            "currency": currency,
            "hl": "en",
        }
    )
    # Every option links to the search on Google Flights, where it can be booked.
    google_flights_page = results.get("search_metadata", {}).get("google_flights_url", "")
    itineraries = results.get("best_flights", []) + sorted(
        results.get("other_flights", []), key=lambda itinerary: itinerary.get("price") or inf
    )

    flight_options = []
    for itinerary in itineraries:
        legs = itinerary.get("flights") or []  # the flights on the way there, in order
        if not legs or not itinerary.get("price"):
            continue
        flight_options.append(
            FlightOption(
                airline=", ".join(dict.fromkeys(leg["airline"] for leg in legs)),
                price=itinerary["price"],  # round trip, for all travelers
                stops=len(legs) - 1,
                hours=round(itinerary["total_duration"] / 60, 1),
                departs=legs[0]["departure_airport"]["time"],
                arrives=legs[-1]["arrival_airport"]["time"],
                link=google_flights_page,
            )
        )
    return flight_options

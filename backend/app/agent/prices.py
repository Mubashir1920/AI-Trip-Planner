"""Web prices for what the planner priced itself: once the days are planned, changed or rebalanced, every
item without a source is looked up on the web (Tavily), and the price found replaces the model's estimate.
An item keeps its estimate only when the web gives no price for it.

Each item is looked up once per destination (price_checks keeps what was found, or that nothing was), so a
rebalance or a changed day only searches what's new. Items with the same name (breakfast on every day) share
a price, and all the meals share two searches for what food costs there. The costliest items are searched
first, at most MAX_PRICE_SEARCHES searches a pass. A price from the web stays the web's: when a rebalance
changes it, it's put back."""

import logging

from app.agent.common import PlannerError, announce, ask_llm, quoted_in
from app.agent.prompts import PRICES_PROMPT, describe_search_results
from app.agent.state import TripState
from app.schemas import FoundPrices, PlanItem, TripRequest, WebPrice, WebResult
from app.tools import tavily

logger = logging.getLogger(__name__)

MAX_PRICE_SEARCHES = 10  # Tavily searches a pass; items past them keep their estimates
RESULTS_PER_SEARCH = 3  # the top results of each search the model reads (keeps the request ~6,000 tokens)
# A web price this many times above or below the estimate is a misreading, e.g. a tour package for a walk.
MAX_PRICE_RATIO = 10


def price_key(trip: TripRequest, item: PlanItem) -> str:
    """What an item's web price is kept under: the place, the currency and the item's name."""
    return f"{trip.destination}|{trip.currency}|{' '.join(item.title.split())}".lower()


def price_searches(trip: TripRequest, item: PlanItem) -> tuple[str, ...]:
    """The searches for an item's price. "Breakfast Murree price" finds Murree Brewery's share price, and a
    search per meal finds no prices at a small place, so the meals share two searches: what food costs there
    per day (travel budget guides) and what its restaurants charge. Fares and tickets are searched as such."""
    place = trip.destination
    if item.category == "food":
        return (f"cost of food in {place} per day for tourists", f"meal prices in {place} restaurants {trip.currency}")
    kind = "fare" if item.category == "transport" else "ticket price"
    return (f"{item.title} {place} {kind} {trip.start_date.year}",)


def with_web_price(item: PlanItem, price: WebPrice | None, travelers: int) -> PlanItem:
    """The item at its web price, for the whole group, when one was found and it's believable. An item priced
    from it already gets it back if a rebalance changed it; one priced from research keeps its own."""
    if not price or not price.source_url or price.price <= 0 or item.estimated_cost <= 0:
        return item
    cost = round(price.price * (travelers if price.per == "person" else 1))
    if item.source_url == price.source_url:
        return item if item.estimated_cost == cost else item.model_copy(update={"estimated_cost": cost})
    if item.source_url or not item.estimated_cost / MAX_PRICE_RATIO <= cost <= item.estimated_cost * MAX_PRICE_RATIO:
        return item
    return item.model_copy(update={"estimated_cost": cost, "source_url": price.source_url})


def look_up_prices(trip: TripRequest, items: list[PlanItem]) -> list[WebPrice] | None:
    """The web price of each item (no source_url: the results had none), or None if the model failed."""
    # Each search once (the meals share theirs), all at once; an item's results are its searches' together.
    groups = list(dict.fromkeys(price_searches(trip, item) for item in items))
    queries = list(dict.fromkeys(query for group in groups for query in group))
    by_query = dict(zip(queries, tavily.search_each([(query, False) for query in queries])))
    found: dict[tuple[str, ...], list[WebResult]] = {
        group: list({result.url: result for query in group for result in by_query[query][:RESULTS_PER_SEARCH]}.values())
        for group in groups
    }

    # The model reads each item's price out of its searches' results. Gemini: the results are ~6,000 tokens.
    sections = []
    for number, group in enumerate(groups, start=1):
        listed = "\n".join(
            f"Item {item_number}: {item.title} ({item.category}): {item.description}"
            for item_number, item in enumerate(items, start=1)
            if price_searches(trip, item) == group
        )
        results = describe_search_results(found[group]) or "No results."
        sections.append(f"Search {number}: {' / '.join(group)}\n\n{results}\n\nItems to price from search {number}:\n{listed}")
    people = f"{trip.travelers} {'person' if trip.travelers == 1 else 'people'}"
    try:
        answer = ask_llm(
            FoundPrices,
            PRICES_PROMPT.format(destination=trip.destination, travelers=people, currency=trip.currency),
            "\n\n---\n\n".join(sections),
            "The price check failed.",
            primary="gemini",
        )
    except PlannerError:
        logger.warning("Price check failed", exc_info=True)
        return None

    # Keep a price only when its link is one of the results of that item's searches and the words it comes from
    # are in that result: models make links up, and put one result's link on another's price.
    prices = [WebPrice(price=0, per="group", source_url="") for _ in items]
    for price in answer.prices:
        if not 1 <= price.item <= len(items) or price.price <= 0:
            continue
        results = found[price_searches(trip, items[price.item - 1])]
        source = next((result for result in results if result.url == price.source_url), None)
        if source and quoted_in(price.quote, f"{source.title}\n{source.content}"):
            prices[price.item - 1] = WebPrice(price=price.price, per=price.per, source_url=price.source_url)
    return prices


def check_prices(state: TripState) -> TripState:
    trip, day_plans = state["trip"], state["day_plans"]
    checked = dict(state.get("price_checks") or {})

    # The items the planner priced itself, by name, the costliest first (all of a name's items together).
    estimated: dict[str, list[PlanItem]] = {}
    for day in day_plans:
        for item in day.items:
            if item.estimated_cost > 0 and not item.source_url:
                estimated.setdefault(price_key(trip, item), []).append(item)
    by_cost = sorted(estimated, key=lambda key: sum(item.estimated_cost for item in estimated[key]), reverse=True)

    # Look up the ones not looked up before, as many as MAX_PRICE_SEARCHES searches cover. If the model fails,
    # nothing is kept: the next pass tries again.
    to_search: list[str] = []
    queries: set[str] = set()
    for key in by_cost:
        searches = set(price_searches(trip, estimated[key][0]))
        if key in checked or len(queries | searches) > MAX_PRICE_SEARCHES:
            continue
        to_search.append(key)
        queries |= searches
    if to_search and tavily.configured():
        announce("check_prices")
        prices = look_up_prices(trip, [estimated[key][0] for key in to_search])
        if prices:
            checked.update(zip(to_search, prices))

    # Every item at its web price where there is one (and back at it, if a rebalance changed it).
    priced_days = [
        day.model_copy(
            update={"items": [with_web_price(item, checked.get(price_key(trip, item)), trip.travelers) for item in day.items]}
        )
        for day in day_plans
    ]
    if priced_days == day_plans and checked == (state.get("price_checks") or {}):
        return {}
    return {"day_plans": priced_days, "price_checks": checked}

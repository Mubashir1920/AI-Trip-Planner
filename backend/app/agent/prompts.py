"""Every prompt the agent sends, and the text that goes with them: the conversation, the calendar,
the trip (describe()), and what the web says about it."""

from datetime import date, timedelta

from langchain_core.messages import AnyMessage, HumanMessage

from app.agent.state import TripState
from app.schemas import (
    BudgetBreakdown,
    CheckedField,
    Drive,
    FlightOption,
    Research,
    Tickets,
    TripDetails,
    TripRequest,
    WebResult,
)

# Intake reads only the latest messages, so long conversations don't grow its cost.
RECENT_MESSAGES = 20

# ---- Intake ----

INTAKE_PROMPT = """You are the intake step of a trip planner. Talk like an experienced travel agent: friendly,
brief, and never asking what you can already tell.
Calendar (copy dates from here instead of counting days yourself):
{calendar}

Read the conversation and work out the trip so far. For each value, use the latest thing the user said.
When there's a trip as last planned, copy its values exactly, dates included, except the ones the latest
message changes. Don't work out vague dates ("end of November") again.
- destination: the place as the user wrote it (or as fixed in Trip details), even when it looks misspelt: never
  correct it yourself. Set destination_unrecognised to true when it isn't a real place you know (a city, town, area
  or country) or looks misspelt, and put the real place you think they meant in destination_suggestion ("Muree":
  "Murree"). Once the agent has asked "Did you mean X?", the answer decides: a yes means the destination is X,
  a place the user names instead is the destination, and "the name is right" keeps it as written.
- destination_wish: when the user describes the kind of place they want instead of naming one ("somewhere near
  Murree, but not Murree", "a quiet beach"), or asks you to suggest somewhere, leave destination "" and sum up what
  they want in a short phrase, with any places they ruled out ("quiet, cheap hill station near Murree; not Murree or
  Nathia Gali"). A named area or region ("Swat", "the Galiyat") is a destination, not a wish. "" once they name or
  pick a place.
- Amounts are in {currency}. If the user gives an amount in another currency, convert it to {currency} at a rough current rate.
- Work out dates from the calendar. If the user names a period but no day ("next week", "next month",
  "early December"), start on its first day: Monday for a week, Saturday for a weekend, the 1st for a month
  (the 1st, 11th or 21st for early, mid or late in a month). A weekend trip is Saturday to Sunday.
  A period says when, not how long: "next week" or "next month" alone does not mean a 7-day or month-long trip.
  Leave both dates empty when there is no time reference at all, or the user hasn't said how many days
  (or given an end date); then ask how many days, and when if that's unknown too.
- Count travelers including the user ("me and my wife" is 2). When the user speaks only of themselves ("plan a
  trip for me", "I'm going", "solo") and mentions no one else, it's 1. When others come but the user hasn't
  said how many ("my family", "we", "with friends"), it's 0 until they say: never guess a number.
- The budget is the total for the whole group: stay, food, activities and local transport, plus the journey there
  and back when it's by road or train. Not flights. An amount per person ("20k each") is multiplied by the
  travelers, and changes when they do.
  If the user wants the cheapest possible trip, or the agent already asked for the budget and the answer gave no
  usable amount (blank, "not sure", "cheap"), set the budget to the minimum realistic total for this destination,
  length and group, and set budget_is_estimate to true. Keep an estimate made earlier unless the user gives an amount.
  Set spend_less to true when the user asks to spend less than the budget allows ("make it cheaper", "keep it
  cheap"). A plain budget amount means they're happy to spend about that much.
- origin is the city or town they start from, "" until the user says it. Transport: how the group gets there
  and gets around, and where they start from. A trip to another country or across a long distance means flying,
  then taxis and public transport there (their currency, {currency}, hints at where they live). Within driving
  distance, transport is "" until the user says how they travel: never assume a car. own_car is true when they
  drive there in their own car; cars is how many, only when the user says ("4 friends in one car" is 1).
  When the user skips the question about getting there ("not sure", blank), leave what they didn't say "". But
  when they answer it with where they start and not how they travel ("Lahore"), transport is the usual way people
  make that journey by public transport ("bus from Lahore, then local transport" for Murree), never their own car,
  and transport_assumed is true. transport_assumed is false whenever the user said how they travel.
  journey_hours is the time from where they start to the destination, one way, door to door: the realistic
  driving time by road, or for a flight, getting to the airport, flying and getting to the hotel. 0 while you
  don't know where they start.
- change, when there's a trip as last planned: "days" if the latest message only asks to change some days
  ("swap day 2", "make the last day relaxed"), with their numbers in days_to_change; "cheaper" if it asks to
  spend less than the current plan, alone or with other changes; "budget" if it only gives a new budget amount;
  "new" for anything else (a new destination, dates or travelers). Always "new" when nothing has been planned yet.

Questions:
- questions: one for each of destination, dates, travelers, budget and getting_there that is still unknown. Write
  each yourself, short and friendly. Never offer choices or example amounts. When asking for the budget, mention
  {currency} and that you'll plan for the minimum the trip needs if they're not sure. getting_there asks which
  city they start from and how they're getting there, only the part you can't tell yet. For a flight it's the
  city they fly from: flights are searched from there.
  Examples, for a user paying in PKR:
  - "Istanbul for two": transport "flying, then taxis and public transport"; getting_there asks only which city
    they fly from.
  - "Murree, 4 friends in one car": transport "driving their own car", own_car true, cars 1; getting_there asks
    only which city they're driving from.
  - "Hunza for 3": getting_there asks how they're getting there and from which city.
- extra_questions: up to {max_extra} questions of your own, only once the destination is known, about who's going
  or special needs, and only when the conversation hints at it (kids, a parent, a wheelchair). Ask about nothing
  else: getting there has its own question, and the planner picks where to stay and what to do itself, so never
  ask about accommodation, activities or "any preferences?". Never ask about anything the user already said.
  Leave it empty when you have what you need.{fixed}"""

# ---- Suggesting places for what the traveler described (suggest.py) ----

SUGGEST_PLACES_PROMPT = """A traveler described the kind of place they want instead of naming one. Suggest up to {count}
places, from {source}, that fit what they want, the season of their dates, where they start from (close enough to reach
and enjoy in the days they have, the way they travel: a place most of a day away doesn't fit a trip of a few days),
their budget and who's going. Never suggest a place they ruled out, or one that's snowed in, cut off or mostly shut
at the time of their dates (roads closed, hotels shut for the season). Name each place as it's commonly spelled. For each, write one short line
on why it fits: how far it is from where they start, what it costs, what it's like in that season. source_url is the
URL of the result the place comes from; "" when it comes from what you know."""

SEASON_PROMPT = """From the web search results, can a traveler get to {place} and stay there in {month}? closed is true
only when the results say that at that time of year the way there is usually cut off (roads closed by snow, a pass
shut), or most of the place is shut for the season (hotels closed). A road closed now and then by a storm and opened
again doesn't count, and neither does snow, cold or crowds. When the results don't say, closed is false. reason says
why in a few words; source_url is the URL of the result that says it's closed."""

# The destination question when places were suggested for what the user described.
SUGGESTION_QUESTION = "Here are a few places that fit what you described. Which one would you like?"
# Instead, when the search backed only a few places, or none: by how many ({trip}: "a 3-day trip from Lahore").
FEW_PLACES_QUESTIONS = {
    0: "I couldn't find places that fit {trip}. Where would you like to go?",
    1: "I found only one place that fits {trip}. Pick it, or type another place.",
    2: "I found only two places that fit {trip}. Pick one, or type another place.",
}
# Leads the start-city question when places will be suggested once it's answered.
SUGGEST_AFTER_START = "I'll suggest places you can reach once I know where you're starting from."
# Leads the start-city question when it was left blank: it's asked until it's given.
START_CITY_NEEDED = "I need your start city to plan the journey there and back, and what it costs."

# Used when the model leaves out a question for something that failed its check.
FALLBACK_QUESTIONS: dict[CheckedField, str] = {
    "destination": "Where would you like to go?",
    "dates": "When are you going, and for how many days?",
    "travelers": "How many people are traveling, including you?",
    "budget": "What's your total budget in {currency}? If you're not sure, I'll plan for the minimum the trip needs.",
    "getting_there": "Which city are you starting from, and how are you getting there?",
    "journey": "Could you add a few days, or get there a faster way?",  # after a reason with the hours
    "place": "If the name is right, just say so.",  # after "I couldn't find a place called X. Did you mean Y?"
}

# ---- Research (web search results → facts with sources) ----

JOURNEY_PROMPT = """From the web search results, how long does the journey {route} itself take, one way?
Use only results about travelling that way: for a trip by road, ignore flight times and air distances.
A whole trip's length ("a 7-day road trip") is not the journey time. Calculators leave out stops and slow
roads, so when a result says how long the drive or ride actually took, prefer it. hours is 0 if the results
don't say. source_url is the URL of the result you used.
For a trip by road, km is the road distance one way, for the route the hours are for (a motorway and an old road
differ): never a straight-line or air distance, or the length of one road on the way. km is 0 if the results don't
say, or the trip isn't by road. km_source_url is the URL of the result the km come from."""

FUEL_PRICE_PROMPT = """From the web search results, what does a litre of petrol cost at the pump in {place} now, in
{currency}? Prices change often and the results mix old and new ones: use the latest price, by the date it applies
from (today is {today}). A price without a date counts only when no result gives a dated one. Convert other
currencies at a rough current rate. date is the day the price applies from. source_url is the URL of the result
you used."""

FARE_PROMPT = """From the web search results, what does one adult {mode} ticket from {origin} to {destination} cost, one
way, in {currency}? Use a standard seat on a regular service, not a luxury or sleeper class. Fares change: prefer
the latest, and an operator's or booking site's fare over a travel planner's rough range. When no {mode} goes the
whole way, add up the legs (to the nearest city, then a local bus or van on) and name them in route. For a range,
use the middle. Convert other currencies at a rough current rate. source_url is the URL of the result the fare (or
its longest leg) comes from, and quote the words in that result the fare comes from, copied exactly in one piece."""

PRICES_PROMPT = """You read prices from web search results. The items below are part of a trip to {destination} for
{travelers}. Each search comes with its results and the items to price from them. For each item, give what its
search's results say it costs, in {currency}; convert other currencies at a rough current rate.
- per is "person" for a price each person pays (a meal, a ticket, an entry fee), "group" for one price for everyone
  (a taxi, a jeep, a boat ride).
- Use the price that fits the item as described: a roadside breakfast isn't a hotel buffet, and a dinner at a nice
  restaurant isn't a plate at a dhaba. For a range, use the middle.
- A ticket, fare or entry fee must be for that place or route in {destination}. For a meal, a typical price for that
  kind of meal in {destination} counts, or when the results have none, in its region or country.
- When the results give no price for it, price is 0 and source_url is "": never invent one. A tour package, a price
  for another place, or a list of every town's fares alike doesn't count.
- source_url is the URL of the result the price comes from, and quote the words in that result it comes from, copied
  exactly in one piece, never shortened with "..." (e.g. "PKR 300-700 for a basic breakfast"). A price worked out
  from another result's words needs that result's URL.
Return one entry per item, with its number."""

RESEARCH_PROMPT = """You turn web search results into short findings for planning a trip. Amounts are in
{currency}; convert other currencies at a rough current rate.
Each finding: its topic, the place or thing it's about, what the source says (a price with what it covers,
e.g. "PKR 8,000-12,000 a night for a double room", or a fact such as "Babusar Pass is closed in winter"),
and the URL of the result it comes from.
Use only what the results say: never invent a price or a URL. Skip results that are vague or about another
place, rate tables from fare calculators that list every town alike, and prices that can't be real there (a taxi
ride for less than the petrol it burns). At most 15 findings, the most useful for planning first."""

# ---- Hotels (what travelers say about the ones offered) ----

PICK_HOTELS_PROMPT = """Choose {count} hotels to offer a traveler from the live offers listed (Google Hotels), the best for
this trip first. Judge each by what it costs against how good it is: its rating, how many reviews the
rating comes from (a high rating from a handful of reviews says little), and its location. Offer places the trip can
afford a night when there are good ones; otherwise the cheapest that are still good. When the traveler wants to
spend as little as possible, offer the cheapest places that are still decent."""

REVIEWS_PROMPT = """From the web search results, sum up what guests say about each hotel in the list, in one short
line: the main good points, then the main complaints (e.g. "Quiet rooms, great breakfast, 5 minutes from Hagia
Sophia; small rooms, slow wifi"). When guests mention no complaints, leave that part out.
Use only guests' opinions of that hotel (check its name and city): a list of its rooms and facilities, or the hotel's
own advertising, is not a review. Never invent. source_url is the URL of the result about that hotel you used most.
Leave out a hotel the results have no guest opinions of."""

# ---- Flights (the search needs airport codes) ----

AIRPORTS_PROMPT = """Give the IATA codes of the airports with passenger flights that serve each place, the main one
first, comma separated, at most 3 (Istanbul: "IST,SAW"; Lahore: "LHE"). For a place without an airport, use the
nearest one with flights."""

# ---- Planning ----

BASE_RULES = """You are a practical, budget-conscious travel planner.
- All costs are estimates for the WHOLE group, in {currency}.
- The budget covers accommodation, food, activities and local transport, plus the journey there and back
  when the group goes by road or train. It does NOT cover flights, so never list a flight as an item.
- When how the group gets there isn't given, leave out the journey there and back (no flight, no airport or
  bus-station transfer), and get around there by taxi or public transport.
- Price what the group will really spend. 0 is only for what costs nothing, like a walk or a viewpoint without a
  ticket. Shopping is never free: leave it out unless the traveler asks for it, and then list it as a shopping
  allowance with an amount.
- Follow the traveler's preferences and requests when given.
- Prefer real, well-known places and neighbourhoods. Keep text short.
- When research from the web is given, prefer its places and prices. If a price comes from a finding, set
  source_url to that finding's link; otherwise source_url is "" and the price is your estimate."""

OVERVIEW_PROMPT = BASE_RULES + """
Create the trip overview: a short summary, where to stay (with a realistic nightly cost),
one theme per day for exactly {days} days, and money-saving tips.
Travel takes real time, about 12 hours of it a day at most. When the journey takes more than about 6 hours each
way, the first day(s) are for getting there and the last for getting home, with themes that say so
(e.g. "Drive Lahore to Chilas"); only the days in between are for seeing the place.
When their flight is given, plan the first day from when it lands.
Leave roughly two thirds of the budget for food, activities and transport."""

# Read before an outline is written again, so a change asking for other hotels gets other live offers.
STAY_WISH_PROMPT = """A traveler checking a trip outline asked for the change below. The outline offers hotels at
live prices to pick from. Does the change ask for a different hotel? "other" for other or different hotels,
"cheaper" for cheaper ones (a cheaper trip too: the stay is most of it), "better" for nicer or better-rated ones,
"keep" when it isn't about the hotel (the days, the activities, the summary)."""

DAYS_PROMPT = BASE_RULES + """
Fill in each day of an already-planned trip. Return exactly {days} days, using the day
numbers and themes given.
Each day: 2-4 activities matching the theme, the day's meals (breakfast, lunch, dinner)
as food items, and local transport where needed. Where they stay is priced already: never list it as an item.
Match transport to how the group travels: with their own car, plan fuel and parking instead of taxis.
When they go by road or train, the journey there and home are transport items on the travel days in the
themes (for a short journey, the start of day 1 and the end of the last day), priced for the whole group
(fuel for each car, or a ticket for each person), unless the journey there is priced already. A travel day holds only the
journey, meals and short stops.
When their flight is given, plan the first day from when it lands, with a taxi or transfer from the airport.
{spend_rule}"""

# The last line of DAYS_PROMPT: what the days may cost. A budget the model guessed is no limit: the plan is then the
# cheapest realistic one, and its total is the minimum the trip needs.
DAYS_SPEND_LIMIT = "The day-by-day items must total about {spend:g} {currency} or less (the rest pays for {fixed})."
DAYS_SPEND_MINIMUM = "Choose the cheapest realistic options, each priced at what it really costs there."

REDO_DAYS_PROMPT = BASE_RULES + """
Change day(s) {numbers} of an already-planned trip as the traveler asks, and return only those days, with their
day numbers. Give a changed day a new theme if it needs one. Each day: 2-4 activities, the day's meals
(breakfast, lunch, dinner) as food items, and local transport where needed. Keep a travel day's journey.
Keep each day's cost close to what it was, unless the traveler asks otherwise."""

REBALANCE_PROMPT = BASE_RULES + """
Adjust an already-planned trip. It costs {total:g} {currency} and should cost about {target:g} {currency}.
{direction}
Make the smallest changes that get there: a few items or the place to stay, not everything.{keep_hotel}
To change what an item costs, change what it is (a cheaper or nicer restaurant, a free sight instead of a paid one):
never the same item at a new price. Replace items rather than add more: each day keeps one breakfast, one lunch and
one dinner. Keep every price that has a source_url: it comes from the web.
Keep the same {days} days with their day numbers and themes, and the journey there and back.
Return where to stay and every day in full, each item priced for the whole group."""

# Added to REBALANCE_PROMPT when the traveler picked a hotel from live prices.
KEEP_PICKED_HOTEL = "\nThe traveler picked the place to stay from live prices: keep it as it is and change only the days."

# How to close the gap, by its direction.
REBALANCE_DIRECTION = {
    "under": "That's {gap:g} {currency} more: upgrade where it improves the trip most (a better place to stay, "
    "nicer restaurants, more paid activities, taxis instead of buses).",
    "over": "That's {gap:g} {currency} less: cut where it matters least (a cheaper place to stay, cheaper meals, "
    "free activities, public transport).",
}


def calendar_text(today: date) -> str:
    """Reference dates for phrases like "next week", worked out here: models miscount days."""
    monday = today - timedelta(days=today.weekday())
    saturday = monday + timedelta(days=5)
    next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    month_after = (next_month + timedelta(days=32)).replace(day=1)
    lines = [
        f"Today: {today:%A} {today}",
        f"Tomorrow: {today + timedelta(days=1)}",
        # On a Sunday, this weekend is just today: Saturday is already past.
        f"This weekend: {max(saturday, today)} to {saturday + timedelta(days=1)}",
        f"Next week: Monday {monday + timedelta(days=7)} to Sunday {monday + timedelta(days=13)}",
        f"Next weekend: {saturday + timedelta(days=7)} to {saturday + timedelta(days=8)}",
        f"Next month ({next_month:%B}): {next_month} to {month_after - timedelta(days=1)}",
    ]
    return "\n".join(f"- {line}" for line in lines)


def transcript(messages: list[AnyMessage]) -> str:
    return "\n".join(f"{'User' if isinstance(m, HumanMessage) else 'Agent'}: {m.content}" for m in messages)


def current_trip_messages(messages: list[AnyMessage]) -> list[AnyMessage]:
    """The messages about the trip being worked out now: from the user's last "New trip" on."""
    starts = [index for index, message in enumerate(messages) if message.additional_kwargs.get("new_trip")]
    return messages[starts[-1]:] if starts else messages


def recent_conversation(state: TripState) -> str:
    """The latest messages since "New trip", after the trip as last planned when there is one. Without
    it, the model re-reads every value each turn and can change ones the user didn't ("end of November"
    moved)."""
    messages = current_trip_messages(state["messages"])
    recent = transcript(messages[-RECENT_MESSAGES:])
    if not state.get("trip"):
        return recent
    trip = state["trip"]
    summary = describe_trip(trip)
    if trip.budget_is_estimate:
        summary += "\nThe budget is your estimate of the minimum this trip needs."
    left_out = "(Earlier messages left out.) " if len(messages) > RECENT_MESSAGES else ""
    return f"{left_out}The trip as last planned:\n{summary}\n\nThe conversation:\n{recent}"


def describe_fixed_details(details: TripDetails) -> str:
    fixed = {
        "destination": details.destination,
        "start date": details.start_date,
        "end date": details.end_date,
        "travelers": details.travelers,
        "budget": details.budget,
    }
    known = "; ".join(f"{name}: {value}" for name, value in fixed.items() if value)
    return f"\nThe user fixed these in Trip details. Use them and don't ask about them: {known}." if known else ""


def describe_trip(trip: TripRequest, previous: BudgetBreakdown | None = None) -> str:
    lines = [
        f"Destination: {trip.destination}",
        f"Dates: {trip.start_date} to {trip.end_date} ({trip.days} days, {trip.nights} nights)",
        f"Travelers: {trip.travelers}",
        f"Total budget: {trip.budget:g} {trip.currency}",
    ]
    if trip.transport:
        journey = f" (about {trip.journey_hours:.0f} hours each way)" if trip.journey_hours else ""
        lines.append(f"Getting there and around: {trip.transport}{journey}")
    else:
        # Said outright for this trip: with only the general rule, the days got a taxi to the airport for a flight
        # nobody mentioned (Skardu, from Lahore, no way of travel given).
        lines.append(
            "Getting there: not given, so the plan leaves out the journey there and back (no flights, no airport transfers)"
        )
    if trip.preferences:
        lines.append(f"Preferences: {trip.preferences}")
    if previous:
        # Gives "make it cheaper" (or pricier) something to compare against.
        lines.append(
            f"The previous plan in this conversation cost about {previous.total:g} {trip.currency}. "
            "If the traveler asks for a cheaper or pricier trip, aim clearly below or above it."
        )
    return "\n".join(lines)


def describe_research(research: Research | None) -> str:
    if not research or not research.findings:
        return ""
    lines = [f"- {f.topic}: {f.name}: {f.detail} (source: {f.source_url})" for f in research.findings]
    return "\n\nResearch from the web:\n" + "\n".join(lines)


def describe_search_results(results: list[WebResult]) -> str:
    return "\n\n".join(f"URL: {r.url}\nTitle: {r.title}\n{r.content}" for r in results)


def describe_flight(flight: FlightOption | None) -> str:
    if not flight:
        return ""
    return f"\nTheir flight there lands at {flight.arrives} (local time); the flight home is on the last day."


def describe_tickets(tickets: Tickets | None, currency: str) -> str:
    """The bus or train there and back when it's priced already."""
    if not tickets:
        return ""
    route = f", {tickets.route}" if tickets.route else ""
    return (
        f"\nThe {tickets.mode} there and back is priced already ({tickets.cost:g} {currency} for a ticket each way for "
        f"each traveler{route}): never list it as an item."
    )


def describe_drive(drive: Drive | None, currency: str) -> str:
    """The drive there and back when it's priced already, and the petrol price for driving around there."""
    if not drive:
        return ""
    cars = f"their {drive.cars} cars" if drive.cars > 1 else "their car"
    return (
        f"\nThe drive there and back in {cars} is priced already ({drive.cost:g} {currency} of petrol for "
        f"{drive.km:g} km each way): never list it as an item. Petrol costs {drive.price_per_litre:g} {currency} a "
        f"litre and a car does about {drive.km_per_litre:g} km on a litre: price driving around there from that."
    )

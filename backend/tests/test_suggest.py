"""The suggestion step: places for what the user described, from a web search, each with a link that's really
one of the results; from the model's own knowledge (no links) when the search can't help."""

from datetime import date

import pytest
from intake_reading import reading

from app.agent import suggest
from app.agent.common import PlannerError
from app.agent.suggest import suggest_places, suggestion_queries, suggestion_query
from app.schemas import JourneyTime, PlaceOption, PlaceSuggestions, SeasonCheck, WebResult

WISH = "quiet hill station near Murree; not Murree or Nathia Gali"
GUIDE, TRIPS = "https://guide.example/galiyat", "https://trips.example/murree"
RESULTS = [
    WebResult(
        title="Galiyat guide",
        url=GUIDE,
        content="Ayubia, Dunga Gali, Changla Gali, Ghora Gali and Bhurban are quieter than Murree.",
    ),
    WebResult(title="Day trips from Murree", url=TRIPS, content="Patriata has a chairlift and cheap guesthouses."),
]


def place(name: str, url: str = GUIDE) -> PlaceOption:
    return PlaceOption(name=name, reason="Fits the trip", source_url=url)


class FakeWeb:
    """The search and the model, faked. answers: what each model call returns (an exception is raised);
    search: every search's results, or an exception to raise; results_for: one query's results, over search.
    calls and searched record what was asked (searches run at the same time: in any order)."""

    def __init__(self):
        self.configured = True
        self.search: list[WebResult] | Exception = RESULTS
        self.results_for: dict[str, list[WebResult]] = {}
        self.answers: list[PlaceSuggestions | Exception] = []
        self.calls: list[str] = []
        self.searched: list[str] = []
        self.hours: dict[str, float] = {}  # each place's travel time from the start city; not there: not found
        self.looked_up: list[tuple[str, str, str]] = []  # (origin, place, transport)
        self.shut: dict[str, str] = {}  # places the web says are shut for the season, with why
        self.season_checked: list[tuple[str, date]] = []  # (place, trip start)

    def do_search(self, query: str, recent: bool = False) -> list[WebResult]:
        self.searched.append(query)
        if query in self.results_for:
            return self.results_for[query]
        if isinstance(self.search, Exception):
            raise self.search
        return self.search

    def find_journey_time(self, origin: str, destination: str, transport: str) -> JourneyTime | None:
        self.looked_up.append((origin, destination, transport))
        hours = self.hours.get(destination)
        return JourneyTime(hours=hours, source_url="https://times.example") if hours else None

    def season_closure(self, place: str, start: date) -> SeasonCheck | None:
        self.season_checked.append((place, start))
        reason = self.shut.get(place)
        return SeasonCheck(closed=True, reason=reason, source_url="https://season.example") if reason else None

    def ask_llm(self, schema, prompt, request, failure, primary):
        self.calls.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def web(monkeypatch) -> FakeWeb:
    fake = FakeWeb()
    monkeypatch.setattr(suggest.tavily, "configured", lambda: fake.configured)
    monkeypatch.setattr(suggest.tavily, "search", fake.do_search)
    monkeypatch.setattr(suggest, "ask_llm", fake.ask_llm)
    monkeypatch.setattr(suggest, "find_journey_time", fake.find_journey_time)
    monkeypatch.setattr(suggest, "season_closure", fake.season_closure)
    monkeypatch.setattr(suggest, "announce", lambda step: None)
    return fake


def suggest_for_wish() -> list[PlaceOption]:
    return suggest_places(reading(destination_wish=WISH), "PKR", date(2026, 12, 11))


def test_the_query_has_the_wish_and_month():
    assert suggestion_query("quiet hill station near Murree", date(2026, 12, 11)) == "quiet hill station near Murree: places to visit in December"
    assert suggestion_query("a quiet beach", None) == "a quiet beach: places to visit"


def test_a_long_wish_is_trimmed():
    assert suggestion_query("x" * 500, None) == "x" * 200 + ": places to visit"


def test_the_query_starts_from_the_start_city():
    # A bare "north" searched alone found north India for a traveler in Lahore.
    query = suggestion_query("north region by bus", date(2026, 12, 11), "Lahore")
    assert query == "north region by bus: places to visit from Lahore in December"


def test_the_query_has_the_trip_length():
    # "Northern areas" guides favor valleys 12+ hours away; a weekend needs weekend places.
    query = suggestion_query("north region by bus", date(2026, 12, 11), "Lahore", 3)
    assert query == "north region by bus: places to visit from Lahore for 3 days in December"
    assert suggestion_query("a quiet beach", None, "", 1) == "a quiet beach: places to visit for 1 day"


def test_a_second_search_looks_near_the_start_city():
    # One search for "north" from Lahore found Pakistan-wide guides: one place was close enough for a weekend.
    queries = suggestion_queries("north region by bus", date(2026, 12, 11), "Lahore", 3)
    assert queries == [
        suggestion_query("north region by bus", date(2026, 12, 11), "Lahore", 3),
        "places near Lahore for a 3-day trip: north region by bus",
    ]
    assert suggestion_queries("a quiet beach", None) == [suggestion_query("a quiet beach", None)]


def test_both_searches_are_read_together(web):
    first, second = suggestion_queries(WISH, date(2026, 12, 11), "Lahore", 3)
    web.results_for = {first: RESULTS[:1], second: RESULTS[1:]}
    web.answers = [PlaceSuggestions(places=[place("Ayubia"), place("Patriata", TRIPS)])]
    assert [p.name for p in suggest_for_wish()] == ["Ayubia", "Patriata"]
    assert "Galiyat guide" in web.calls[0] and "Day trips from Murree" in web.calls[0]


def test_keeps_only_places_whose_link_is_a_result(web):
    web.answers = [PlaceSuggestions(places=[place("Ayubia"), place("Made-up Gali", "https://invented.example"), place("Patriata", TRIPS)])]
    places = suggest_for_wish()
    assert [(p.name, p.source_url) for p in places] == [("Ayubia", GUIDE), ("Patriata", TRIPS)]
    # With reading()'s start city and dates.
    assert sorted(web.searched) == sorted(suggestion_queries(WISH, date(2026, 12, 11), "Lahore", 3))


def test_drops_a_place_its_link_does_not_mention(web):
    # The guide is a real result, but it says nothing about Kotli Sattian.
    web.answers = [PlaceSuggestions(places=[place("Ayubia"), place("Kotli Sattian"), place("Patriata", TRIPS)])]
    assert [p.name for p in suggest_for_wish()] == ["Ayubia", "Patriata"]


def test_a_name_matches_however_it_is_spaced(web):
    # The guide writes "Dunga Gali" and "Changla Gali".
    web.answers = [PlaceSuggestions(places=[place("Dungagali"), place("changla gali")])]
    assert [p.name for p in suggest_for_wish()] == ["Dungagali", "changla gali"]


def test_caps_at_four_and_drops_repeats(web):
    names = ["Ayubia", "ayubia", "Dunga Gali", "Changla Gali", "Ghora Gali", "Bhurban"]
    web.answers = [PlaceSuggestions(places=[place(name) for name in names])]
    places = suggest_for_wish()
    assert len(places) == 4 and len({p.name.lower() for p in places}) == 4


def test_a_place_too_far_for_the_trip_is_dropped(web):
    # Friday to Sunday: at most 9 hours there (3 a day). A place whose time isn't found is kept.
    web.hours = {"Ayubia": 9, "Patriata": 10}
    web.answers = [PlaceSuggestions(places=[place("Ayubia"), place("Patriata", TRIPS), place("Dunga Gali")])]
    assert [p.name for p in suggest_for_wish()] == ["Ayubia", "Dunga Gali"]
    assert ("Lahore", "Patriata", "bus from Lahore") in web.looked_up  # reading()'s start city and transport


def test_a_place_shut_for_the_season_is_dropped(web):
    web.shut = {"Patriata": "chairlift and road shut by snow"}
    web.answers = [PlaceSuggestions(places=[place("Ayubia"), place("Patriata", TRIPS)])]
    assert [p.name for p in suggest_for_wish()] == ["Ayubia"]
    assert ("Patriata", date(2026, 12, 11)) in web.season_checked


def test_no_checks_before_the_dates_are_known(web):
    web.hours, web.shut = {"Ayubia": 30}, {"Ayubia": "snowed in"}
    web.answers = [PlaceSuggestions(places=[place("Ayubia")])]
    places = suggest_places(reading(destination_wish=WISH, start_date="", end_date=""), "PKR", None)
    assert [p.name for p in places] == ["Ayubia"] and web.looked_up == [] and web.season_checked == []


def test_falls_back_to_the_models_knowledge_when_the_search_fails(web):
    web.search = RuntimeError("Tavily is down")
    web.answers = [PlaceSuggestions(places=[place("Ayubia")])]
    places = suggest_for_wish()
    assert [(p.name, p.source_url) for p in places] == [("Ayubia", "")] and len(web.calls) == 1
    assert "Search results" not in web.calls[0]


def test_few_places_found_are_not_topped_up(web):
    # Only what the search backs up: the card says how few were found, not the model's own picks.
    web.answers = [PlaceSuggestions(places=[place("Ayubia")])]
    assert [p.name for p in suggest_for_wish()] == ["Ayubia"] and len(web.calls) == 1


def test_no_places_when_the_search_backs_none(web):
    web.answers = [
        PlaceSuggestions(places=[place("Made-up Gali", "https://invented.example")]),
        PlaceSuggestions(places=[place("Ayubia")]),
    ]
    assert suggest_for_wish() == [] and len(web.calls) == 1


def test_without_tavily_it_suggests_from_knowledge(web):
    web.configured = False
    web.answers = [PlaceSuggestions(places=[place("Ayubia")])]
    places = suggest_for_wish()
    assert [p.source_url for p in places] == [""] and len(web.calls) == 1
    assert web.searched == []


def test_no_suggestions_when_the_model_fails(web):
    web.answers = [PlannerError("The model is down")]
    assert suggest_for_wish() == []

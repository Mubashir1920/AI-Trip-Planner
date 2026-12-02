"""A described place gets a destination question with places to pick, searched once per wish and start city,
after the start city is known; a destination in the Trip details panel needs none."""

from datetime import date

from intake_reading import reading
from langchain_core.messages import AIMessage, HumanMessage

from app.agent import intake, suggest
from app.agent.prompts import SUGGEST_AFTER_START, SUGGESTION_QUESTION
from app.agent.suggest import suggestion_key
from app.schemas import PlaceOption, TripDetails

WISH = "quiet hill station near Murree; not Murree"
KEY = suggestion_key(reading(destination_wish=WISH))  # with reading()'s start city, Lahore
PLACES = [
    PlaceOption(name="Ayubia", reason="Pine walks", source_url="https://a.example"),
    PlaceOption(name="Patriata", reason="Chairlift", source_url="https://b.example"),
    PlaceOption(name="Bhurban", reason="Views over the hills", source_url="https://c.example"),
]
NAMES = ["Ayubia", "Patriata", "Bhurban"]


def understand(
    monkeypatch,
    wish: str,
    details: TripDetails = TripDetails(),
    saved: dict | None = None,
    messages: list | None = None,
    found: list[PlaceOption] = PLACES,
    **reading_values,
):
    """Runs understand_request on a reading with this wish (and reading_values), the search finding found;
    returns its state update, the wishes searched for, and the start dates they were searched with."""
    searched, starts = [], []

    def fake_suggest_places(intake_reading, currency, start):
        searched.append(intake_reading.destination_wish)
        starts.append(start)
        return found

    monkeypatch.setattr(intake, "read_with_model", lambda *args: reading(destination_wish=wish, **reading_values))
    monkeypatch.setattr(intake, "look_up_journey_time", lambda *args: {})
    monkeypatch.setattr(intake, "announce", lambda step: None)
    monkeypatch.setattr(suggest, "suggest_places", fake_suggest_places)
    messages = messages or [HumanMessage("Plan me a trip")]
    state = {"messages": messages, "trip_details": details, "currency": "PKR", **(saved or {})}
    update = intake.understand_request(state, {"configurable": {"today": "2026-12-01"}})
    return update, searched, starts


def destination_question(update) -> dict:
    questions = update["messages"][-1].additional_kwargs["questions"]
    return next(question for question in questions if question["field"] == "destination")


def test_a_wish_offers_places(monkeypatch):
    update, searched, starts = understand(monkeypatch, WISH)
    question = destination_question(update)
    assert question["text"] == SUGGESTION_QUESTION
    assert [option["name"] for option in question["options"]] == NAMES
    assert update["suggested_for"] == KEY and searched == [WISH]
    assert starts == [date(2026, 12, 11)]


def test_the_same_wish_is_not_searched_again(monkeypatch):
    saved = {"suggested_for": KEY, "suggested_places": PLACES}
    update, searched, _ = understand(monkeypatch, " Quiet hill station near Murree; not Murree ", saved=saved)
    assert searched == [] and [option["name"] for option in destination_question(update)["options"]] == NAMES


def test_a_new_wish_is_searched(monkeypatch):
    saved = {"suggested_for": KEY, "suggested_places": PLACES}
    _, searched, _ = understand(monkeypatch, "a quiet beach", saved=saved)
    assert searched == ["a quiet beach"]


def test_trip_details_destination_wins(monkeypatch):
    update, searched, _ = understand(monkeypatch, WISH, details=TripDetails(destination="Ayubia"))
    assert searched == [] and update["trip"].destination == "Ayubia"


def test_no_wish_asks_plainly(monkeypatch):
    update, searched, _ = understand(monkeypatch, "")
    assert searched == [] and destination_question(update)["options"] == []


def test_the_model_can_read_the_places_offered(monkeypatch):
    # The model reads the conversation's text, not the card: the places must be in it.
    update, _, _ = understand(monkeypatch, WISH)
    text = update["messages"][-1].content
    assert "Ayubia" in text and "Patriata" in text


def test_a_picked_place_is_not_questioned(monkeypatch):
    # The model doesn't know Patriata and flags it; it was suggested from the search, so it stands.
    saved = {"suggested_for": KEY, "suggested_places": PLACES}
    update, searched, _ = understand(
        monkeypatch, "", saved=saved, destination="patriata", destination_unrecognised=True, destination_suggestion="Murree"
    )
    assert searched == [] and update["trip"].destination == "patriata"


def test_skipped_places_are_offered_again_without_a_search(monkeypatch):
    # The card offered the places and the destination was left blank; the model words the wish differently now.
    offered = AIMessage(
        SUGGESTION_QUESTION,
        additional_kwargs={"questions": [{"field": "destination", "text": SUGGESTION_QUESTION, "options": [p.model_dump() for p in PLACES]}]},
    )
    answered = HumanMessage("...", additional_kwargs={"answers": {"destination": "", "dates": "11 Dec to 13 Dec"}})
    saved = {"suggested_for": KEY, "suggested_places": PLACES}
    update, searched, _ = understand(
        monkeypatch, "cheap hill station near Murree for one; not Murree", saved=saved,
        messages=[HumanMessage("Plan me a trip"), offered, answered],
    )
    assert searched == [] and [option["name"] for option in destination_question(update)["options"]] == NAMES


def questions_asked(update) -> dict[str, str]:
    return {question["field"]: question["text"] for question in update["messages"][-1].additional_kwargs["questions"]}


def test_suggestions_wait_for_the_start_city(monkeypatch):
    # For a weekend by bus, how far a place is decides most: ask where they start, suggest next turn.
    update, searched, _ = understand(monkeypatch, "north region by bus", origin="", transport="buses and local transport")
    asked = questions_asked(update)
    assert searched == [] and "destination" not in asked
    assert asked["getting_there"].startswith(SUGGEST_AFTER_START)


def test_a_skipped_start_city_is_asked_again(monkeypatch):
    # The start-city question was left blank: places that can't be reached aren't worth offering, so it's asked again.
    card = AIMessage("Which city?", additional_kwargs={"questions": [{"field": "getting_there", "text": "Which city?"}]})
    answered = HumanMessage("...", additional_kwargs={"answers": {"getting_there": ""}})
    update, searched, _ = understand(
        monkeypatch, "north region by bus", origin="", transport="buses and local transport",
        messages=[HumanMessage("Plan me a trip"), card, answered],
    )
    asked = questions_asked(update)
    assert searched == [] and "destination" not in asked
    assert asked["getting_there"].startswith(SUGGEST_AFTER_START)


def test_an_unsure_budget_is_not_asked_again_beside_the_places(monkeypatch):
    # "Not sure" can only become an estimate once there's a place: the model reads 0 until then.
    card = AIMessage("Budget?", additional_kwargs={"questions": [{"field": "budget", "text": "Budget?"}]})
    answered = HumanMessage("...", additional_kwargs={"answers": {"budget": "not sure"}})
    update, searched, _ = understand(
        monkeypatch, "north region by bus", budget=0, messages=[HumanMessage("Plan me a trip"), card, answered]
    )
    asked = questions_asked(update)
    assert searched == ["north region by bus"] and "destination" in asked and "budget" not in asked


def test_a_new_start_city_is_searched_again(monkeypatch):
    saved = {"suggested_for": suggestion_key(reading(destination_wish=WISH, origin="Karachi")), "suggested_places": PLACES}
    _, searched, _ = understand(monkeypatch, WISH, saved=saved)
    assert searched == [WISH]


def test_few_places_found_says_so(monkeypatch):
    update, _, _ = understand(monkeypatch, WISH, found=PLACES[:1])
    question = destination_question(update)
    assert question["text"] == "I found only one place that fits a 3-day trip from Lahore. Pick it, or type another place."
    assert [option["name"] for option in question["options"]] == ["Ayubia"]
    update, _, _ = understand(monkeypatch, "a quiet beach", found=PLACES[:2])
    assert destination_question(update)["text"].startswith("I found only two places that fit a 3-day trip from Lahore.")


def test_no_places_found_says_so(monkeypatch):
    update, _, _ = understand(monkeypatch, WISH, found=[])
    question = destination_question(update)
    assert question["text"] == "I couldn't find places that fit a 3-day trip from Lahore. Where would you like to go?"
    assert question["options"] == []

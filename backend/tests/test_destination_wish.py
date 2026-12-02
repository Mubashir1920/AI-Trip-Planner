"""A place the user describes instead of naming is a wish: the agent asks where to go, not "Did you mean X?"."""

from datetime import date

from intake_reading import reading

from app.agent.intake import check_trip
from app.schemas import ChatMessage, TripDetails


def test_a_wish_asks_for_the_destination_not_the_place():
    wish = reading(destination_wish="quiet hill station near Murree; not Murree or Nathia Gali")
    trip, problems = check_trip(wish, TripDetails(), "PKR", date(2026, 12, 1), set(), set(), None, None)
    assert trip is None
    assert wish.destination_wish.startswith("quiet hill station")
    assert "destination" in problems and "place" not in problems


def test_old_questions_load_without_options():
    message = ChatMessage(id="m1", role="agent", text="", questions=[{"field": "destination", "text": "Where?"}])
    assert message.questions[0].options == []

"""The travel time from the web: kept only when it's sensible and its link is one of the results."""

from app.agent import search
from app.schemas import JourneyTime, WebResult

RESULT = WebResult(title="Lahore to Swat", url="https://route.example", content="Lahore to Swat takes 7 hours by road.")


def find(monkeypatch, answer: JourneyTime) -> JourneyTime | None:
    """find_journey_time from Lahore to Swat, the search finding RESULT and the model reading answer from it."""
    monkeypatch.setattr(search.tavily, "configured", lambda: True)
    monkeypatch.setattr(search.tavily, "search", lambda query, recent=False: [RESULT])
    monkeypatch.setattr(search, "ask_llm", lambda *args, **kwargs: answer)
    return search.find_journey_time("Lahore", "Swat", "bus from Lahore")


def test_a_time_from_the_results_is_used(monkeypatch):
    found = find(monkeypatch, JourneyTime(hours=7, source_url=RESULT.url))
    assert found is not None and found.hours == 7


def test_a_time_with_a_made_up_link_is_not(monkeypatch):
    assert find(monkeypatch, JourneyTime(hours=7, source_url="https://invented.example")) is None

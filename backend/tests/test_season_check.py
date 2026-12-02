"""The season check for a suggested place: shut for the season only when a real search result says so."""

from datetime import date

from app.agent import suggest
from app.schemas import SeasonCheck, WebResult

RESULT = WebResult(
    title="Saiful Muluk in winter", url="https://lake.example", content="The road from Naran is closed by snow from December to May."
)
JANUARY = date(2027, 1, 8)


def check(monkeypatch, answer: SeasonCheck) -> SeasonCheck | None:
    """season_closure for Saiful Muluk in January, the search finding RESULT and the model reading answer from it."""
    searched = []
    monkeypatch.setattr(suggest.tavily, "configured", lambda: True)
    monkeypatch.setattr(suggest.tavily, "search", lambda query, recent=False: searched.append(query) or [RESULT])
    monkeypatch.setattr(suggest, "ask_llm", lambda *args, **kwargs: answer)
    found = suggest.season_closure("Saiful Muluk", JANUARY)
    assert searched and "Saiful Muluk" in searched[0] and "January" in searched[0]
    return found


def test_shut_when_a_result_says_so(monkeypatch):
    closed = SeasonCheck(closed=True, reason="road from Naran closed by snow", source_url=RESULT.url)
    assert check(monkeypatch, closed) == closed


def test_not_shut_on_a_made_up_link(monkeypatch):
    assert check(monkeypatch, SeasonCheck(closed=True, reason="snow", source_url="https://invented.example")) is None


def test_not_shut_when_the_results_say_it_is_open(monkeypatch):
    assert check(monkeypatch, SeasonCheck(closed=False, reason="", source_url="")) is None

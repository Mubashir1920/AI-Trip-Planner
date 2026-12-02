"""The start city is asked until it's given: it decides the journey there, what it costs, and which places can
be reached. When the user says where they start but not how they travel, the plan assumes the usual way."""

from intake_reading import reading
from langchain_core.messages import AIMessage, HumanMessage

from app.agent import intake
from app.agent.prompts import START_CITY_NEEDED

CARD = AIMessage("Which city?", additional_kwargs={"questions": [{"field": "getting_there", "text": "Which city?"}]})


def understand(monkeypatch, answer: str, **reading_values):
    """understand_request for a trip to Murree, after the start-city question was answered with answer."""
    monkeypatch.setattr(intake, "read_with_model", lambda *args: reading(destination="Murree", **reading_values))
    monkeypatch.setattr(intake, "look_up_journey_time", lambda *args: {})
    monkeypatch.setattr(intake, "announce", lambda step: None)
    answered = HumanMessage("...", additional_kwargs={"answers": {"getting_there": answer}})
    state = {"messages": [HumanMessage("Murree next weekend"), CARD, answered], "currency": "PKR"}
    return intake.understand_request(state, {"configurable": {"today": "2026-12-01"}})


def test_a_skipped_start_city_is_asked_again(monkeypatch):
    update = understand(monkeypatch, "", origin="", transport="")
    questions = update["messages"][-1].additional_kwargs["questions"]
    assert [question["field"] for question in questions] == ["getting_there"]
    assert questions[0]["text"].startswith(START_CITY_NEEDED)


def test_the_usual_way_is_assumed_when_only_the_city_is_given(monkeypatch):
    update = understand(monkeypatch, "Lahore", transport="bus from Lahore, then local transport", transport_assumed=True)
    assert update["trip"].origin == "Lahore" and update["trip"].transport_assumed

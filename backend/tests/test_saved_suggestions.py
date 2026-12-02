"""Suggested places survive being saved with the conversation (the checkpointer) and loaded back."""

from app.memory import SERDE
from app.schemas import PlaceOption


def test_suggested_places_load_back_as_places():
    places = [PlaceOption(name="Ayubia", reason="Pine walks", source_url="https://a.example")]
    loaded = SERDE.loads_typed(SERDE.dumps_typed(places))
    assert loaded == places and isinstance(loaded[0], PlaceOption)

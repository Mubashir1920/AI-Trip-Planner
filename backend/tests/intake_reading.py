"""A made-up intake reading for tests, so each test sets only the values it's about."""

from app.schemas import Intake


def reading(**values) -> Intake:
    """An intake reading of a complete trip except the destination, with values changed."""
    base = dict(
        destination="", destination_unrecognised=False, destination_suggestion="", destination_wish="",
        start_date="2026-12-11", end_date="2026-12-13", travelers=1, origin="Lahore", transport="bus from Lahore",
        transport_assumed=False, journey_hours=0, own_car=False, cars=0, budget=10000, budget_is_estimate=False, spend_less=False,
        preferences="", action="plan", change="new", days_to_change=[], reply="", questions=[], extra_questions=[],
    )
    return Intake(**(base | values))

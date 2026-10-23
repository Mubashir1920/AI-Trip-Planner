"""Budget math. Plain Python on purpose: LLMs are unreliable at arithmetic."""

from app.schemas import Accommodation, BudgetBreakdown, DayPlan, TripRequest


def calculate_budget(
    trip: TripRequest, accommodation: Accommodation, days: list[DayPlan]
) -> BudgetBreakdown:
    by_category = {"activity": 0.0, "food": 0.0, "transport": 0.0}
    for day in days:
        for item in day.items:
            by_category[item.category] += item.estimated_cost

    stay = accommodation.nightly_cost * trip.nights
    total = stay + sum(by_category.values())

    return BudgetBreakdown(
        accommodation=round(stay, 2),
        food=round(by_category["food"], 2),
        activities=round(by_category["activity"], 2),
        transport=round(by_category["transport"], 2),
        total=round(total, 2),
        remaining=round(trip.budget - total, 2),
        over_budget=total > trip.budget,
    )

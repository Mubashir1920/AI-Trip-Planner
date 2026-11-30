"""Budget math. Plain Python on purpose: LLMs are unreliable at arithmetic."""

from typing import Literal

from app.schemas import Accommodation, BudgetBreakdown, DayPlan, Drive, Fare, FuelPrice, Tickets, TripRequest

# What a typical family car does on petrol, hill roads included.
KM_PER_LITRE = 12


def price_drive(trip: TripRequest, fuel: FuelPrice) -> Drive:
    """The drive there and back: the road distance both ways, for each car, at the petrol price found."""
    litres = 2 * trip.journey_km / KM_PER_LITRE * trip.cars
    return Drive(
        km=trip.journey_km,
        km_per_litre=KM_PER_LITRE,
        cars=trip.cars,
        litres=round(litres, 1),
        price_per_litre=fuel.price_per_litre,
        price_date=fuel.date,
        cost=round(litres * fuel.price_per_litre),
        km_source=trip.journey_km_source,
        price_source=fuel.source_url,
    )


def price_tickets(trip: TripRequest, mode: Literal["bus", "train"], fare: Fare) -> Tickets:
    """The bus or train there and back: a ticket each way for every traveler, at the fare found."""
    return Tickets(
        mode=mode,
        route=fare.route,
        fare=fare.fare,
        travelers=trip.travelers,
        cost=round(2 * fare.fare * trip.travelers),
        source=fare.source_url,
    )


def calculate_budget(
    trip: TripRequest,
    accommodation: Accommodation,
    days: list[DayPlan],
    drive: Drive | None = None,
    tickets: Tickets | None = None,
) -> BudgetBreakdown:
    by_category = {"activity": 0.0, "food": 0.0, "transport": 0.0}
    for day in days:
        for item in day.items:
            by_category[item.category] += item.estimated_cost

    stay = accommodation.nightly_cost * trip.nights
    drive_cost = drive.cost if drive else 0.0
    tickets_cost = tickets.cost if tickets else 0.0
    total = stay + drive_cost + tickets_cost + sum(by_category.values())

    return BudgetBreakdown(
        accommodation=round(stay, 2),
        drive=round(drive_cost, 2),
        tickets=round(tickets_cost, 2),
        food=round(by_category["food"], 2),
        activities=round(by_category["activity"], 2),
        transport=round(by_category["transport"], 2),
        total=round(total, 2),
        remaining=round(trip.budget - total, 2),
        over_budget=total > trip.budget,
    )

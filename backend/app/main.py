from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.llm import providers_configured
from app.schemas import PlanStub, TripRequest

settings = get_settings()

app = FastAPI(title="AI Trip Planner API")

# The browser blocks cross-origin requests (localhost:3000 -> localhost:8010)
# unless the API explicitly allows that origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_providers": providers_configured()}


@app.post("/api/plan")
def create_plan(trip: TripRequest) -> PlanStub:
    # FastAPI has already validated `trip`; invalid input never reaches here (it gets a 422).
    return PlanStub(
        message=f"Request received — the planner for {trip.destination} arrives in Phase 3.",
        trip=trip,
        days=trip.days,
        budget_per_person_per_day=round(trip.budget / trip.travelers / trip.days, 2),
    )

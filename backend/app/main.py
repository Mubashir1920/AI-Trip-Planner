from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.graph import PlannerError, plan_trip
from app.llm import providers_configured
from app.schemas import TripPlan, TripRequest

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
def create_plan(trip: TripRequest) -> TripPlan:
    # FastAPI has already validated `trip`; invalid input never reaches here (it gets a 422).
    # A plain `def` runs in a worker thread, so the slow LLM call doesn't block other requests.
    try:
        return plan_trip(trip)
    except PlannerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

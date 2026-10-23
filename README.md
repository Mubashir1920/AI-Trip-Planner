# AI Trip Planner

Budget-aware trip planner: Next.js frontend + FastAPI/LangGraph backend.
See [plan.md](plan.md) for the build phases.

## Run it

Requires Node 22 (`nvm use 22.23.1`) and [uv](https://docs.astral.sh/uv/).

**Backend** — http://localhost:8010 (API docs at `/docs`)

```bash
cd backend
cp .env.example .env   # first time only — fill in your keys
uv run fastapi dev app/main.py --port 8010
```

If `fastapi` is reported as "program not found", its launcher was removed from
`.venv/Scripts` — run `uv sync --reinstall-package fastapi`, or start the same
server directly with `uv run uvicorn app.main:app --reload --port 8010`.

**Frontend** — http://localhost:3000

```bash
cd frontend
npm install            # first time only
npm run dev
```

The frontend reads the backend URL from `frontend/.env.local` (`NEXT_PUBLIC_API_URL`).
Port 8010 is used because 8000–8003 are taken by local Docker containers.

## Layout

```
backend/
  app/
    main.py     # FastAPI app, CORS, routes (/api/health, /api/plan)
    config.py   # settings from backend/.env (models, keys)
    llm.py      # get_llm(provider), structured_llm(schema, primary, fallback)
    graph.py    # LangGraph: overview (Gemini) -> days (Groq) -> budget (Python)
    budget.py   # budget totals, calculated in Python from the estimates
    schemas.py  # TripRequest (input), node outputs, TripPlan (response)
frontend/
  src/
    app/          # pages (App Router)
    components/   # Planner (runs the request) -> TripForm, AgentActivity, PlanView
                  # Ticket (boarding-pass card), Spinner, BackendStatus, FadeIn, MotionProvider
    lib/types.ts  # every shared type (mirrors schemas.py) + UI state types
    lib/api.ts    # every call to the backend
    lib/validate.ts # client-side copy of the TripRequest rules
    lib/format.ts   # money and date formatting
```

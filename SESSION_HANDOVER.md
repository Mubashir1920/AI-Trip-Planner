# Session handover — AI Trip Planner

Last updated: 2026-10-24. Read this with [plan.md](plan.md) (build phases) and [README.md](README.md) (run commands, file layout).

## Where we are

| Phase | Status |
|---|---|
| 1. App running (FastAPI + Next.js, both LLMs wired) | Done |
| 2. Trip form, validation, visual design, loading/error states | Done |
| 3. Itinerary from a LangGraph graph + budget math + failure handling | Done |
| 4. Results view and refining | Mostly done: full plan view built; form stays editable above the plan for re-planning |
| 5. Multi-agent graph with conditional "rebalance" edge | **Next** |
| 6. HITL (approve overview before days), 7. SSE streaming, 8. Tavily live data | Not started |

**Nothing is committed yet.** The user hasn't asked for a commit; ask before committing.

## How the user wants to work

- Build component by component, each phase on top of the last, and understand every part. Explain what was built and why.
- Keep it simple and organized; no unnecessary code or abstractions.
- Use **both** LLM providers (Groq and Gemini), split across graph nodes, to spread rate limits.
- All frontend types live in one file: `frontend/src/lib/types.ts`. Backend models all live in `backend/app/schemas.py`. Keep the two in sync.
- UI behaves like a chat agent: form at the top; below it an activity panel while working, then the full plan.
- Turn off any servers you start; the user runs their own.

## Architecture (current)

```
Browser (Next.js 16, :3000)                     FastAPI (:8010)
Planner ─ TripForm (validate)                   GET  /api/health -> providers_configured()
        ─ AgentActivity (while working)         POST /api/plan   -> TripRequest -> plan_trip() -> TripPlan
        ─ PlanView (result)                                         502 + detail on PlannerError
        └ lib/api.ts ── HTTP/JSON (CORS) ──►

graph.py:  START → overview (Gemini, fallback Groq) → days (Groq, fallback Gemini) → budget (Python) → END
```

- `TripState` (TypedDict): `trip`, `overview`, `days`, `budget`. Each node returns only the keys it changes.
- `structured_llm(schema, primary, fallback)` in `llm.py` returns a structured-output runnable with fallback.
- Budget totals, remaining and `over_budget` are computed in `budget.py`, never by the LLM.
- Budget covers stay, food, activities and local transport; **not flights** (stated in prompts and form hint).

## Decisions and the reasons behind them

- **Groq uses `method="json_schema", strict=True`.** Default tool-calling mode let the model emit invalid enum values (e.g. `time_of_day`) and Groq rejected the call with a 400.
- **Gemini model is `gemini-3.5-flash-lite`.** `gemini-3.8-flash` gave 503/504 even on small requests (one fallback took 4.5 min). Lite models answered in ~2 s. Gemini gets the small `overview` output; Groq the larger `days` output.
- **Timeouts: 60 s, `max_retries=1`** on both models so a slow provider can't hang a request.
- **`days` node retries once** if fewer days than requested come back (Groq occasionally skips days).
- `.env` is located relative to `config.py`, so it loads regardless of the working directory.
- Next.js frontend talks to the backend directly via `NEXT_PUBLIC_API_URL` (CORS), not through a Next proxy.

## Environment gotchas

- **Ports:** 8000–8003 and 8080 are used by the user's Docker containers. Backend runs on **8010**.
- **Windows allows two servers to bind the same port** silently; requests can hit the older one. If changes "don't show up", check for duplicate listeners (`Get-NetTCPConnection -LocalPort 8010`).
- **Dev servers miss file changes sometimes** (both `fastapi dev` and `next dev`, e.g. `globals.css` stayed stale). Restart the server before debugging.
- **`fastapi.exe` launcher was deleted once** (probably antivirus). Fix: `uv sync --reinstall-package fastapi`, or run `uv run uvicorn app.main:app --reload --port 8010`.
- **Node:** use v22 (`nvm use 22.23.1`); the system default was v14.
- **Console encoding:** printing LLM text with non-ASCII characters in Python on Windows fails; prefix with `PYTHONIOENCODING=utf-8`.
- Next.js 16 ships its own docs in `frontend/node_modules/next/dist/docs/`; `frontend/AGENTS.md` says to check them before writing Next code. `cacheComponents` is enabled.
- The hydration warning about `cz-shortcut-listen` comes from the ColorZilla extension; `<body>` has `suppressHydrationWarning`.

## How things were verified

- Backend graph: run directly with `uv run python -c "...plan_trip(TripRequest(...))"` for several trips (Istanbul 4 days, Lahore PKR 3 days, Tokyo 7 days): all succeed in 9–24 s.
- Frontend: `npx tsc --noEmit`, `npm run lint`, `npm run build`.
- End to end: production build on :3001 + temporary backend on :8011, driven by puppeteer-core with the installed Chrome (script lives in the session scratchpad, not the repo; uses `--disable-web-security` and request interception to redirect :8010 → :8011).

## Known issues / open items

- **Plans underspend**: typically 50–65% of the budget (e.g. $639 of $1,200). This is the natural motivation for Phase 5's rebalance edge.
- `AgentActivity` steps are client-side placeholders ("Sent your trip", "Drafting your plan"); Phase 7 should stream real node events into the same component.
- No tests in the repo yet.
- `npm audit` reported 5 high-severity issues in scaffold dev dependencies; not addressed.

## Suggested next step: Phase 5

Add a conditional edge after `budget`:
- If total < ~80% of budget (or over budget), route to a `rebalance` node that asks a model to upgrade (or trim) items, then back to `budget`.
- Cap the loop (e.g. one or two passes) with a counter in `TripState`.
- Keep the provider split (e.g. rebalance on Gemini) and show the extra step in the activity panel later.

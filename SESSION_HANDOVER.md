# Session handover — AI Trip Planner

Last updated: 2026-10-30. Read this with [plan.md](plan.md) (build phases) and [README.md](README.md) (run commands, file layout).

## Where we are

| Phase | Status |
|---|---|
| 1–4. App running, trip request, itinerary graph + budget math, plan view | Done (committed) |
| 5. Chat-first agent: chat API saved in Supabase Postgres, intake agent, clarifying questions (HITL), chat UI, changes by chat | Done (committed in e503070) |
| 5 follow-ups: user's local date + calendar in intake, last 20 messages only, kept budget estimate, `ask_llm()` errors | Done (committed) |
| Agent code structure: `backend/app/agent/` package (graph.py with all nodes; state, prompts, common helpers apart), no behavior change | Done (committed) |
| Agent's own questions: intake split into read → check → ask; the model adds up to 3 questions (one round per trip) about how they travel, from where, special needs; `transport` on the trip; road/train journey and fuel in the budget | Done (committed in ea080d3) |
| 6.1 Rebalance loop: `budget` → `rebalance` (Gemini) → `budget` when outside `spend_range`, max 2 passes; Python keeps a pass only if it fits better | Done (committed) |
| Journey check: `journey_hours`, Python asks once when the journey leaves < half a day there (Phase 7: looked up on the web); travel days in the outline; intake keeps last planned values (date drift fix); estimate never replaces the user's budget | Done (committed) |
| 6.2 Outline check: `check_outline` pause + `OutlineCard` (plan the days / type a change → overview again) | Done (committed) |
| 6.3 Partial re-plan: `change` / `days_to_change` from intake, checked by `change_of()`; `redo_days` node; cheaper/budget go straight to budget + rebalance; cheaper caps at 85% of the current plan | Done (committed) |
| 7. Web research (Tavily): journey time lookup in intake; `research` node (stay, sights, food, transport, fuel, road conditions); `source_url` on stay and items, shown as links; works without a key | Done (not committed) |
| 8. Flights and hotels | **Next** |
| 9. Pinecone reviews · 10. PDF | Not started |

The user makes all commits themselves. Never commit.

## How the user wants to work

- Build component by component, each phase on top of the last, and understand every part. Explain what was built and why.
- Keep it simple and organized; no unnecessary code or abstractions.
- Use **both** LLM providers (Groq and Gemini), split across graph nodes, to spread rate limits.
- All frontend types live in one file: `frontend/src/lib/types.ts`. Backend models all live in `backend/app/schemas.py`. Keep the two in sync.
- Chat-first product (decided 2026-10-24):
  - The agent asks for missing values in its own words; the user types answers. **No preset options or example amounts** (the user rejected option buttons such as "PKR 400,000").
  - The agent **asks for travelers** (no default). **Currency is app-wide** (top bar) and never asked.
  - If the budget answer isn't usable, plan for the **minimum realistic budget** and say so.
  - The Trip details panel is the user's optional input; values set there are fixed.
- Turn off any servers you start; the user runs their own (frontend :3000, backend :8010).

## Architecture (current)

```
Browser (Next.js 16, :3000)                         FastAPI (:8010)                       Supabase Postgres
Chat ─ ChatInput, TripDetailsPanel                  POST /api/chat  → SSE events          checkpoints per thread_id
     ─ Message (text / PlanView), QuestionCard        step · message · waiting · error · done   (LangGraph tables)
     ─ AgentActivity (real steps)                   GET  /api/chat/{thread_id} → ChatThread
     └ lib/api.ts streamChat() ── fetch stream ──►  GET  /api/health
Top bar: CurrencySelect, ThemeToggle

agent/:    START → intake ─┬─ missing/invalid, journey too long, own questions → ask (interrupt) → intake
                           ├─ "reply" (no change) → END
                           ├─ new plan → overview → check_outline (interrupt) ─┬─ change → overview
                           │                                                     └─ approved → days ─┐
                           ├─ change some days → redo_days ─────────────────────────────────────────┤
                           └─ cheaper / new budget ─────────────────────────────────────────────────┴→ budget (↺ rebalance ≤2) → reply → END
```

- `TripState`: `messages` (add_messages), `details` (panel), `currency`, `trip` (TripRequest), `overview`, `days`, `budget`.
- Questions live in `AIMessage.additional_kwargs["questions"]`, answers in `HumanMessage.additional_kwargs["answers"]`, plans in `AIMessage.additional_kwargs["plan"]`; `to_chat_message()` in `main.py` turns them into `ChatMessage` for the UI. The intake prompt sees only a plain-text transcript, so these extras never reach the LLM.
- Resume after questions: `Command(resume=answers)`. "Try again" after an error sends the same turn with `retry: true`; `turn_input()` in `main.py` re-runs only the failed step (`graph.stream(None)`) when the turn was saved, and sends the turn again when it wasn't (e.g. Supabase unreachable; `stream(None)` on a thread with nothing saved raised `EmptyInputError`).
- Budget totals are computed in `budget.py`, never by the LLM. Budget covers stay, food, activities and local transport, plus the journey there and back by road or train (fuel for their own car, or tickets) as transport items on the first and last day; **not flights**.

## Decisions and the reasons behind them

- **Intake runs on Groq (Gemini fallback).** Tested: Groq read requests correctly in ~1–3 s; Gemini took ~8 s and invented a budget before asking.
- **Overview on Gemini, days on Groq**, keeping the provider split.
- **Timeouts: Groq 60 s, Gemini 25 s**, `max_retries=1`. Gemini usually answers in 5–8 s but sometimes stalls for a minute.
- **Days node: 3 attempts.** Groq sometimes returns too few days (more often with "make it cheaper"). Attempt 2 tells it what was wrong; attempt 3 uses Gemini, which returned complete days in every test.
- **Code-level guard on the budget estimate:** an estimated minimum budget is only accepted after the agent has asked for the budget (`choose_budget()` with `asked_since_last_plan()` in `agent/graph.py`).
- **The model's own questions (extra-1, extra-2…) are capped in Python:** at most 3, one round per trip (since the last plan), and only when intake's action is "plan". Required questions stay Python-decided. The intake prompt has PKR examples (Istanbul → flying, no questions; Murree by car → ask the city; Hunza → ask how and from where); without them Groq asked "how will you travel to Istanbul?" and catch-all "any preferences?" questions.
- **"Make it cheaper" gets the previous plan's total** in the prompts; without it the re-plan came out pricier.
- **Rebalance keeps a pass only if it fits better** (`plan_fit()`: within budget beats over, then closer to 90%). Without it, Istanbul went 59% → 103% → 52%. The prompt gives the exact amount to add or cut and asks for the smallest changes; after that, one pass landed at 90–93% in tests.
- **No upward rebalance when the budget is a ceiling:** `budget_is_estimate` (the model's minimum) or `spend_less` (intake sets it for "make it cheaper"); otherwise rebalance would undo the cheaper re-plan. Over budget is always rebalanced.
- **Unknown values are `""`/`0` in the `Intake` schema, not null**, so Groq strict JSON schema mode accepts it.
- **Checkpoint serializer allowlist** (`memory.py`): our state models are registered with `JsonPlusSerializer(allowed_msgpack_modules=[...])`, so loading is explicit and doesn't log "unregistered type" warnings.
- **Supabase connection:** psycopg `ConnectionPool` (1–5 connections) with `autocommit=True, prepare_threshold=0, row_factory=dict_row` (what `PostgresSaver.from_conn_string` uses). Session pooler URL.
- **Groq uses `method="json_schema", strict=True`**; default tool-calling let the model emit invalid enum values.
- **Gemini model `gemini-3.5-flash-lite`**; `gemini-3.8-flash` gave 503/504.
- Next.js frontend talks to the backend directly via `NEXT_PUBLIC_API_URL` (CORS), not through a Next proxy.

## Environment gotchas

- **Ports:** 8000–8003 and 8080 are used by the user's Docker containers. Backend runs on **8010**.
- **Supabase latency:** ~170–200 ms per round trip (Asia-Pacific region), so each chat turn has ~2–3 s of checkpoint load/save before the first step.
- **Windows allows two servers to bind the same port** silently; requests can hit the older one. Check with `Get-NetTCPConnection -LocalPort 8010`.
- **Dev servers miss file changes sometimes** (seen with `fastapi dev`); restart before debugging. The old stale `globals.css` problem was the `@tailwindcss/turbopack` loader plus Turbopack's disk cache; the frontend now uses `@tailwindcss/postcss` (`postcss.config.mjs`), which picks up CSS edits live.
- **`fastapi.exe` launcher was deleted once** (probably antivirus). Fix: `uv sync --reinstall-package fastapi`, or `uv run uvicorn app.main:app --reload --port 8010`.
- **Node:** v24 is the system default and works.
- **Console encoding:** printing LLM text in Python on Windows fails on non-ASCII; use `PYTHONIOENCODING=utf-8` (or `python -X utf8`; `-I` ignores the env var).
- Next.js 16 ships its own docs in `frontend/node_modules/next/dist/docs/`; `frontend/AGENTS.md` says to check them first. `cacheComponents` is enabled.

## How things were verified (Phase 5)

- Backend over HTTP with a small SSE client (session scratchpad): vague request → questions; answers with "not sure" budget → minimum-budget plan; full request → direct plan; "thanks" → reply only; "make it cheaper" → cheaper re-plan; panel values → no questions for them; past dates → explanatory question; "$800" with PKR → converted; reload restores messages and a pending question; retry resumes the failed step.
- Frontend: `npx tsc --noEmit`, `npm run lint`, `npm run build` (page still static).
- End to end in headless Chrome (puppeteer-core) against the running :3000 + :8010: questions card, blank budget → estimate, live steps, reload restore, follow-up, Trip details → direct plan, currency persistence, New trip; no console errors.

## Known issues / open items

- **Plans underspend** (often 50–75% of the budget) before rebalancing; Build 6.1 brings them to 80–100%. If both passes fail, the plan goes out as it is.
- One test run listed ~111,600 of transport for a flying trip (likely a flight item); the base rules now say never to list flights. Not seen again.
- **Journey times from the web are noisy:** Lahore → Skardu 18 h was stable, but Murree came back at 6.9 and 8.7 h (really ~5). So the journey question only fires when less than half a day (6 h) would be left there, not a full day. Without a sourced result, the model's guess is used and the hours aren't quoted.
- **Sourced ≠ exact:** a source can back a place (a restaurant list) more than its price, and items are priced for the group from per-unit prices. The UI says "None are live quotes".
- Research adds ~5–10 s and 5–7 Tavily searches per new plan (1 for the journey, 4–6 for research).
- **Per-person budgets don't follow the traveler count:** "20k each" for 5 → 100k stayed 100k after "we are 4". The prompt rule isn't followed; a code fix would be an Intake `budget_per_person` flag that Python multiplies.
- Every full re-plan shows the outline again (by design: only partial changes skip it).
- The outline card and partial re-plans were tested through the API and in Python, not clicked through in the browser yet.
- Two test conversations from the browser runs (Japan, Lahore) remain in Supabase; harmless.
- No tests in the repo yet.

## Suggested next step: Phase 8 (flights and hotels)

- Click through Phases 6–7 in the browser first: outline card, "change the outline", "swap day 2", "make it cheaper", source links in the plan.
- `research` should become one parallel branch next to `hotels` and `flights` (fan out after intake, join at overview). `TripRequest.origin` is already there for flights.
- Consider showing the hotel/flight choice inside the outline card instead of another pause.
- Flight and hotel providers for Phase 8: Amadeus self-service closed on 2026-07-17 and Booking.com is partner-only; choose among Duffel / SerpApi (flights) and LiteAPI / SerpApi (hotels).

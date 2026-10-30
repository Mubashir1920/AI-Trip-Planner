# Session handover — AI Trip Planner

Last updated: 2026-10-31. Read this with [plan.md](plan.md) (build phases) and [README.md](README.md) (run commands, file layout).

## Where we are

| Phase | Status |
|---|---|
| 1–4. App running, trip request, itinerary graph + budget math, plan view | Done (committed) |
| 5. Chat-first agent: chat API saved in Supabase Postgres, intake agent, clarifying questions (HITL), chat UI, changes by chat | Done (committed in e503070) |
| 5 follow-ups: user's local date + calendar in intake, last 20 messages only, kept budget estimate, `ask_llm()` errors | Done (committed) |
| Agent code structure: `backend/app/agent/` package (graph.py with all nodes; state, prompts, common helpers apart), no behavior change | Done (committed) |
| Agent's own questions: intake split into read → check → ask; the model adds up to 3 questions (one round per trip) about how they travel, from where, special needs; `transport` on the trip; road/train journey and fuel in the budget | Done (committed in ea080d3) |
| 6.1 Rebalance loop: `add_up_costs` → `rebalance_costs` (Gemini) → `add_up_costs` when outside `spending_range`, max 2 passes; Python keeps a pass only if it fits better | Done (committed) |
| Journey check: `journey_hours`, Python asks once when the journey leaves < half a day there (Phase 7: looked up on the web); travel days in the outline; intake keeps last planned values (date drift fix); estimate never replaces the user's budget | Done (committed) |
| 6.2 Outline check: `review_outline` pause + `OutlineCard` (plan the days / type a change → outline_trip again) | Done (committed) |
| 6.3 Partial re-plan: `change_type` / `days_to_change` from intake, checked by `classify_change()`; `replan_days` node; cheaper/budget go straight to budget + rebalance; cheaper caps at 85% of the current plan | Done (committed) |
| 7. Web research (Tavily): journey time lookup in intake; `research` node (stay, sights, food, transport, fuel, road conditions); `source_url` on stay and items, shown as links; works without a key | Done (committed) |
| "Try again" fix: `turn_input()` in `main.py` sends the turn again when nothing of it was saved (was `EmptyInputError` after a network drop) | Done (committed) |
| 8. Live hotels and flights (SerpApi): `hotels` + `flights` nodes in parallel with `research`; 3 of each to pick in the outline card; picked hotel is the stay at its live price; flights shown apart from the budget | Done (not committed) |
| Agent split by stage: `graph.py` (937 → ~100 lines) is the map; nodes in `intake.py`, `search.py`, `planning.py`, `costs.py`; `ask_llm()` picks the fallback itself; prompt-text helpers in `prompts.py`; no behavior change | Done (not committed) |
| Readable names: nodes, functions, variables and state keys renamed (table below); a short comment on each step inside functions; no behavior change | Done (not committed) |
| 9. Pinecone reviews | **Next**: explained to the user, waiting on their decisions (see the last section) |
| 10. PDF export (print layout, Download PDF button) | Not started |

The user makes all commits themselves. Never commit. At the time of writing, Phase 8, the split and the renames are
all uncommitted: new files `agent/intake.py`, `agent/search.py`, `agent/planning.py`, `agent/costs.py`,
`tools/serpapi.py`, plus edits across the backend, the frontend, README.md, plan.md and this file. Run `git status`
to see whether the user has committed since.

## How the user wants to work

- Build component by component, each phase on top of the last, and understand every part. Explain what was built and why.
- **Questions get answers, not edits.** Change files only when the user says to ("What's in Phase 9?" gets an explanation; "Build Phase 9" gets code).
- Before a phase, explain it and ask the decisions that are the user's to make; build once they answer and ask for it.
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

agent/:    START → understand_request ─┬─ missing/invalid, journey too long, own questions → ask_questions (interrupt) → understand_request
                                       ├─ "reply" (no change) → END
                                       ├─ new plan → research_trip ┐
                                       │           → find_hotels  ─┼→ outline_trip → review_outline (interrupt: pick hotel/flight) ─┬─ change → outline_trip
                                       │           → find_flights ─┘                                                                └─ approved → plan_days ─┐
                                       ├─ change some days → replan_days ────────────────────────────────────────────────────────────────────────────────────┤
                                       └─ cheaper / new budget ──────────────────────────────────────────────────────────────────────────────────────────────┴→ add_up_costs (↺ rebalance_costs ≤2) → send_plan → END
```

tools/: `tavily.py` (web search), `serpapi.py` (Google Hotels, Google Flights). Each is optional; the node catches failures.

- `TripState` (state.py, grouped by who sets each key): `messages`, `trip_details` (panel), `currency`; `trip`, `change_type`, `days_to_change`, `spending_range`, `journey_time`/`journey_route`; `research`, `hotel_options`, `flight_options` (+ `*_searched_for`); `overview`, `picked_hotel`, `picked_flight`, `outline_change_request`, `day_plans`, `cost_breakdown`, `rebalance_count`.
- **Renamed after Phase 8** (for reading older notes; conversations paused at a question or outline from before the rename can't resume, so start a new trip; finished ones from before it re-plan from scratch on a follow-up):

  | Old | New |
  |---|---|
  | nodes intake, ask, research, hotels, flights | understand_request, ask_questions, research_trip, find_hotels, find_flights |
  | nodes overview, check_outline, days, redo_days | outline_trip, review_outline, plan_days, replan_days |
  | nodes budget, rebalance, reply | add_up_costs, rebalance_costs, send_plan |
  | state `details`, `days`, `budget`, `change`, `rebalances` | `trip_details`, `day_plans`, `cost_breakdown`, `change_type`, `rebalance_count` |
  | state `hotels`/`hotel`, `flights`/`flight`, `journey`, `outline_change` | `hotel_options`/`picked_hotel`, `flight_options`/`picked_flight`, `journey_time`, `outline_change_request` |
  | state `research_for`, `hotels_for`, `flights_for`, `spend_range` | `researched_for`, `hotels_searched_for`, `flights_searched_for`, `spending_range` |
  | after_intake, after_outline, after_budget | next_step_after_request, next_step_after_review, next_step_after_costs |
  | read_request, questions_to_ask, change_of, same_trip, spend_range() | read_with_model, build_questions, classify_change, is_same_trip, spending_range_for() |
  | best_hotels, kept, picked, stay_at, sourced, budget_gap, plan_fit | pick_best_hotels, previous_pick_or_first, users_pick, stay_from_hotel, with_real_source, spending_gap, fit_score |
  | describe, conversation, calendar_for, describe_results, new_id | describe_trip, recent_conversation, calendar_text, describe_search_results, new_message_id |
- Questions live in `AIMessage.additional_kwargs["questions"]`, answers in `HumanMessage.additional_kwargs["answers"]`, plans in `AIMessage.additional_kwargs["plan"]`; `to_chat_message()` in `main.py` turns them into `ChatMessage` for the UI. The intake prompt sees only a plain-text transcript, so these extras never reach the LLM.
- Resume after questions: `Command(resume=answers)`. "Try again" after an error sends the same turn with `retry: true`; `turn_input()` in `main.py` re-runs only the failed step (`graph.stream(None)`) when the turn was saved, and sends the turn again when it wasn't (e.g. Supabase unreachable; `stream(None)` on a thread with nothing saved raised `EmptyInputError`).
- Budget totals are computed in `budget.py`, never by the LLM. Budget covers stay, food, activities and local transport, plus the journey there and back by road or train (fuel for their own car, or tickets) as transport items on the first and last day; **not flights**.

## Decisions and the reasons behind them

- **Intake runs on Groq (Gemini fallback).** Tested: Groq read requests correctly in ~1–3 s; Gemini took ~8 s and invented a budget before asking.
- **Overview on Gemini, days on Groq**, keeping the provider split.
- **Timeouts: Groq 60 s, Gemini 25 s**, `max_retries=1`. Gemini usually answers in 5–8 s but sometimes stalls for a minute.
- **Days node: 3 attempts.** Groq sometimes returns too few days (more often with "make it cheaper"). Attempt 2 tells it what was wrong; attempt 3 uses Gemini, which returned complete days in every test.
- **Code-level guard on the budget estimate:** an estimated minimum budget is only accepted after the agent has asked for the budget (`choose_budget()` with `fields_asked_since_last_plan()` in `agent/intake.py`).
- **The model's own questions (extra-1, extra-2…) are capped in Python:** at most 3, one round per trip (since the last plan), and only when intake's action is "plan". Required questions stay Python-decided. The intake prompt has PKR examples (Istanbul → flying, no questions; Murree by car → ask the city; Hunza → ask how and from where); without them Groq asked "how will you travel to Istanbul?" and catch-all "any preferences?" questions.
- **"Make it cheaper" gets the previous plan's total** in the prompts; without it the re-plan came out pricier.
- **Rebalance keeps a pass only if it fits better** (`fit_score()`: within budget beats over, then closer to 90%). Without it, Istanbul went 59% → 103% → 52%. The prompt gives the exact amount to add or cut and asks for the smallest changes; after that, one pass landed at 90–93% in tests.
- **No upward rebalance when the budget is a ceiling:** `budget_is_estimate` (the model's minimum) or `spend_less` (intake sets it for "make it cheaper"); otherwise rebalance would undo the cheaper re-plan. Over budget is always rebalanced.
- **Unknown values are `""`/`0` in the `Intake` schema, not null**, so Groq strict JSON schema mode accepts it.
- **Checkpoint serializer allowlist** (`memory.py`): our state models are registered with `JsonPlusSerializer(allowed_msgpack_modules=[...])`, so loading is explicit and doesn't log "unregistered type" warnings.
- **Supabase connection:** psycopg `ConnectionPool` (1–5 connections) with `autocommit=True, prepare_threshold=0, row_factory=dict_row` (what `PostgresSaver.from_conn_string` uses). Session pooler URL.
- **Groq uses `method="json_schema", strict=True`**; default tool-calling let the model emit invalid enum values.
- **Gemini model `gemini-3.5-flash-lite`**; `gemini-3.8-flash` gave 503/504.
- Next.js frontend talks to the backend directly via `NEXT_PUBLIC_API_URL` (CORS), not through a Next proxy.
- **Phase 8 provider: SerpApi for hotels and flights** (one key, `SERP_API_KEY`, plain `httpx`, no SDK). Amadeus self-service closed 2026-07-17, Booking.com is partner-only, Duffel/LiteAPI are for booking in-app (out of scope).
- **Flights are not in the budget** (user's decision, 2026-10-30): shown in their own card, under the budget total and in the reply. `BASE_RULES` still says never to list a flight as an item.
- **Hotel and flight are picked inside the outline card** (one pause, not a separate question card). Answers: `{outline, hotel, flight}`, the picks as their place in the lists.
- **Hotels are priced for rooms of two:** the search is for 1–2 adults and the nightly price is multiplied by `ceil(travelers / 2)`. Google prices a room for the guests searched.
- **Hotel ranking in Python** (`pick_best_hotels()`): fits = at most a third of the plan's top spend per night; best-rated first, counting the rating only with 50+ reviews (a 5.0 rental with 10 reviews ranked first otherwise); then the cheapest of the rest.
- **Flight prices are for the whole group, round trip:** checked with a 1-adult and a 2-adult search (175,111 vs 350,222 PKR).
- **Airport codes come from Groq** (`AIRPORTS_PROMPT`), checked against `[A-Z]{3}(,[A-Z]{3}){0,2}`. Lahore → Istanbul gave `LHE` → `IST,SAW`.
- **SerpApi quota: 250 searches a month (free plan).** The user asked to keep Phase 8 testing under 25; it used 4. A new plan uses 1 search (hotels) or 2 (hotels and flights); changes use none (`hotels_searched_for` / `flights_searched_for`); the exact same search within an hour is free (SerpApi's cache). Check usage without spending a search: `GET https://serpapi.com/account.json?api_key=…` (`this_month_usage`, `plan_searches_left`).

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

## How Phase 8 and the refactor were verified

- **Offline, with saved SerpApi responses** (0 searches spent; real models and Tavily): parsing and hotel ranking; the search steps skip without a key, for road trips and day trips, and when a search fails; a full Istanbul conversation (the departure-city question, the three searches in parallel, picks honoured, the picked hotel kept through rebalance and "make it cheaper", day 1 starting when the flight lands).
- **Live through the API** on the user's server (:8010, Supabase): Istanbul for two from Lahore (a cached search, free) and Murree by car (1 search, 2 rooms, no flight search). Reloading the conversation restored the picks.
- **Headless Chrome** (puppeteer-core driving the system Chrome): the outline card's hotel and flight choices, the card after deciding, the plan's Flights card, and a 400px-wide screen; no console errors.
- **After the split and the renames:** the graph has the same 21 edges; the offline test and the "Try again" test (5 cases) pass; an API smoke test passes; frontend `npx tsc --noEmit` passes.
- **SerpApi usage:** 4 searches used, 246 of 250 left (checked 2026-10-30).
- The test scripts and saved responses are **not in the repo**. They're in the previous session's temporary scratchpad, which may have been cleared: `C:\Users\techl\AppData\Local\Temp\claude\c--my-projects-Agentic-AI-trip-planner\23962ae6-05c3-4a4b-bf12-1df147c87713\scratchpad\` (`phase8_offline.py`, `serp\hotels_istanbul_2.json`, `serp\flights_lhe_ist_1.json`, `serp\flights_lhe_ist_2.json`, `test_retry.py`, `phase8_api.py`, `browser\outline.mjs`).

## Known issues / open items

- **Plans underspend** (often 50–75% of the budget) before rebalancing; Build 6.1 brings them to 80–100%. If both passes fail, the plan goes out as it is.
- One test run listed ~111,600 of transport for a flying trip (likely a flight item); the base rules now say never to list flights. Not seen again.
- **Journey times from the web are noisy:** Lahore → Skardu 18 h was stable, but Murree came back at 6.9 and 8.7 h (really ~5). So the journey question only fires when less than half a day (6 h) would be left there, not a full day. Without a sourced result, the model's guess is used and the hours aren't quoted.
- **Sourced ≠ exact:** a source can back a place (a restaurant list) more than its price, and items are priced for the group from per-unit prices. The UI says "None are live quotes".
- Research adds ~5–10 s and 5–7 Tavily searches per new plan (1 for the journey, 4–6 for research).
- **Per-person budgets don't follow the traveler count:** "20k each" for 5 → 100k stayed 100k after "we are 4". The prompt rule isn't followed; a code fix would be an Intake `budget_per_person` flag that Python multiplies.
- Every full re-plan shows the outline again (by design: only partial changes skip it).
- Partial re-plans were tested through the API and in Python, not clicked through in the browser yet. The outline card was (headless Chrome, Phase 8).
- The graph diagram artifact made in an earlier session is out of date (old node names, from before research, hotels and flights). The user asked to leave it as it is. The current diagram is the docstring at the top of `agent/graph.py`.
- Test conversations from the browser and API runs (Japan, Lahore, Istanbul, Murree) remain in Supabase; harmless.
- No tests in the repo yet.
- **Return flight times are unknown:** a round-trip search lists the flights out; the flights home need one more search per option (`departure_token`). The plan says the flight home is on the last day and links to Google Flights.
- **Hotels are searched for the destination as a whole**, not the area the outline picks (the outline is written after the search). The picked hotel becomes the stay, so the days follow it.
- **The outline's themes follow the first flight**; picking another one in the card changes the days (they plan day 1 from its landing), not the themes already shown.
- **"Make it cheaper" keeps the picked hotel**, so it can only cut the days. A cheaper hotel means asking for a new outline (a new plan).
- Hotels without their own site link to the Google Hotels search page.

## Next: Phase 9 (traveler reviews, Pinecone), waiting on the user

The user asked "What's in Phase 9 now?" and got the explanation below on 2026-10-30. They haven't chosen yet.
**Don't start building** until they answer the decisions and ask for it.

**plan.md's version** (Builds 9.1–9.3): load a public reviews dataset into Pinecone (split into chunks, embedded, one
namespace per city); `tools/reviews.py` finds and ranks the reviews relevant to a question, run as one more parallel
branch; "What travelers say" on stays and activities, with sources.

**The problem with it:** public review datasets with place names mostly cover the US and Europe (Yelp's open dataset,
Booking.com's European hotel reviews on Kaggle). The user's trips are Skardu, Murree, Hunza and Istanbul. Pakistan
would get no reviews, and Istanbul probably none either.

**Options put to the user:**

| | How it works | Covers their trips? | Cost per plan |
|---|---|---|---|
| A. Public dataset (plan.md as written) | Load once; search Pinecone per plan | Only the dataset's cities | None |
| **B. Live reviews, Pinecone as memory (recommended)** | Search the web (Tavily) for reviews of the plan's hotels and main sights; store them in Pinecone by city (namespace) and place; pull the ones relevant to this trip ("with kids", "quiet"); later plans reuse what's stored | Any destination | A few Tavily searches, no SerpApi |
| C. Both | Dataset first, live search where it has no coverage | Yes | Most code |

Google reviews through SerpApi were ruled out: one search per hotel would use up the 250-a-month quota.

**Where it fits in the graph:** reviews need the hotel names, so the step can't start alongside the other searches as
plan.md says. The proposal shown to the user runs it after them, before the outline:

```
research_trip ┐
find_hotels  ─┼→ read_reviews → outline_trip → review_outline → …
find_flights ─┘
```

If only hotels get reviews at first, it could instead chain off `find_hotels` alone (joined with `research_trip` and
`find_flights` at `outline_trip`), so it overlaps the research. The outline card would show a short "Travelers say:
quiet rooms, great breakfast, 5 min to Hagia Sophia" under each hotel, which helps the pick.

**Decisions the user needs to make:**

1. Approach: A, B or C (recommended: B).
2. Pinecone key: the user creates a free Pinecone account and adds `PINECONE_API_KEY` to `backend/.env`. The code creates the index itself.
3. Embeddings: Pinecone's built-in embedding model, which needs no extra key (recommended), or Gemini embeddings with the existing Google key. Check the current free-tier limits of whichever is picked before building.
4. Where reviews show: hotels in the outline card first, then the main sights in the plan (recommended order).

**Once decided, where the code goes** (follow the "Agent code structure" rules in plan.md):

- `tools/reviews.py`: a thin Pinecone client, optional like the other tools (`configured()` is False without the key; the plan is still made).
- The step goes in `agent/search.py`, is wired in `build_graph()` (`agent/graph.py`), gets a label in `STEP_LABELS` (`agent/common.py`), writes its own state keys in `state.py` (e.g. the reviews plus a `reviews_searched_for` so changes don't search again), and catches its own failures.
- `PINECONE_API_KEY` in `config.py` and `.env.example`, and a setup note in README.md.
- New models in `schemas.py`, mirrored in `frontend/src/lib/types.ts`; any model kept in state also goes in the serializer allowlist in `memory.py`.
- `TripOutline` carries the reviews per hotel; `OutlineCard.tsx` shows them; sights later in `PlanView.tsx`.
- Rewrite plan.md's Phase 9 section to match the chosen approach.
- Test against saved responses where possible, to spare the free limits.

# Session handover — AI Trip Planner

Last updated: 2026-11-01. Read this with [plan.md](plan.md) (build phases) and [README.md](README.md) (run commands, file layout).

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
| 8. Live hotels and flights (SerpApi): `hotels` + `flights` nodes in parallel with `research`; 3 of each to pick in the outline card; picked hotel is the stay at its live price; flights shown apart from the budget | Done (committed in a70e08c) |
| Agent split by stage: `graph.py` (937 → ~100 lines) is the map; nodes in `intake.py`, `search.py`, `planning.py`, `costs.py`; `ask_llm()` picks the fallback itself; prompt-text helpers in `prompts.py`; no behavior change | Done (committed in a70e08c) |
| Readable names: nodes, functions, variables and state keys renamed (table below); a short comment on each step inside functions; no behavior change | Done (committed in a70e08c) |
| 9. Hotel reviews, folded into `find_hotels` (no Pinecone, no new node): Google Hotels search for 4.0+ only; location rating and nearby places; `with_reviews()` (Tavily per hotel → Gemini one-line summary with link); `HotelNotes` in the outline card and the plan's stay | Done (not committed) |
| 10. PDF export with the browser's print to PDF: print layout in `globals.css` (only the plan marked `data-printing`, light colors, days never split), "Download PDF" button in the plan's header (`printPlan()` in `PlanView.tsx`) | Done (not committed) |
| Refinement: Stop and New trip. Send turns into Stop while the agent works or waits for answers (aborts the turn; the server stops after the current step; the conversation is kept). New trip works any time and starts afresh in the **same thread** below a "New trip" line (`new_trip` on the next message clears `trip`, `day_plans`, `cost_breakdown`; the agent reads only from that message on) | Done (not committed) |
| Refinement: real fuel costs and getting there. `getting_there` is a required question (asked until its card is answered once; skipped → no journey); `find_fuel_price` node (today's petrol price, Tavily + Gemini) in parallel with the searches; the drive priced in Python (`price_drive()`: road km × 2 ÷ 12 km/L × price × cars) as its own budget line and "Getting there" card; a guessed budget is no limit (`spending_range` max None; the plan's total becomes the minimum); prompts: no same-item repricing in rebalance, no fare-calculator prices, the stay never a day item | Done (not committed) |
| More refinements | **Next**: the user brings them one at a time |

The user makes all commits themselves. Never commit. At the time of writing, Phases 9 and 10, the Stop/New trip
refinement and the fuel/getting-there refinement are uncommitted: new file `frontend/src/components/HotelNotes.tsx`,
plus edits in `main.py`, `budget.py`, `memory.py`, `schemas.py`, `tools/serpapi.py`, `agent/search.py`,
`agent/prompts.py`, `agent/intake.py`, `agent/state.py`, `agent/common.py`, `agent/planning.py`, `agent/costs.py`,
`agent/graph.py`, `types.ts`, `format.ts`, `api.ts`, `Chat.tsx`, `ChatInput.tsx`, `OutlineCard.tsx`, `PlanView.tsx`,
`app/globals.css`, `app/page.tsx`, README.md, plan.md and this file. Run `git status` to see whether
the user has committed since.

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

agent/:    START → understand_request ─┬─ missing/invalid (getting there: until answered once), journey too long, own questions → ask_questions (interrupt) → understand_request
                                       ├─ "reply" (no change) → END
                                       ├─ new plan → research_trip   ┐
                                       │           → find_hotels     ┤
                                       │           → find_flights    ┼→ outline_trip → review_outline (interrupt: pick hotel/flight) ─┬─ change → outline_trip
                                       │           → find_fuel_price ┘                                                                └─ approved → plan_days ─┐
                                       ├─ change some days → replan_days ────────────────────────────────────────────────────────────────────────────────────┤
                                       └─ cheaper / new budget ──────────────────────────────────────────────────────────────────────────────────────────────┴→ add_up_costs (↺ rebalance_costs ≤2) → send_plan → END
```

tools/: `tavily.py` (web search), `serpapi.py` (Google Hotels, Google Flights). Each is optional; the node catches failures.
`find_fuel_price` runs only for a group driving its own car (`trip.cars > 0`) with a known road distance
(`trip.journey_km`, from the journey lookup): one Tavily search from the past month → Gemini reads the latest dated price
(`FuelPrice`) → Python checks the link and computes the `Drive` (`price_drive()` in `budget.py`). Activity label
"Checking today's petrol price". Key `fuel_searched_for` = destination|km|cars|currency|today, so another day searches again.
`find_hotels` = one Google Hotels search (4.0+) → `pick_best_hotels()` (Python, budget) → `with_reviews()` (3 Tavily
searches at once → one Gemini call → summaries kept only with a result link). Its activity label is "Finding hotels
and reading reviews".

- `TripState` (state.py, grouped by who sets each key): `messages`, `trip_details` (panel), `currency`; `trip`, `change_type`, `days_to_change`, `spending_range` (max None for a guessed budget), `journey_time`/`journey_route`; `research`, `hotel_options`, `flight_options`, `drive` (+ `*_searched_for`, `fuel_searched_for`); `overview`, `picked_hotel`, `picked_flight`, `outline_change_request`, `day_plans`, `cost_breakdown`, `rebalance_count`.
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
- **Stop** is the browser aborting the stream. `chat()` in `main.py` wraps the turn's generator in `stream()`, whose `finally` closes the graph run in a worker thread when the browser disconnects: the step running finishes, nothing after it runs, and no new checkpoint is saved. A new message on the thread drops the unfinished steps, or a pending question/outline pause (LangGraph does this for new input).
- **New trip** (same thread): `turn_input()` puts `additional_kwargs={"new_trip": True}` on the message and sets `trip`, `day_plans`, `cost_breakdown` to None; `current_trip_messages()` in `prompts.py` gives `recent_conversation()` and `fields_asked_since_last_plan()` only the messages from the last new-trip message on. `ChatMessage.new_trip` draws the "New trip" line after a reload.
- Resume after questions: `Command(resume=answers)`. "Try again" after an error sends the same turn with `retry: true`; `turn_input()` in `main.py` re-runs only the failed step (`graph.stream(None)`) when the turn was saved, and sends the turn again when it wasn't (e.g. Supabase unreachable; `stream(None)` on a thread with nothing saved raised `EmptyInputError`).
- Budget totals are computed in `budget.py`, never by the LLM. Budget covers stay, food, activities and local transport, plus the journey there and back by road or train; **not flights**. By their own car with a known distance and price, the journey is the `Drive` (its own line, `BudgetBreakdown.drive`, worked out in Python); otherwise it's transport items on the first and last day (bus or train tickets, or the model's fuel estimate when the lookups found nothing). Without where they start or how they travel, the journey is left out and the reply says so.

## Decisions and the reasons behind them

- **Intake runs on Groq (Gemini fallback).** Tested: Groq read requests correctly in ~1–3 s; Gemini took ~8 s and invented a budget before asking.
- **Overview on Gemini, days on Groq**, keeping the provider split.
- **Timeouts: Groq 60 s, Gemini 25 s**, `max_retries=1`. Gemini usually answers in 5–8 s but sometimes stalls for a minute.
- **Days node: 3 attempts.** Groq sometimes returns too few days (more often with "make it cheaper"). Attempt 2 tells it what was wrong; attempt 3 uses Gemini, which returned complete days in every test.
- **Code-level guard on the budget estimate:** an estimated minimum budget is only accepted after the agent has asked for the budget (`choose_budget()` with `fields_asked_since_last_plan()` in `agent/intake.py`).
- **The model's own questions (extra-1, extra-2…) are capped in Python:** at most 3, one round per trip (since the last plan), and only when intake's action is "plan". Required questions stay Python-decided. Since the fuel refinement they're only about who's going and special needs. The intake prompt has PKR examples for the getting-there question (Istanbul → flying, ask only the city; Murree by car → ask the city; Hunza → ask how and from where); without them Groq asked "how will you travel to Istanbul?" and catch-all "any preferences?" questions.
- **Getting there is required, asked until its card is answered once** (user's decision, 2026-11-01): it was one of the model's own questions, and in the user's thread the one round went to Khanaspur, so Murree was planned with a made-up car from Islamabad. Python asks it with the others whenever origin or transport is unknown (one question; the model asks only the missing part). A blank or "not sure" in the card plans without the journey; moving past the card with a new message doesn't count as answering (`fields_answered_since_last_plan()`); after a plan for that destination it isn't asked again. The model must not assume a car within driving distance.
- **The drive is Python math, not the model's** (user's decision, 2026-11-01): road km (journey lookup, from the result for the same route as the hours; motorway and old road differ) × 2 ÷ `KM_PER_LITRE` (12, a typical family car on hill roads) × the latest dated petrol price × cars (as said, else one per `TRAVELERS_PER_CAR` = 5). Pakistan's petrol price changes every few days (Oct 17–19, Oct 31–Nov 2 in the results), and the models knew an old one. Shown as its own budget line and card, so rebalancing can't touch it (user's choice over Python-written day items).
- **Petrol price read by Gemini, not Groq:** Groq's 8,000 tokens a minute already go to intake and the journey lookup in the same minute; in back-to-back tests Groq hit the limit and the Gemini fallback timed out.
- **A guessed budget is no limit** (user's decision, 2026-11-01): the user's Murree plan cost 42,660 against the model's guess of 40,000, and rebalancing cut every meal twice (2,400 → 2,000 → 1,800) without changing them. Now `spending_range_for()` gives no highest (None) for `budget_is_estimate`, `plan_days` asks for the cheapest realistic options instead of a total, and `send_plan` sets the trip's budget to the plan's total (the plan view shows "The minimum this trip needs"). "Make it cheaper" still caps at 85% of the plan. The guess still steers the hotel ranking.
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
- **Phase 9: reviews live in `find_hotels`, not Pinecone** (user's decision, 2026-10-31): no extra layer in the
  graph, and public review datasets don't cover their trips. Tavily for the reviews (Google reviews through SerpApi
  would cost 1 search per hotel).
- **4.0+ filter, one search, no second search** (user's decision): `rating=8` in the Google Hotels search, then
  Python ranks for the budget as before. Coverage checked: Istanbul 20 priced hotels, Skardu 15, all 4.0+.
  If a place ever returns none, there are no offers and the stay is the model's estimate, as without a key.
- **Review summary on Gemini, not Groq:** Groq `gpt-oss-120b` allows 8,000 tokens a minute (seen in its
  `x-ratelimit-*` headers); the summary input is ~3,000 tokens and Groq also runs intake, the journey lookup and
  airports in the same minute. Over the limit Groq waited ~25 s; Gemini answered in 1.4–2.4 s with the same quality.
- **Review prompt:** facilities lists and the hotel's own advertising don't count as reviews (Groq first summed up
  an a-hotel.com listing as "free Wi-Fi, parking…"); no "no complaints mentioned" filler.
- **Nearby places leave out airports:** Google lists "Islamabad International Airport (13 hr taxi)" for every
  Skardu hotel. Google's order is kept (not nearest first); 2 shown.
- **Phase 10: the browser's print to PDF, not a PDF library** (user's decision, 2026-10-31): no dependency, one
  layout (the plan as on screen), clickable links, every script prints. The cost is one click in the print dialog.
  The plan to print is marked with `data-printing` and the CSS hides everything else with `:has()`
  (`body:has([data-printing]) *:not([data-printing], [data-printing] *, :has([data-printing]))`), so each plan in a
  conversation prints on its own and Ctrl+P still prints the page. Chrome fires `afterprint` after its PDF is made.
- **Stop pauses, New trip restarts** (user's decision, 2026-11-01): Stop keeps the conversation, so the next message
  carries on ("make it 6 days"); New trip starts afresh in the same thread instead of opening a new one. After a stop
  the agent still asks again for missing details (user's decision: no "never mind" handling).
- **`new_trip` rides on the next message, not a separate "new trip" route:** the reset and the message are one
  input, so it can't race a stopped run that is still finishing its step on the server (such a run's late writes go
  to the old checkpoint, which is harmless).
- **The stopped run is closed explicitly in a worker thread:** tested on a toy graph, a disconnected sync generator
  was never closed (it lingered until garbage collection); closing it waits for running steps, so not on the event loop.
- **SerpApi quota: 250 searches a month (free plan).** The user asked to keep Phase 8 testing under 25; it used 4. A new plan uses 1 search (hotels) or 2 (hotels and flights); changes use none (`hotels_searched_for` / `flights_searched_for`); the exact same search within an hour is free (SerpApi's cache). Check usage without spending a search: `GET https://serpapi.com/account.json?api_key=…` (`this_month_usage`, `plan_searches_left`).

## Environment gotchas

- **Ports:** 8000–8003 and 8080 are used by the user's Docker containers. Backend runs on **8010**.
- **Supabase latency:** ~170–200 ms per round trip (Asia-Pacific region), so each chat turn has ~2–3 s of checkpoint load/save before the first step.
- **Windows allows two servers to bind the same port** silently; requests can hit the older one. Check with `Get-NetTCPConnection -LocalPort 8010`. (On 2026-11-01 it and `netstat` listed no listeners at all while the servers were up; finding the processes by command line, `Get-CimInstance Win32_Process`, worked.)
- **A second `next dev` in `frontend/` refuses to start** while the user's runs ("Another next dev server is already running"). To test against a scratch backend, drive the user's :3000 and rewrite its API calls with puppeteer request interception (`browser\stop_ui.mjs`).
- **Python test clients: use `127.0.0.1`, not `localhost`:** httpx on Windows tries IPv6 first and every request took ~2.5 s against uvicorn (IPv4 only).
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

## How Phase 9 was verified (2026-10-31)

- **Live Google Hotels searches with the 4.0+ filter:** Istanbul (Dec 10–13, 2) and Skardu (Nov 20–24, 4), 2 SerpApi
  searches; every later run hit SerpApi's cache. Usage after testing: 8 of 250 this month (242 left).
- **`find_hotels` offline** (saved responses, real Tavily and the model): 3 offers each; Istanbul got summaries for
  all 3 (Booking.com, TripAdvisor, Trip.com), Skardu 1 of 3. Fallbacks: no Tavily key, Tavily finding nothing, the
  model failing → offers kept without summaries; a made-up link, a wrong hotel number or an empty summary is dropped;
  the same trip isn't searched again.
- **Through the API** (own server on :8011, in-memory): Skardu by car → outline with 3 reviewed hotels →
  picked the 2nd → plan with it as the stay (location rating in the text) → "make it cheaper" with no hotel search and
  the hotel kept → reload restores the reviews. `find_hotels` and `research_trip` started together; the outline
  started 7.4 s later.
- **Headless Chrome** (puppeteer-core in the session scratchpad, on the user's :3000 + :8010; one Skardu test
  conversation is in Supabase): outline card and plan's stay with "Travelers say" and "Near", 400px wide without
  overflow, no console errors. Frontend `npx tsc --noEmit` and `npm run lint` pass.
- Scripts and saved responses: `C:\Users\mubas\AppData\Local\Temp\claude\c--MY-DATA-REPOS-Agentic-AI-Agentic-AI-trip-planner\6cfa2e3a-d1ac-472b-9b8e-33e869d5c20f\scratchpad\`
  (`phase9_offline.py`, `phase9_api.py`, `serp\istanbul.json`, `serp\skardu.json`, `browser\phase9.mjs`). Not in the
  repo; the folder may be cleared.

## How Phase 10 was verified (2026-10-31)

- **Headless Chrome on the user's :3000 + :8010**, two saved conversations loaded read-only (Skardu
  `fe2a048d-…`, hotel with reviews; Istanbul `d1fc36e4-…`, hotel and flight), dark theme on purpose, `window.print`
  stubbed: the button marks one plan and sets the title ("Skardu trip 2026-11-20"); in print media nothing outside
  the plan is visible, the button is hidden, colors are light; `page.pdf()` (what the dialog saves) gave 5 and 6
  clean pages; afterwards the mark and title are restored; Ctrl+P without the button prints the whole page; no
  console errors. The button on screen at 1280px (dark) and 400px (light). `npx tsc --noEmit`, `npm run lint` pass.
- Script and PDFs: `browser\phase10.mjs`, `browser\skardu.pdf`, `browser\istanbul.pdf` in the same session scratchpad.

## How Stop and New trip were verified (2026-11-01)

- **Toy graph** (a → b 1 s ‖ c 6 s → d, same streaming code as `/api/chat`): a client disconnecting after b → d never
  runs; with the fix the run is closed in a worker thread once c finishes and `/health` answers in 0.03 s; a new turn
  on the thread starts at a. A new message during an `interrupt()` drops the pause, and `trip: None` in the input
  clears the trip.
- **Real API** (own server on :8011, in memory, real models, only incomplete trips so no SerpApi): stopped 0.3 s into
  "I want to go to Hunza" → server stays responsive; the next message ("Actually, make it Skardu") reads both
  messages and the stopped step's questions are gone. From "Skardu for 5 days from December 5, me and my wife",
  "I want to go to Lahore" carries on (asks only the budget); with `new_trip` it asks dates, travelers and budget.
  After a seeded finished Skardu plan, "Let's do Lahore instead" plans Lahore with Skardu's dates, 2 travelers and
  200k; with `new_trip` the trip is cleared and it asks again.
- **Headless Chrome** on the user's :3000 with API calls rewritten to :8011: Stop while working (Send back, box
  enabled, "Stopped" note), Stop on the questions card (card shows "Asked"), New trip (line, button disabled, next
  request `new_trip: true`, only that one), reload (line between the trips, pending questions active with Stop), New
  trip while working (stops, no note); 400px without overflow; no console errors. `npx tsc --noEmit`, `npm run lint`.
- Scripts: `stop\server.py`, `stop\client.py`, `stop\pause.py`, `stop\stop_api.py`, `stop\after_plan.py`,
  `browser\stop_ui.mjs` in the same session scratchpad.

## How the fuel and getting-there refinement was verified (2026-11-01)

- **The user's thread** (`78cfebab-…`, read-only from Supabase, with its checkpoint history): research had 3 findings, no
  transport or origin, fuel made up, the taxi from taxigator.net; plan 42,660 → 40,060 → 38,860 over two rebalances.
  The thread still loads with the new models (defaults fill the new fields).
- **Offline** (no model calls): 20 checks of `check_trip` (getting there asked, skipped, not re-asked after a plan, asked
  for a new destination, a card moved past isn't answered), `cars_driven`, `price_drive`, `calculate_budget`,
  `spending_range_for` and `spending_gap`.
- **End to end** (real models and Tavily, in memory, `SERP_API_KEY=` so no SerpApi searches; 25 s between turns for
  Groq's minute limit), replaying the user's chat (Khanaspur, then Murree, budget "not sure"): getting there asked for
  Murree; "Driving our own car from Lahore" → 449 km, PKR 377.91/L (geo.tv, Oct 31) → drive PKR 28,280, no journey
  items, local fuel from the price, no rebalance, total 75,740 as the minimum. "not sure" → no journey, reply says
  so, taxis. From Islamabad → 64.2 km, PKR 4,044; then "make it cheaper" → capped at 52,212, two passes, 46,826,
  drive kept, the paid chairlift swapped for free walks.
- **Headless Chrome** on the user's :3000 with the saved-chat request answered by a stub (no backend writes): budget with
  the "Getting there" row and "The minimum this trip needs", the Getting there card with both links; 1280px dark and
  400px light without overflow; no console errors. `npx tsc --noEmit`, `npm run lint`, VS Code diagnostics clean.
- Scripts in `C:\Users\mubas\AppData\Local\Temp\claude\c--MY-DATA-REPOS-Agentic-AI-Agentic-AI-trip-planner\09d4fb91-dd1f-45e6-868f-eebe7628662d\scratchpad\`:
  `dump_thread.py`, `dump_history.py`, `offline_checks.py`, `e2e.py` (+ `e2e_probe.py`), `stub_thread.py`,
  `browser\drive_card.mjs` (uses puppeteer-core from the Phase 9 scratchpad's `browser\node_modules`). Not in the repo.

## Known issues / open items

- **Stop is only in the browser:** nothing is saved for it. After a reload, a question or outline card the user
  stopped is active again (with Stop), and a step that was stopped mid-way may show its result (e.g. its questions)
  until the next message, which drops it. The "Stopped" note isn't kept either.
- **All trips now share one thread:** the saved conversation (and `GET /api/chat`) grows with every trip. The agent
  reads only the current trip's messages, so its cost doesn't grow.

- **PDF pages can end half empty:** a day that doesn't fit on what's left of a page moves whole to the next one (by
  design: days never split). Chrome's print dialog adds its date, title, URL and page numbers unless "Headers and
  footers" is unticked.

- **Groq's 8,000 tokens a minute slows other steps too:** in the API test, "make it cheaper" spent ~20 s in
  understand_request right after plan_days (Groq) had used the minute's tokens. Not caused by Phase 9 (the review
  summary is on Gemini). Moving more work to Gemini, or a Groq model with a higher limit, would help.
- **Reviews are thin for small places:** Skardu got 1 summary of 3; one came from Booking.com's Skardu city page,
  which quotes guests for each hotel. A hotel with no guest opinions online shows only its Google rating.

- **Plans underspend** (often 50–75% of the budget) before rebalancing; Build 6.1 brings them to 80–100%. If both passes fail, the plan goes out as it is.
- One test run listed ~111,600 of transport for a flying trip (likely a flight item); the base rules now say never to list flights. Not seen again.
- **Journey times from the web are noisy:** Lahore → Skardu 18 h was stable, but Murree came back at 6.9 and 8.7 h (really ~5). So the journey question only fires when less than half a day (6 h) would be left there, not a full day. Without a sourced result, the model's guess is used and the hours aren't quoted.
- **Sourced ≠ exact:** a source can back a place (a restaurant list) more than its price, and items are priced for the group from per-unit prices. The UI says "None are live quotes".
- Research adds ~5–10 s and 5–7 Tavily searches per new plan (1 for the journey, 4–6 for research).
- **Per-person budgets don't follow the traveler count:** "20k each" for 5 → 100k stayed 100k after "we are 4". The prompt rule isn't followed; a code fix would be an Intake `budget_per_person` flag that Python multiplies.
- Every full re-plan shows the outline again (by design: only partial changes skip it).
- Partial re-plans were tested through the API and in Python, not clicked through in the browser yet. The outline card was (headless Chrome, Phase 8).
- The agent map artifact (https://claude.ai/artifact/2eFheHt8bUQU6XL2sKjqzz, "Trip Planner Agent Map": graph routes, one turn, state keys, files) was updated for the fuel/getting-there refinement on 2026-11-01. Update it with each change to the graph, state or files. The docstring at the top of `agent/graph.py` is the diagram in the code.
- **`plan_days` gives up when both providers fail on one attempt:** its 3 attempts only retry a short answer. Seen twice on a Lahore → Murree trip: Groq wrote `"time_of_day": "midday"` (not in the enum; Groq checks the schema after writing) while Gemini timed out at 25 s → "Try again". Catching `PlannerError` per attempt would let attempts 2 and 3 run.
- **Taxi fares still come from fare-estimator sites** (gobytaxi.com, aboutlist.org) when research finds nothing better; the prompt now drops absurd ones (PKR 3.70 a km), not all of them.
- **The day planner sometimes skips meals or adds odd ones** ("Dinner at home in Lahore" on the drive home).
- Test conversations from the browser and API runs (Japan, Lahore, Istanbul, Murree) remain in Supabase; harmless.
- No tests in the repo yet.
- **Return flight times are unknown:** a round-trip search lists the flights out; the flights home need one more search per option (`departure_token`). The plan says the flight home is on the last day and links to Google Flights.
- **Hotels are searched for the destination as a whole**, not the area the outline picks (the outline is written after the search). The picked hotel becomes the stay, so the days follow it. Its nearby places aren't given to the outline or days prompts yet.
- **The outline's themes follow the first flight**; picking another one in the card changes the days (they plan day 1 from its landing), not the themes already shown.
- **"Make it cheaper" keeps the picked hotel**, so it can only cut the days. A cheaper hotel means asking for a new outline (a new plan).
- Hotels without their own site link to the Google Hotels search page.

## Next: more refinements

All planned phases (1–10) are built, and the first refinement (Stop and New trip) is done. The user is bringing
refinements one at a time ("now the issues"). Following their way of working: explain what each change involves and
ask the decisions that are theirs before editing.

# AI Trip Planner — Build Plan

## Product

A chat-first trip planning agent. The user types a request in plain language, such as "Plan 4 days in Istanbul for two, around $1,500", and gets a day-by-day itinerary with a clear budget summary.

- **Chat input.** The main way in. No form to fill.
- **Trip details button**, under the input. The user's own optional panel: destination, dates, travelers and budget. Anything set there is fixed and the agent doesn't ask about it.
- **Currency is app-wide**, chosen in the top bar next to the theme toggle. The agent never asks for it.
- **Questions only when needed (human in the loop).** For anything still missing (destination, dates, travelers, budget), the agent asks in its own words and the user types the answer. No preset options or example amounts.
- **Budget fallback.** If the budget answer isn't usable ("not sure", blank), the agent plans for the minimum realistic budget for that place and says so.
- **Changes in the same chat.** "Make it cheaper" or "add a day" updates the plan.

Run the app as we build it; no separate development, staging or production phases. Use both LLM providers (Groq and Gemini), split across graph steps. Label prices as estimates unless they come from a live provider.

## Done

- **Phase 1 — App running.** FastAPI + Next.js, Groq and Gemini connected.
- **Phase 2 — Trip request experience.** Trip form with validation (2.1), visual design with loading and error states (2.2).
- **Phase 3 — Itinerary.** LangGraph flow overview → days → budget (3.1), budget math in Python (3.2), failure handling with retry (3.3).
- **Phase 4 — Plan view.** Full plan with budget, stay, days and tips (4.1); the form stays editable above the plan for re-planning (4.2, except a "New trip" button). Also: light/dark theme toggle.

Phase 5 replaces the form-first flow of Phases 2–4 with chat. The planning graph, budget math, plan view and design carry over.

## Phase 5 — Chat-first agent (done)

### Build 5.1: Chat API with saved conversations

- `POST /api/chat` takes the message (or answers, or a retry), the conversation id (`thread_id`), the Trip details values and the app-wide currency.
- It streams events back (SSE): progress steps, agent messages (text, questions or a plan), "waiting for answers", errors.
- LangGraph's Postgres checkpointer saves every conversation in Supabase Postgres (`DATABASE_URL` in `backend/.env`). `GET /api/chat/{thread_id}` restores one after a reload, and "Try again" re-runs only the step that failed.

### Build 5.2: Intake agent

- Reads the conversation and works out the trip: destination, dates, travelers, budget, interests, pace and requests.
- Values set in Trip details win. Amounts in another currency are converted to the app currency.
- Gets the user's local date and a small calendar (tomorrow, next week, next month…) worked out in Python, so "next month" or "the 14th" resolve correctly. The `TripRequest` rules check the result, against the user's date.
- Reads only the latest 20 messages; when older ones are left out, the last planned trip stands in for them.

### Build 5.3: Clarifying questions

- When a required value is missing or invalid, the agent writes a question for each one; an `ask` step pauses the graph with `interrupt()` until the user answers in a question card.
- The answers resume the graph and intake runs again, until the trip is complete. A past date or a too-long trip becomes a question that says why.
- The budget is always asked first; only an unusable answer leads to the minimum-budget estimate.

### Build 5.4: Chat UI

- Chat input, the conversation, question cards with a text box per question, and the plan shown as the agent's reply. `AgentActivity` shows the real progress steps.
- Trip details button under the input opens the optional panel. Currency selector in the top bar.
- The browser keeps the conversation id so a reload resumes the chat; "New trip" starts a fresh one.

### Build 5.5: Changes by chat

- A follow-up that changes the trip ("make it cheaper", "add a day") re-plans; the planner gets the previous plan's total to compare against. One that doesn't ("thanks") just gets a reply.

**Outcome:** "4 days in Istanbul for two from December 10, budget 400,000" gets a plan straight away. "Plan me a trip to Japan" gets questions for dates, travelers and budget.

## Agent code structure (done before Phase 6; split by stage after Phase 8)

The agent lives in the `backend/app/agent/` package. After Phase 8, `graph.py` had grown to 937 lines with every node in it, so the nodes moved into one file per stage, with no change in behavior:

- `graph.py`: the map. The flow diagram, the three routing decisions (`next_step_after_request`, `next_step_after_review`, `next_step_after_costs`) and `build_graph()`. About 100 lines.
- `intake.py`: `understand_request` (read_with_model → check_trip → build_questions → classify_change) and `ask_questions`.
- `search.py`: everything that goes to the web. `look_up_journey_time()` for understand_request; the `research_trip`, `find_hotels` and `find_flights` nodes.
- `planning.py`: `outline_trip`, `review_outline`, `plan_days`, `replan_days`, and the helpers they share (`with_real_source()`, `previous_pick_or_first()`, `users_pick()`, `stay_from_hotel()`).
- `costs.py`: `add_up_costs`, `rebalance_costs`, `send_plan`, and `spending_gap()` / `fit_score()`.
- `state.py`: `TripState`, grouped by who sets each key. New state keys go here.
- `common.py`: `announce()`, `ask_llm(schema, prompt, request, failure, primary)` (the other provider is the fallback; a user-safe error), `PlannerError`, `new_message_id()`.
- `prompts.py`: every prompt, and the text that goes with them: `describe_trip()`, `recent_conversation()`, `calendar_text()`, `describe_research()`, `describe_flight()`.

Naming: nodes are verb phrases named after their functions (`graph.add_node(plan_days)`), so the graph reads as steps; each step inside a function has a short comment.

Rules for later phases:

- A new step is a node function in the file for its stage (a new search goes in `search.py`), wired in `build_graph()`, with a label in `STEP_LABELS` if it should show in the activity panel.
- External services get a thin client in `tools/` (Tavily, hotels, flights, Pinecone); the node calls it and turns the result into state.
- Steps that run in parallel each write their own state key (or a key with a reducer), and catch their own failures so the plan is still made.

## The agent's own questions (done, before Phase 6)

- Intake works in three steps: the model reads the conversation (`read_with_model`), Python checks the trip (`check_trip`, with the budget rule in `choose_budget`), then `build_questions` builds the questions.
- Python still asks about every missing or invalid required value. The model can add up to 3 questions of its own (one round per trip) when the answer would change the plan: how the group gets there and around, from which city, and special needs it has a hint about. It doesn't ask what's obvious (a trip abroad means flying).
- The trip has a `transport` value ("driving their own car from Lahore"). With road or train travel, the journey there and back is a transport item on the first and last day (fuel for each car, or tickets), so it counts in the budget. Flights still don't.

**Outcome:** "4 friends going to Murree next weekend in one car, budget 60,000" asks only which city they're driving from; the plan includes fuel both ways. "Istanbul for two…" plans straight away.

## Phase 6 — Smarter planning

### Build 6.1: Rebalance loop (done)

- After the budget step, a conditional edge sends plans that spend well under the budget (below about 80%) or over it to a `rebalance` step, then back to the budget step.
- A counter stops it after 2 passes.
- Rebalance (Gemini, Groq fallback) gets the plan, its costs and the exact amount to add or cut, aiming at 90% of the most the plan may cost. Python keeps the new plan only if it fits better; a failed pass keeps the plan as it is.
- Intake sets the plan's spending range (`spending_range_for()`): 80–100% of the budget for a new plan or budget; up to the budget only when it's a ceiling (the model's minimum estimate, or `spend_less`); at most 85% of the current plan when the user asks to spend less (also when combined with other changes); and no upgrade after changing some days.
- Code: `spending_range_for()` in `intake.py`, `spending_gap()`, `rebalance_costs()` in `costs.py`, `next_step_after_costs()` in `graph.py`; `rebalance_count`, `spending_range` in `state.py`.

### Journey check (done, between 6.1 and 6.2)

- Intake estimates `journey_hours` (one way, door to door). Python asks once when getting there and back leaves less than a day at the destination (12 hours of travel or sightseeing a day): "Skardu is a long way to travel, so 2 days would leave almost no time there. Could you add a few days, or get there a faster way?" The hours aren't quoted: they're the model's estimate until Phase 7 researches them.
- The overview gives a long journey its own days ("Drive Lahore to Chilas"), and the days step puts the drive on them.
- Intake always sees the trip as last planned and copies its values unless the latest message changes them (the dates used to drift on follow-ups). The model's budget estimate never replaces an amount the user gave.

### Build 6.2: Outline check (done)

- After `outline_trip`, `review_outline` pauses the graph (`interrupt()`, like `ask_questions`). The chat shows an `OutlineCard`: where to stay, the nightly cost, a theme per day. "Plan the days" continues; typing a change sends it back to `outline_trip` with the old outline and the request.
- Only a new plan gets the outline; changes to an existing plan skip it.

### Build 6.3: Re-plan only what changed (done)

- Intake reads the change (`change_type`, `days_to_change`), and `classify_change()` checks it against what actually changed in the trip:
  - "days" ("swap day 3") → `replan_days` redoes only those days → budget → reply ("I've changed day 3.").
  - "cheaper" or "budget" (only the budget changes) → straight to `budget`, which rebalances the existing plan.
  - "new" (destination, dates, travelers, or several changes) → the full plan with the outline check.

**Outcome:** Plans use the budget well, long journeys are planned honestly, the user checks the outline before the slow step, and changes redo only what they need. Tested end to end on the Skardu conversation: journey question → 5 days with travel days → outline change → 93% of budget → "cheaper" 97k → 79k by rebalance only → "swap day 3" changed only day 3 → "thanks" just replied.

## Phase 7 — Live web research (Tavily)

### Build 7.1: Research step (done)

- `research` node, after intake and before overview (new plans only; the same trip isn't researched twice). 4–6 Tavily searches in parallel: areas to stay with prices, sights with entry fees, food prices, local transport; for road trips also road conditions (past month only, since they go stale) and the petrol price. Gemini turns the results into up to 15 findings (topic, name, what the source says, link); findings whose link isn't a search result are dropped.
- **Journey time** (intake, before the journey check): one search for "Lahore to Skardu by road driving time", read by Groq, once per route. Used only with a source and at most 48 hours (a "7-day road trip" was once read as 144 hours). The journey question quotes the hours only when they're sourced. Lahore → Skardu came out at 18 hours in 5 of 5 runs after the prompt was tuned (the model had guessed 10).
- Code: `tools/tavily.py` (`search()`, `search_all()`), `research_trip()`, `research_queries()`, `look_up_journey_time()` in `search.py`.

### Build 7.2: Sources on items (done)

- The planning steps (overview, days, redo_days, rebalance) get the findings and set `source_url` on the stay and on items whose price comes from one. Python keeps only links that are research findings.
- The plan shows the source site next to each sourced price ("psopk.com") and "AI estimate" on the rest; the trip header shows the sourced journey time; the budget footnote says which is which.

### Build 7.3: Works without it (done)

- No key: no research step, the plan is made as before, every price says "AI estimate", and the footer says web research is off. Tavily failing: the research step finds nothing and planning goes on. Both tested.

**Outcome:** Real places and recent prices with links, kept apart from AI guesses. Skardu test: 13 findings, the stay and 7 of 21 items sourced (fuel from the PSO price page, sights from trip.com and TripAdvisor).

## Phase 8 — Real flights and hotels (done)

Provider: SerpApi (Google Hotels and Google Flights) for both, with one key (`SERP_API_KEY`). Amadeus closed its self-service APIs on July 17, 2026, Booking.com's API is for contracted partners only, and Duffel / LiteAPI are built for booking inside the app, which is out of scope. The free plan allows 250 searches a month; the exact same search within an hour is served from SerpApi's cache for free.

### Build 8.1: Hotels (done)

- `hotels` node: one Google Hotels search for the destination, dates and group, priced for rooms of two (Google prices a room for the guests searched; 5 travelers = 3 rooms). Python keeps 3: the best-rated that fit the budget (at most a third of it for the stay; a rating counts only with 50+ reviews), then the cheapest of the rest.
- The picked hotel replaces the model's estimate of the stay, at its live price and with its own site as the link. Rebalance never changes it (the prompt says so and Python keeps the stay). No search for a day trip.

### Build 8.2: Flights (done)

- For a trip by air, intake asks which city they fly from (the prompt used to say not to). The `flights` node gets the airport codes from Groq ("IST,SAW"; Python checks the format) and makes one round-trip search on Google Flights; it keeps Google's best picks, then the cheapest, 3 in all.
- **The budget doesn't cover flights** (the user's decision): the plan shows the flight in its own card and under the budget total ("Flights not included: …"), and the reply mentions it. Flight prices are for the whole group, round trip (checked: 2 adults cost exactly twice 1 adult).
- Overview and days plan the first day from when the flight lands.

### Build 8.3: Pick in the outline card (done)

- The outline card lists the 3 hotels and 3 flights with radio buttons, the outline's picks selected. "Plan the days" (or a change) sends the picks with the outline answer (`{outline, hotel, flight}`), and `review_outline` puts them in the plan. One pause, not a second one.

### Build 8.4: Search in parallel (done)

- After intake, a new plan fans out to `research`, `hotels` and `flights` at the same time; `overview` waits for all three. Each writes its own state keys and catches its own failures: without the key, for a road trip (no flights), or when a search fails, that part is left out and the plan uses estimates.
- The same trip isn't searched twice (`hotels_searched_for`, `flights_searched_for`), so changes to a plan cost no searches.
- Code: `tools/serpapi.py` (`hotels()`, `flights()`), `find_hotels()`, `find_flights()`, `pick_best_hotels()` in `search.py`, `previous_pick_or_first()`, `users_pick()`, `stay_from_hotel()` in `planning.py`; `HotelOption`, `FlightOption`, `Airports` in `schemas.py`.

**Outcome:** Stay and flight costs come from real offers, with links. Tested on Istanbul for two from Lahore (3 hotels from PKR 16,007 a night, flights from PKR 350,222 return for 2; the picked hotel and flight in the plan, kept through rebalance and "make it cheaper") and Murree by car (hotels for 2 rooms, no flight search). Testing used 4 SerpApi searches.

## Phase 9 — Traveler reviews (Pinecone)

### Build 9.1: Load reviews

- Load a public reviews dataset: split it into chunks, embed them, and store them in Pinecone, one namespace per city.

### Build 9.2: Search reviews

- A tool that finds and ranks the reviews most relevant to a question.
- Code: `tools/reviews.py`; a reviews step that runs as one more parallel branch.

### Build 9.3: Show them

- "What travelers say" on stays and activities, with sources. Only places in the dataset have reviews.

**Outcome:** Recommendations backed by what real travelers said.

## Phase 10 — PDF export

### Build 10.1: Print layout

- A clean layout of the plan for paper.

### Build 10.2: Download PDF

- A "Download PDF" button on the plan.

**Outcome:** The user can save or share the plan as a PDF.

## Not included

- Booking inside the app (payments, passenger details). Phase 8 covers search and booking links.
- User accounts and sign-in.
- Redis, Kubernetes, background job queues.
- Calendar export, public sharing, maps, multiple languages.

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

## Agent code structure (done, before Phase 6)

`graph.py` moved into the `backend/app/agent/` package, with no change in behavior:

- `graph.py`: every node and the wiring (`build_graph()`), in one file so the whole flow reads top to bottom.
- `state.py`: `TripState`. New state keys go here.
- `common.py`: `announce()`, `ask_llm()` (model call with fallback and a user-safe error), `PlannerError`, `new_id()`.
- `prompts.py`: every prompt, and `describe()` (the trip as prompt text).

Rules for later phases:

- A new step is a node function in `graph.py`, wired in `build_graph()`, with a label in `STEP_LABELS` if it should show in the activity panel.
- External services get a thin client in `tools/` (Tavily, hotels, flights, Pinecone); the node calls it and turns the result into state.
- Steps that run in parallel each write their own state key (or a key with a reducer), and catch their own failures so the plan is still made.

## The agent's own questions (done, before Phase 6)

- Intake works in three steps: the model reads the conversation (`read_request`), Python checks the trip (`check_trip`, with the budget rule in `choose_budget`), then `questions_to_ask` builds the questions.
- Python still asks about every missing or invalid required value. The model can add up to 3 questions of its own (one round per trip) when the answer would change the plan: how the group gets there and around, from which city, and special needs it has a hint about. It doesn't ask what's obvious (a trip abroad means flying).
- The trip has a `transport` value ("driving their own car from Lahore"). With road or train travel, the journey there and back is a transport item on the first and last day (fuel for each car, or tickets), so it counts in the budget. Flights still don't.

**Outcome:** "4 friends going to Murree next weekend in one car, budget 60,000" asks only which city they're driving from; the plan includes fuel both ways. "Istanbul for two…" plans straight away.

## Phase 6 — Smarter planning

### Build 6.1: Rebalance loop

- After the budget step, a conditional edge sends plans that spend well under the budget (below about 80%) or over it to a `rebalance` step, then back to the budget step.
- A counter stops it after 2 passes.
- Code: `rebalance_node` and the routing function after `budget` in `graph.py`; the counter in `state.py`.

### Build 6.2: Outline check

- Before the slow day-by-day step, the agent shows the outline (where to stay, day themes) as a question card: "Plan the days" or "Change something".
- Code: a pause step with `interrupt()`, like `ask`, between `overview` and `days`.

### Build 6.3: Re-plan only what changed

- "Swap day 2" redoes day 2; a budget change goes to rebalance; nothing else is re-run.

**Outcome:** Plans use the budget well, and changes are fast.

## Phase 7 — Live web research (Tavily)

### Build 7.1: Research step

- Looks up areas to stay with price ranges, attractions with entry fees, and local transport costs, keeping the source links.
- Code: `tools/tavily.py` (client) and a `research` node in `graph.py`; runs after intake, before overview.

### Build 7.2: Sources on items

- The planning steps get the findings. Items backed by a source show a link; everything else stays labelled as an AI estimate.

### Build 7.3: Works without it

- With no key, or if Tavily fails, the plan is still made and says which details are estimates.

**Outcome:** Real places and recent prices with links, kept apart from AI guesses.

## Phase 8 — Real flights and hotels

Provider choice happens when this phase starts. Amadeus closed its self-service APIs on July 17, 2026, and Booking.com's API is for contracted partners only. Open options: Duffel or Google Flights data via SerpApi (flights); LiteAPI or SerpApi Google Hotels (hotels).

### Build 8.1: Hotels agent

- Searches by area, dates, guests and price; returns the best options with real nightly prices and booking links, replacing the guessed stay cost.

### Build 8.2: Flights agent

- Asks where the user is flying from, searches flights, and adds a flights line to the budget (today the budget leaves flights out).

### Build 8.3: Pick an option

- The top 3 hotels and flights appear as question cards; the choice goes into the plan.

### Build 8.4: Search in parallel

- Hotels and flights are searched at the same time (parallel branches in the graph), alongside research. Live prices are labelled apart from estimates, and the plan still works if a provider fails.
- Code: `hotels` and `flights` nodes in `graph.py`, each writing its own state key; the graph fans out after intake and joins at overview.

**Outcome:** Stay and flight costs come from real offers, with booking links.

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

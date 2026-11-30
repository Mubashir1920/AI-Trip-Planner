# AI Trip Planner

Chat-first, budget-aware trip planning agent: Next.js frontend + FastAPI/LangGraph backend,
conversations saved in Supabase Postgres. See [plan.md](plan.md) for the build phases.

## Run it

Requires Node 22 (`nvm use 22.23.1`) and [uv](https://docs.astral.sh/uv/).

**Backend** — http://localhost:8010 (API docs at `/docs`)

```bash
cd backend
cp .env.example .env   # first time only — fill in your keys and DATABASE_URL
uv run fastapi dev app/main.py --port 8010
```

`DATABASE_URL` is the Supabase "Session pooler" connection string. On first start the backend
creates LangGraph's checkpoint tables there. Without it, conversations are kept in memory and
lost whenever the server restarts.

`TAVILY_API_KEY` (optional) turns on web research: real travel times, places and prices with
source links, what travelers say about the hotels offered, the bus or train fare there, and a price
check that looks up every item the planner priced itself (meals, fares, tickets). A price stays an AI
estimate only when the web gives none, and a web price is kept only when the words it comes from are
on the linked page. A new plan uses about 15–20 searches (the free plan allows 1,000 a month); changes
to a plan search only what's new. Without it, plans are made the same way and every price is an AI
estimate.

`SERP_API_KEY` (optional) turns on live hotel and flight prices (SerpApi: Google Hotels, Google
Flights). The outline then offers 3 hotels rated 4.0 or more, and 3 round-trip flights when the
group flies, to pick from. Flights are shown apart from the budget. The free plan allows 250 searches a month: a new
plan uses 1 (hotels) or 2 (hotels and flights); changes to a plan use none, and the same search
within an hour is free.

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
    main.py     # FastAPI app, CORS, routes: /api/health, POST /api/chat (streams events; the browser stops
                #   a turn by disconnecting), GET /api/chats (the sidebar's list), GET /api/chat/{thread_id}
                #   (saved conversation), DELETE /api/chat/{thread_id} (deletes it for good)
    config.py   # settings from backend/.env (models, keys, DATABASE_URL)
    memory.py   # checkpointer and chat list: Supabase Postgres, or memory without DATABASE_URL
    chats.py    # the chat list: a title per conversation (its trip, or its first message) and when it was
                #   last active, in a `chats` table; conversations saved before it are added on startup
    llm.py      # get_llm(provider), structured_llm(schema, primary, fallback)
    agent/      # the chat agent (LangGraph): understand_request -> (ask_questions, pauses for answers) ->
                #   research_trip + find_hotels + find_flights + find_fuel_price + find_fare (in parallel) -> outline_trip
                #   -> review_outline (pauses; pick a hotel and flight) -> plan_days -> check_prices -> add_up_costs
                #   (-> rebalance_costs -> check_prices, up to 2x) -> send_plan; changes go to replan_days or straight
                #   to add_up_costs
      graph.py    # the map: flow diagram, the routing decisions, build_graph()
      intake.py   # understand_request (read the request, check the trip, questions, what changed) + ask_questions
      search.py   # what the web says: journey time and road km, research_trip, find_hotels (with reviews), find_flights,
                  #   find_fuel_price (the drive at today's petrol price), find_fare (bus or train tickets at the fare on
                  #   the web); the last five in parallel
      planning.py # outline_trip, review_outline, plan_days, replan_days
      prices.py   # check_prices: the web price of every item the planner priced itself (meals share two searches),
                  #   kept only when its words are on the linked page; AI estimates are what the web has no price for
      costs.py    # add_up_costs, rebalance_costs, send_plan
      state.py    # TripState: what the graph remembers per conversation, grouped by who sets it
      common.py   # announce(), ask_llm() (model call, the other provider as fallback), PlannerError, new_message_id()
      prompts.py  # every prompt, plus the text around them: describe_trip(), recent_conversation(), calendar_text(), ...
    tools/      # thin clients for external services
      tavily.py   # web search (optional): search(), search_all() in parallel
      serpapi.py  # live offers (optional): hotels() from Google Hotels (rated 4.0+), flights() from Google Flights
    budget.py   # budget totals, the drive and the bus or train tickets, calculated in Python
    schemas.py  # TripRequest, TripDetails, ChatRequest, LLM outputs, TripPlan, ChatMessage
frontend/
  src/
    app/          # page + layout (top bar: CurrencySelect, ThemeToggle); globals.css: design tokens and
                  #   the print layout for Download PDF
    components/   # Planner (the page: which chat is open) -> ChatSidebar (saved chats, New chat, delete with
                  #   a confirm; a drawer on phones) and Chat (runs one conversation; Stop) -> ChatInput (Send, or Stop), Message,
                  #   QuestionCard, OutlineCard (with hotel and flight choices); both fold to one line once
                  #   answered (Folded),
                  #   AgentActivity, PlanView (with Download PDF), SourceLink (price source or "AI estimate"),
                  #   HotelNotes (what travelers say about a hotel, what's near it),
                  #   TripDetailsPanel (optional fixed values)
                  # CurrencySelect (app-wide currency), ThemeToggle, Spinner, BackendStatus,
                  #   FadeIn, MotionProvider
    lib/types.ts    # every shared type (mirrors schemas.py) + UI state types
    lib/api.ts      # every call to the backend, incl. the stream reader
    lib/currency.ts # app-wide currency, saved in localStorage
    lib/validate.ts # Trip details checks (same rules as TripRequest)
    lib/format.ts   # money and date formatting
```

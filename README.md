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
source links. Without it, plans are made the same way and every price is an AI estimate.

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
    main.py     # FastAPI app, CORS, routes: /api/health, POST /api/chat (streams events),
                #   GET /api/chat/{thread_id} (saved conversation)
    config.py   # settings from backend/.env (models, keys, DATABASE_URL)
    memory.py   # checkpointer: Supabase Postgres, or memory without DATABASE_URL
    llm.py      # get_llm(provider), structured_llm(schema, primary, fallback)
    agent/      # the chat agent (LangGraph): intake -> (ask, pauses for answers) -> research -> overview -> check_outline
                #   (pauses) -> days -> budget (-> rebalance, up to 2x) -> reply; changes go to redo_days or straight to budget
      graph.py    # every node (intake, ask, research, overview, check_outline, days, redo_days, budget, rebalance,
                  #   reply) + build_graph()
      state.py    # TripState: what the graph remembers per conversation
      common.py   # announce(), ask_llm() (model call + fallback), PlannerError, new_id()
      prompts.py  # every prompt, plus describe() / describe_research() (the trip and its findings as prompt text)
    tools/      # thin clients for external services
      tavily.py   # web search (optional): search(), search_all() in parallel
    budget.py   # budget totals, calculated in Python from the estimates
    schemas.py  # TripRequest, TripDetails, ChatRequest, LLM outputs, TripPlan, ChatMessage
frontend/
  src/
    app/          # page + layout (top bar: CurrencySelect, ThemeToggle)
    components/   # Chat (runs the conversation) -> ChatInput, Message, QuestionCard, OutlineCard,
                  #   AgentActivity, PlanView, SourceLink (price source or "AI estimate"),
                  #   TripDetailsPanel (optional fixed values)
                  # CurrencySelect (app-wide currency), ThemeToggle, Spinner, BackendStatus,
                  #   FadeIn, MotionProvider
    lib/types.ts    # every shared type (mirrors schemas.py) + UI state types
    lib/api.ts      # every call to the backend, incl. the stream reader
    lib/currency.ts # app-wide currency, saved in localStorage
    lib/validate.ts # Trip details checks (same rules as TripRequest)
    lib/format.ts   # money and date formatting
```

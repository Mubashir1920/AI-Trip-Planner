# v **AI Trip Planner** 

LangChain · LangGraph · Multi-Agent Production System 

Architecture · HITL · RAG · Workflows · Tech Stack 

Version 1.0 | October 2026 | AI Engineering Team 

## **Table of Contents** 

|1. Project Overview & What We Built|3|
|---|---|
|2. Key Features|3|
|3. System Requirements|4|
|4. Tools & Libraries Used|5|
|5. High-Level Architecture|6|
|6. Multi-Agent Workflow (LangGraph)|7|
|7. RAG Integration|8|
|8. Human-in-the-Loop (HITL)|9|
|9. Production Practices|10|
|10. Backend Tech Stack|11|
|11. Frontend Tech Stack|12|
|12. API Reference|12|
|13. Deployment & Infrastructure|13|



## **1. Project Overview — What We Built** 

The **AI Trip Planner** is a production-grade, budget-aware travel planning assistant built on **LangChain** and **LangGraph** . A user provides their destination, travel dates, number of travelers, and total budget. The system then orchestrates a network of specialized AI agents to produce a complete, day-by-day itinerary including flights, hotels, activities, restaurants, and a detailed cost breakdown — all guaranteed to stay within the stated budget. 

I **Core Value Proposition:** Tell the system your budget once. It plans everything — flights, stay, food, activities — and hands back a ready-to-use trip plan with itemised costs and booking links. 

### **1.1 Problem Statement** 

Manual trip planning requires visiting dozens of websites, manually comparing prices, and reconciling costs against a budget — a time-consuming and error-prone process. Existing solutions (Google Trips, TripAdvisor) are either read-only or ignore budget constraints. Our system solves this by automating the entire research-and-plan loop with intelligent agents that collaborate in a directed workflow. 

### **1.2 What Makes This a Multi-Agent System?** 

Rather than a single monolithic LLM prompt, we decompose the planning problem into **six specialized agents** , each owning a narrow domain. LangGraph orchestrates their execution as a **stateful directed graph** with conditional edges, checkpoints, and human approval gates. 

## **2. Key Features** 

|**Budget-Aware Planning**|User specifies total budget; the system allocates it across flights, hotel,<br>food, and activities with real-time price fetching.|
|---|---|
|**Multi-Agent Orchestration**|Six LangGraph agents (Planner, Flight, Hotel, Activity, Restaurant,<br>Budget) collaborate via a shared state graph.|
|**Real-Time Data via Tools**|Agents call live APIs (Amadeus, Booking.com, Google Places,<br>OpenWeatherMap) using LangChain tool wrappers.|
|**RAG-Powered**<br>**Recommendations**|A vector store of 500K+ travel reviews (Pinecone) enriches agent<br>responses with community insights.|
|**Human-in-the-Loop (HITL)**|Before finalizing the plan, the system pauses and shows the user a draft<br>for approval, modification, or regeneration.|
|**Streaming UI**|Token-by-token streaming via Server-Sent Events (SSE) gives a real-time<br>'thinking' experience in the frontend.|
|**Persistent Memory**|Conversation history and partial plans are stored in Redis and<br>PostgreSQL so sessions survive restarts.|
|**Cost Breakdown & Alerts**|Automatic budget-vs-actual comparison with warnings if any agent's<br>suggestion exceeds allocation.|
|**Multi-Language Support**|LLM prompts are templated in English; translation agent converts the final<br>plan to the user's locale.|
|**Export Options**|Users can export their trip plan as PDF, add events to Google Calendar,<br>or share via a public link.|



## **3. System Requirements** 

### **3.1 Functional Requirements** 

- User can input destination, travel dates, number of travelers, and total budget. 

- System returns a complete day-by-day itinerary within budget. 

- Each itinerary item (flight, hotel, activity) includes name, cost, booking link, and description. 

- System supports single-city and multi-city trips. 

- User can modify budget mid-session and the plan regenerates affected sections only. 

- HITL checkpoint: user must approve the high-level plan before detailed search begins. 

- System saves session state so users can resume an incomplete plan. 

- Trip export as PDF or Google Calendar invite. 

- System surfaces budget warnings before finalizing. 

- Multi-language output (English, Urdu, Arabic, French, Spanish). 

### **3.2 Non-Functional Requirements** 

|**NFR**|**Target / Approach**|
|---|---|
|Response Latency|First meaningful token streamed within 2 s; full plan within 30 s.|
|Availability|99.9% uptime SLA using k8s health checks + HPA.|
|Scalability|Horizontal scale to 500 concurrent planning sessions.|
|Security|API keys stored in Vault; all secrets injected via env at runtime.|
|Observability|Full LLM traces via LangSmith; metrics in Prometheus/Grafana.|
|Cost Control|Per-session LLM token budget cap enforced by middleware.|
|Data Privacy|No user PII stored beyond session TTL (24 h default).|



### **3.3 External API Dependencies** 

|**API / Service**|**Purpose**|**Status**|
|---|---|---|
|Amadeus Travel API|Real-time flight search & pricing|Required|
|Booking.com API|Hotel availability & pricing|Required|
|Google Places API|Restaurants & activities|Required|
|OpenWeatherMap API|Weather forecast for dates|Optional|
|Exchangeratesapi.io|Currency conversion|Required|
|Google Calendar API|Calendar export|Optional|
|Pinecone|Vector similarity search (RAG)|Required|



|**API / Service**||**Purpose**|**Status**|
|---|---|---|---|
|OpenAI / Anthropic|LLM backbone||Required|



## **4. Tools & Libraries Used** 

### **4.1 Core AI / Orchestration** 

|**Tool**|**Version/Tier**|**Role**|
|---|---|---|
|LangChain|0.3.x|Agent framework, tool wrappers, prompt templates,<br>memory.|
|LangGraph|0.2.x|Stateful multi-agent graph orchestration, checkpointing,<br>HITL gates.|
|LangSmith|Cloud|LLM tracing, evaluation, prompt playground.|
|OpenAI GPT-4o|gpt-4o|Primary reasoning LLM for Planner & Budget agents.|
|Claude 3.5 Sonnet|claude-3-5-sonn<br>et|Secondary LLM for itinerary drafting.|
|Pinecone|v3|Managed vector database for RAG travel review corpus.|
|text-embedding-3-small|OpenAI|Embedding model for RAG queries.|



### **4.2 Backend Stack** 

|**Library/Service**|**Version**|**Role**|
|---|---|---|
|FastAPI|0.115|REST + SSE API server, async endpoints.|
|Python|3.12|Primary language.|
|PostgreSQL|16|Persistent session & plan storage.|
|Redis|7.2|Short-term session cache, LangGraph checkpointing.|
|Celery + RabbitMQ|5.4 / 3.13|Background task queue for long-running agent runs.|
|SQLAlchemy|2.0|ORM for PostgreSQL.|
|Pydantic v2|2.x|Request/response validation & settings management.|
|httpx|0.27|Async HTTP client for external API calls.|
|Docker / k8s|latest|Containerization and orchestration.|
|HashiCorp Vault|1.17|Secret management.|
|Prometheus + Grafana|latest|Metrics & dashboards.|



### **4.3 Frontend Stack** 

**Next.js 15** 

App Router, RSC, SSE client, streaming UI. 

|**TypeScript 5**|Type-safe frontend code.|
|---|---|
|**TailwindCSS + shadcn/ui**|Styling and component library.|
|**Zustand**|Client-side state management for session & plan.|
|**React Query (TanStack)**|Server state, refetch on HITL approval.|
|**Framer Motion**|Animation for plan reveal and streaming text.|
|**React Map GL (Mapbox)**|Interactive trip map showing all stops.|
|**Vercel**|Hosting & edge deployment.|



## **5. High-Level Architecture** 

**Architecture Pattern:** Event-driven multi-agent pipeline with a LangGraph state machine at the core, exposed via a FastAPI async backend, consumed by a streaming Next.js frontend. All agent state persists in Redis (short-term) and PostgreSQL (long-term). 

### **5.1 Component Diagram (Text Representation)** 

|**Layer**|**Technology**|**Responsibility**|
|---|---|---|
|CLIENT LAYER|Next.js 15 (Vercel)|Browser→SSE stream, HITL approval UI, Map|
|API GATEWAY|FastAPI + Nginx|Auth, rate limiting, SSE endpoint, REST<br>endpoints|
|AGENT<br>ORCHESTRATOR|LangGraph StateGraph|6 agents as graph nodes, conditional edges,<br>checkpointing|
|AGENT NODES|LangChain AgentExecutor|Planner, Flight, Hotel, Activity, Restaurant,<br>Budget agents|
|TOOL LAYER|LangChain Tools|Amadeus, Booking, Google Places, Weather,<br>Currency tools|
|MEMORY LAYER|Redis + PostgreSQL|Short-term checkpoints (Redis), long-term plans<br>(Postgres)|
|RAG LAYER|Pinecone + Embeddings|Travel review corpus, similarity search for<br>recommendations|
|OBSERVABILITY|LangSmith + Prometheus|LLM traces, latency metrics, cost tracking|
|INFRA|Kubernetes (EKS/GKE)|HPA, rolling updates, secrets from Vault|



### **5.2 Data Flow** 

- **Step 1:** User submits trip form (destination, dates, travelers, budget) via Next.js UI. 

- **Step 2:** FastAPI receives request, creates session (UUID), stores initial state in Redis, returns 

- session_id. 

- **Step 3:** Celery worker picks up the planning task and initializes LangGraph StateGraph. 

- **Step 4:** Graph executes: Planner Agent → HITL Checkpoint → Flight Agent → Hotel Agent → Activity 

- Agent → Restaurant Agent → Budget Agent. 

- **Step 5:** Each agent emits SSE events; Next.js frontend renders them incrementally. 

- **Step 6:** At HITL checkpoint, execution pauses. User reviews & approves/modifies the draft plan. 

- **Step 7:** On approval, graph resumes from checkpoint (stored in Redis). Final plan saved to 

- PostgreSQL. 

- **Step 8:** User can export, share, or calendar-sync the finalized plan. 

## **6. Multi-Agent Workflow — LangGraph** 

LangGraph models our pipeline as a **StateGraph** — a directed graph where each node is an agent function and edges represent control flow. All agents share a typed **TripState** TypedDict which carries the evolving plan, budget ledger, user preferences, and conversation history. 

### **6.1 TripState Schema** 

##### **Python (simplified):** 

```
from typing import TypedDict, List, Optional
from langgraph.graph import StateGraph, END
class TripState(TypedDict):
    destination: str
    start_date: str
    end_date: str
    num_travelers: int
    total_budget: float
    currency: str
    high_level_plan: Optional[str]
    flights: List[dict]
    hotels: List[dict]
    activities: List[dict]
    restaurants: List[dict]
    budget_breakdown: dict
    hitl_approved: bool
    messages: List[dict] # conversation history
    errors: List[str]
```

### **6.2 Agent Nodes** 

#### **Planner Agent** 

Entry point. Reads user input, calls RAG for destination context, produces a high-level itinerary skeleton (how many days, rough allocations). Routes to HITL gate. 

#### **Flight Agent** 

Searches Amadeus API for real-time flight options within flight_budget. Ranks by price+duration. Updates state.flights. 

#### **Hotel Agent** 

Queries Booking.com API for hotel availability. Filters by hotel_budget per night. Respects dates from state. 

#### **Activity Agent** 

Calls Google Places API + RAG reviews to recommend activities. Respects activity_budget. Fills state.activities. 

#### **Restaurant Agent** 

Recommends restaurants per day using Google Places + RAG. Filters by cuisine preference and food_budget. Fills state.restaurants. 

#### **Budget Agent** 

Final node. Aggregates all costs, compares against total_budget, raises alerts for overruns, and produces the final cost breakdown table. 

### **6.3 Graph Edges & Conditional Routing** 

LangGraph supports **conditional edges** — the next node is chosen dynamically based on state. Key routing decisions: 

- After Planner Agent → route to HITL gate (always). 

- After HITL gate → if hitl_approved = True: route to Flight Agent. If user requests changes: route back to Planner Agent. 

- After Budget Agent → if total_cost > budget * 1.05: route to a Rebalance sub-graph. Else → END. 

- Any agent can route to an Error Handler node on API failure, which retries up to 3x then falls back to cached data. 

## **7. RAG Integration — Retrieval-Augmented Generation** 

RAG enriches agent responses with real traveler experiences rather than relying solely on the LLM's training data (which may be stale). We index a corpus of **500,000+ travel reviews** from TripAdvisor, Google, and Booking.com into **Pinecone** . Agents query this corpus at key decision points. 

### **7.1 RAG Pipeline** 

- **Ingestion (offline):** Travel reviews are scraped, cleaned, and chunked into 512-token segments. 

- Each chunk is embedded using OpenAI text-embedding-3-small and upserted into Pinecone with metadata (destination, category, rating, date). 

- **Retrieval (online — per agent call):** The agent constructs a query (e.g., "best budget hotels near city 

- centre Paris for families"), embeds it, and retrieves the top-8 most similar chunks from Pinecone using cosine similarity. 

- **Augmentation:** Retrieved chunks are injected into the agent's system prompt as a context block: 

- " **Community Insights:** [chunk 1] [chunk 2] ...". The LLM is instructed to cite insights when making recommendations. 

- **Re-ranking:** A cross-encoder (ms-marco-MiniLM-L-6-v2) re-ranks the top-8 hits to top-3 for quality 

- before injection. 

### **7.2 RAG Query Examples per Agent** 

|**Agent**|**RAG Query Template**|
|---|---|
|Planner Agent|"overview of [destination] for [duration] days on a budget"|
|Activity Agent|"top activities [destination] budget traveler family friendly"|
|Restaurant Agent|"best local restaurants [destination] cheap eats authentic cuisine"|
|Hotel Agent|"clean safe budget hotels [destination] city centre near transport"|



### **7.3 Vector Store Schema (Pinecone)** 

Each vector record contains: **id** (UUID), **values** (1536-dim embedding), and **metadata** fields: destination (string), category (hotel|activity|restaurant|general), rating (float), source (tripadvisor|google|booking), review_date (ISO), text_chunk (string). Namespace per destination city keeps queries efficient. 

## **8. Human-in-the-Loop (HITL)** 

HITL in LangGraph is implemented using **interrupt()** — a built-in primitive that pauses graph execution, serialises the current state to the checkpointer (Redis), and waits for an external resume signal. This is NOT a blocking thread — the worker process is freed until the user responds. 

### **8.1 Where HITL Fires** 

#### **Gate 1 — Plan Approval** 

After Planner Agent produces the high-level itinerary skeleton. User sees: destinations, day breakdown, rough budget allocation. Can approve or ask for changes. 

#### **Gate 2 — Budget Alert** 

Triggered by Budget Agent if projected cost > budget * 1.1. User can increase budget, remove activities, or downgrade hotels. 

#### **Gate 3 — Flight Selection** 

If multiple flight options exist within budget, user is shown top 3 options to pick from before booking link is generated. 

### **8.2 LangGraph HITL Implementation** 

##### **Python (simplified agent node with interrupt):** 

```
from langgraph.types import interrupt, Command
def hitl_gate_node(state: TripState):
    # Pause execution — serialise state to Redis checkpointer
    user_decision = interrupt({
        'type': 'plan_approval',
        'payload': state['high_level_plan'],
        'options': ['approve', 'modify', 'cancel']
    })
    # Execution resumes here after user responds
    if user_decision['action'] == 'approve':
        return Command(goto='flight_agent',
                  update={'hitl_approved': True})
    elif user_decision['action'] == 'modify':
        return Command(goto='planner_agent',
                  update={'messages': state['messages'] +
                              [user_decision['feedback']]})
    else:
        return Command(goto=END)
```

### **8.3 Resume Flow (FastAPI Endpoint)** 

##### **Python (FastAPI endpoint for user decision):** 

```
@app.post('/sessions/{session_id}/resume')
async def resume_graph(session_id: str, decision: HITLDecision):
    # Load graph from checkpointer using session_id as thread_id
    config = {'configurable': {'thread_id': session_id}}
    # Send the user's decision as the resume value
    await graph.aupdate_state(config, decision.dict(),
```

```
                         as_node='hitl_gate')
    # Stream resumed execution back to the SSE connection
    return StreamingResponse(stream_graph(session_id, config),
                        media_type='text/event-stream')
```

## **9. Production Practices** 

### **9.1 Observability — LangSmith Integration** 

Every LLM call is traced via LangSmith by setting the environment variables LANGCHAIN_TRACING_V2=true and LANGCHAIN_PROJECT=trip-planner-prod. Traces capture: input tokens, output tokens, latency, tool calls, agent steps, and errors. Dashboards alert on P95 latency > 5 s or error rate > 2%. 

### **9.2 Checkpointing & Fault Tolerance** 

- LangGraph's RedisSaver stores a checkpoint after every node execution. 

- If a worker pod crashes mid-plan, the Celery task is retried and the graph resumes from the last checkpoint — no work is lost. 

- Checkpoints expire after 24 hours (configurable via TTL) to prevent stale sessions. 

- PostgreSQL stores completed plans permanently; Redis is ephemeral. 

### **9.3 Rate Limiting & Cost Control** 

- Each planning session is allocated a maximum of 100,000 tokens across all LLM calls (enforced by a token-counting middleware). 

- External API calls (Amadeus, Booking.com) are rate-limited at 10 RPS per service using a Redis sliding-window counter. 

- A fallback to cached responses (Redis, 1-hour TTL) prevents external API overages during peak traffic. 

- LLM model selection is dynamic: GPT-4o for complex reasoning nodes, GPT-3.5-turbo for simple formatting tasks. 

### **9.4 Error Handling Strategy** 

Every agent node is wrapped in a try/except. On failure the error is appended to state.errors and control passes to the **ErrorHandler node** which decides: (a) retry with exponential backoff (max 3 attempts), (b) fall back to cached/mock data with a user-visible disclaimer, or (c) escalate to a HITL gate asking the user to try again later. 

### **9.5 CI/CD Pipeline** 

|**Stage**|**Tool / Action**|
|---|---|
|Lint & Type-check|ruff, mypy on every PR|
|Unit Tests|pytest + LangSmith dataset evals for agent outputs|
|Integration Tests|Docker Compose spins up full stack; Playwright tests the UI|
|Security Scan|Trivy scans container images for CVEs|
|Deploy to Staging|Auto-deploy on merge to main via GitHub Actions + Helm|
|Canary to Production|10% traffic canary, automated rollback if error rate spikes|



### **9.6 Multi-Agent Production Best Practices** 

- **Immutable State:** Agents never mutate shared state directly — they return updates and LangGraph 

- merges them. Prevents race conditions in parallel agent runs. 

- **Idempotency:** Every tool call uses a deterministic cache key (destination + date + params). 

- Re-running the graph produces the same tool calls, enabling safe retries. 

- **Structured Outputs:** All agents use Pydantic models + LLM structured output (response_format) to 

- guarantee parsable JSON. No free-text parsing. 

- **Prompt Versioning:** Prompts are stored in LangSmith Hub with semantic versioning. Production pulls 

- a pinned version; experiments pull latest. 

- **Parallelism:** Flight, Hotel, and Activity agents run in parallel using LangGraph's Send() primitive, 

- reducing total latency by ~60%. 

- **Graceful Degradation:** If an external API is down, the agent generates a best-effort response from 

- RAG + LLM knowledge and clearly marks items as 'unverified'. 

## **10. Backend Tech Stack — Detailed** 

The backend is a **Python 3.12 / FastAPI** application. All I/O is fully async (asyncio + httpx). Agent runs execute on **Celery workers** backed by RabbitMQ, keeping the API server non-blocking. Infrastructure is containerised with Docker and deployed on Kubernetes. 

### **10.1 Project Structure** 

##### **Directory layout (key paths):** 



<!-- Start of picture text -->
trip-planner-backend/<br>III  app/<br>I III  main.py           # FastAPI app entrypoint<br>I III  api/             # Route handlers (sessions, HITL, export)<br>I III  agents/          # One module per agent<br>I I III  planner.py<br>I I III  flight.py<br>I I III  hotel.py<br>I I III  activity.py<br>I I III  restaurant.py<br>I I III  budget.py<br>I III  graph/           # LangGraph state + graph definition<br>I I III  state.py     # TripState TypedDict<br>I I III  builder.py   # StateGraph construction<br>I III  rag/             # RAG retrieval, indexing<br>I III  tools/           # LangChain tool wrappers<br>I III  models/          # SQLAlchemy ORM models<br>I III  core/            # Config, settings, logging<br>III  tests/<br>III  docker/             # Dockerfiles<br>III  k8s/                # Helm charts<br>III  pyproject.toml<br><!-- End of picture text -->

### **10.2 Key Backend Endpoints** 

|**Method**|**Path**|**Description**|
|---|---|---|
|POST|/api/v1/sessions|Create planning session, returns session_id + SSE URL|
|GET|/api/v1/sessions/{id}/stream|SSE stream of agent events and partial results|
|POST|/api/v1/sessions/{id}/resume|Submit HITL decision to resume graph|
|GET|/api/v1/sessions/{id}/plan|Retrieve completed plan JSON|
|POST|/api/v1/sessions/{id}/export|Export plan as PDF or calendar|
|DELETE|/api/v1/sessions/{id}|Cancel and clean up session|



## **11. Frontend Tech Stack — Detailed** 

The frontend is a **Next.js 15 App Router** application deployed on Vercel. It connects to the FastAPI backend via SSE for real-time streaming. The HITL approval UI is rendered dynamically when the backend emits a 'hitl_gate' event type on the SSE stream. 

### **11.1 Key Frontend Pages & Components** 

|**Page / Component**|**Purpose**|
|---|---|
|/ (Home)|Trip planning form: destination, dates, travelers, budget input.|
|/plan/[sessionId]|Live streaming plan view with SSE listener, agent status indicators.|
|/plan/[sessionId]/approve|HITL approval page: shows draft plan with Approve / Modify / Cancel<br>actions.|
|/plan/[sessionId]/result|Final plan display: day-by-day itinerary, cost table, map, export buttons.|
|/api/sse (proxy route)|Next.js API route that proxies SSE from FastAPI (avoids CORS issues).|



### **11.2 SSE Streaming Implementation** 

The frontend uses the native **EventSource** API to connect to the SSE endpoint. Each event has a type field: agent_start | agent_token | agent_complete | hitl_gate | plan_complete | error. A Zustand store accumulates tokens and renders them incrementally using Framer Motion for smooth text reveal. 

## **12. Deployment & Infrastructure** 

### **12.1 Kubernetes Architecture** 

|**K8s Resource**|**Description**|**Scaling / Notes**|
|---|---|---|
|api-deployment|FastAPI pods (3 replicas, HPA up to 20)|HPA on CPU + RPS|
|worker-deployment|Celery worker pods (2 replicas, HPA up to 15)|HPA on queue depth|
|redis-statefulset|Redis 7.2 (1 primary + 1 replica)|PersistentVolumeClaim|
|postgres-statefulset|PostgreSQL 16 (managed RDS in prod)|Automated snapshots|
|rabbitmq-statefulset|RabbitMQ 3.13 cluster (3 nodes)|Mirrored queues|
|ingress-nginx|Nginx ingress controller with TLS termination|Let's Encrypt cert|



### **12.2 Monitoring Stack** 

- Prometheus scrapes metrics from FastAPI (/metrics endpoint, prometheus-fastapi-instrumentator). 

- Grafana dashboards: LLM latency by agent, token usage per session, HITL approval rates, budget overrun %, API error rates. 

- Alertmanager sends PagerDuty alerts on: P95 latency > 10 s, error rate > 5%, or worker queue depth > 100. 

- LangSmith provides per-trace LLM observability: cost per run, evaluation scores, latency breakdowns. 

### **12.3 Security Checklist** 

- All LLM API keys and external API credentials stored in HashiCorp Vault — never in env files. 

- JWT-based authentication on all FastAPI endpoints; session tokens expire in 24 h. 

- Rate limiting: 10 planning sessions per user per day (enforced at API gateway via Redis counter). 

- Input sanitisation via Pydantic validators prevents prompt injection via user-supplied destination strings. 

- Trivy scans Docker images for CVEs on every build; critical CVEs block deployment. 

- All data in transit uses TLS 1.3. Data at rest in PostgreSQL uses AES-256 encryption. 

## **Summary — At a Glance** 

|**Dimension**|**Detail**|
|---|---|
|What we built|Budget-aware AI Trip Planner with 6 specialised LangGraph agents|
|LLM Backbone|GPT-4o (primary) + Claude 3.5 Sonnet (secondary)|
|Orchestration|LangGraph StateGraph with conditional edges and parallel node<br>execution|
|RAG|Pinecone vector store, 500K+ travel reviews, cosine similarity retrieval|
|HITL|LangGraph interrupt() at 3 gates; state checkpointed in Redis between<br>pauses|
|Backend|Python 3.12 / FastAPI / Celery / RabbitMQ / PostgreSQL / Redis|
|Frontend|Next.js 15 / TypeScript / TailwindCSS / Zustand / SSE streaming|
|Observability|LangSmith traces + Prometheus/Grafana metrics + Alertmanager|
|Deployment|Docker + Kubernetes (EKS) + Helm + GitHub Actions CI/CD|
|Key Production Patterns|Checkpointing, structured outputs, prompt versioning, parallel agents,<br>graceful degradation|



I **Document prepared by:** AI Engineering Team | **Date:** October 2026 | **Version:** 1.0 | This document is intended as a project blueprint and onboarding reference. 


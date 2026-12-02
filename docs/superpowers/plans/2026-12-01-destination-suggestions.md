# Destination Suggestions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When the user describes the kind of place they want instead of naming one, the agent suggests 4 real places from a web search and the user picks one in the question card.

**Architecture:** The intake model keeps a description in a new `destination_wish` field (destination stays ""). A new module `app/agent/suggest.py` searches Tavily for the wish, has Gemini pick 4 places from the results, drops any whose link isn't a result, and falls back to the model's own knowledge. `understand_request` attaches the places to the destination question as `options`, cached in state by wish; the frontend's QuestionCard shows them as a pick-one list.

**Tech Stack:** FastAPI + LangGraph backend (Python 3.14, uv), Tavily, Gemini/Groq via `ask_llm`; Next.js 16 + React 19 frontend.

**Spec:** `docs/superpowers/specs/2026-12-01-destination-suggestions-design.md`

## Global Constraints

- Never commit or push: the user makes all commits. Every task ends with its changes left uncommitted.
- Suggestions: at most 4 (`SUGGESTIONS = 4`), each from a web search result, with its link; Python keeps a suggestion only when its link is one of the results.
- Fallback when the search fails, is unconfigured, or no suggestion survives: the model suggests from its own knowledge, links blank.
- A destination set in the Trip details panel wins: no suggestions then.
- SerpApi quota is 250 searches a month: the plan's live checks use at most 1 SerpApi search (Task 5).
- Backend commands run from `trip-planner/backend` with `uv run`. pytest is added as a dev dependency (planner's call: the project has no tests yet).
- Code comments and docstrings follow the codebase's style: plain sentences that say why.

## Review Focus

- A description plus a destination in the Trip details panel: the panel's destination is used, no search (Task 3 test `test_trip_details_destination_wins`).
- "Somewhere else" answered with another description: new suggestions for the new wish; a blank answer re-asks with the same suggestions and no new search (Task 3 tests `test_a_new_wish_is_searched`, `test_the_same_wish_is_not_searched_again`).
- A suggestion naming a place the user ruled out (Murree, Nathia Gali): prompt rule only, checked live in Task 5.
- A very long description: the search query is trimmed (Task 2 test `test_a_long_wish_is_trimmed`).
- Chats saved before this change, whose questions have no options: they still load and render (Task 1 test `test_old_questions_load_without_options`).

---

### Task 1: The wish in the intake reading, and options on questions

**Files:**
- Modify: `backend/pyproject.toml` (pytest dev dependency and config)
- Modify: `backend/app/schemas.py` (`PlaceOption`, `PlaceSuggestions`, `Intake.destination_wish`, `Question.options`)
- Modify: `backend/app/agent/prompts.py` (`INTAKE_PROMPT` destination rules)
- Create: `backend/tests/intake_reading.py` (the `reading()` helper, shared by Tasks 1-3; pytest puts `tests/` on the import path)
- Create: `backend/tests/test_destination_wish.py`

**Interfaces:**
- Produces:
  - `PlaceOption(BaseModel)`: `name: str`, `reason: str`, `source_url: str = ""` (field descriptions: the place as commonly spelled, e.g. "Ayubia"; one short line on why it fits this trip; the URL of the search result it comes from, "" if none).
  - `PlaceSuggestions(BaseModel)`: `places: list[PlaceOption]` (output of the suggestion step).
  - `Question.options: list[PlaceOption] = []`.
  - `Intake.destination_wish: str` (description: what the user wants when they describe a place instead of naming one, with places they ruled out; "" when they name or pick a place).

- [ ] **Step 1: Add pytest**

Run: `uv add --dev pytest`, then add to `pyproject.toml`:
```toml
[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
```

- [ ] **Step 2: Write the helper** in `backend/tests/intake_reading.py` **and the tests** in `backend/tests/test_destination_wish.py` (which does `from intake_reading import reading`)

```python
# intake_reading.py
from app.schemas import Intake


def reading(**values) -> Intake:
    """An intake reading of a complete trip except the destination, with values changed."""
    base = dict(
        destination="", destination_unrecognised=False, destination_suggestion="", destination_wish="",
        start_date="2026-12-11", end_date="2026-12-13", travelers=1, origin="Lahore", transport="bus from Lahore",
        journey_hours=0, own_car=False, cars=0, budget=10000, budget_is_estimate=False, spend_less=False,
        preferences="", action="plan", change="new", days_to_change=[], reply="", questions=[], extra_questions=[],
    )
    return Intake(**(base | values))
```

```python
# test_destination_wish.py
from datetime import date

from intake_reading import reading

from app.agent.intake import check_trip
from app.schemas import ChatMessage, TripDetails


def test_a_wish_asks_for_the_destination_not_the_place():
    wish = reading(destination_wish="quiet hill station near Murree; not Murree or Nathia Gali")
    trip, problems = check_trip(wish, TripDetails(), "PKR", date(2026, 12, 1), set(), set(), None, None)
    assert trip is None
    assert wish.destination_wish.startswith("quiet hill station")
    assert "destination" in problems and "place" not in problems


def test_old_questions_load_without_options():
    message = ChatMessage(id="m1", role="agent", text="", questions=[{"field": "destination", "text": "Where?"}])
    assert message.questions[0].options == []
```

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/test_destination_wish.py -v`
Expected: FAIL: `destination_wish` missing on `Intake` (AttributeError) and `options` missing on `Question`.

- [ ] **Step 4: Add the schemas and fields listed under Interfaces** in `backend/app/schemas.py`, `PlaceOption` and `PlaceSuggestions` before `Question`.

- [ ] **Step 5: Add the wish rule to `INTAKE_PROMPT`**, after the destination rule. Exact copy:

```
- destination_wish: when the user describes the kind of place they want instead of naming one ("somewhere near
  Murree, but not Murree", "a quiet beach"), or asks you to suggest somewhere, leave destination "" and sum up what
  they want in a short phrase, with any places they ruled out ("quiet, cheap hill station near Murree; not Murree or
  Nathia Gali"). A named area or region ("Swat", "the Galiyat") is a destination, not a wish. "" once they name or
  pick a place.
```

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run pytest tests/test_destination_wish.py -v`
Expected: 2 passed.

- [ ] **Step 7: Check the model's reading live** (Groq calls only). For each message, call `read_with_model({"messages": [HumanMessage(text)]}, TripDetails(), "PKR", date(2026, 12, 1))` twice from a scratch script in the session scratchpad (not the repo) and print `destination`, `destination_unrecognised` and `destination_wish`.

Expected:

| Message | destination | destination_wish |
|---|---|---|
| "Plan a trip to areas near murree not murree but near it. not nathaia gali too. a Cheap one and i am going alone" | "" | mentions near Murree and rules out Murree and Nathia Gali |
| "Suggest somewhere warm in Pakistan for December" | "" | non-empty |
| "Plan a trip to Murree for 3 days" | "Murree" | "" |
| "Plan a trip to the Galiyat" | contains "Galiyat" | "" |
| "Muree trip next weekend" | "Muree", unrecognised true | "" |

If a row misses on both runs, adjust the prompt rule's wording and re-run.

- [ ] **Step 8: Leave the changes uncommitted** (the user commits).

---

### Task 2: The suggestion step

**Files:**
- Create: `backend/app/agent/suggest.py`
- Modify: `backend/app/agent/prompts.py` (`SUGGEST_PLACES_PROMPT`)
- Modify: `backend/app/agent/common.py` (`STEP_LABELS["suggest_places"] = "Finding places that fit"`)
- Create: `backend/tests/test_suggest.py`

**Interfaces:**
- Consumes: `PlaceOption`, `PlaceSuggestions`, `Intake.destination_wish` (Task 1); `tavily.search(query) -> list[WebResult]`, `tavily.configured()`, `ask_llm`, `announce`, `describe_search_results` (existing).
- Produces:
  - `SUGGESTIONS = 4`, `MAX_WISH_IN_QUERY = 200`
  - `suggestion_query(wish: str, start: date | None) -> str`: `f"{wish[:MAX_WISH_IN_QUERY]}: places to visit"`, plus `f" in {start:%B}"` when `start` is given.
  - `suggest_places(reading: Intake, currency: Currency, start: date | None) -> list[PlaceOption]`: announces `"suggest_places"`, searches once (`tavily.search(suggestion_query(...))`), asks the model (`primary="gemini"`) for places from the results, keeps those whose `source_url` is a result URL, drops repeated names (case-insensitive), caps at `SUGGESTIONS`. Falls back to one call from the model's own knowledge (links set to "") when Tavily isn't configured, the search raises, or nothing survives. Returns `[]` when the model call fails (`PlannerError`).

- [ ] **Step 1: Write the tests** in `backend/tests/test_suggest.py`. Fakes: `monkeypatch` `suggest.tavily.configured`, `suggest.tavily.search`, `suggest.ask_llm` (records each call's request and hands out prepared `PlaceSuggestions` in turn) and `suggest.announce` (no-op). Use `reading()` from `intake_reading` with `destination_wish="quiet hill station near Murree; not Murree or Nathia Gali"`. Results: two `WebResult`s with URLs `https://guide.example/galiyat` and `https://trips.example/murree`.

```python
def test_the_query_has_the_wish_and_month():
    assert suggestion_query("quiet hill station near Murree", date(2026, 12, 11)) == "quiet hill station near Murree: places to visit in December"
    assert suggestion_query("a quiet beach", None) == "a quiet beach: places to visit"

def test_a_long_wish_is_trimmed():
    assert suggestion_query("x" * 500, None) == "x" * 200 + ": places to visit"

def test_keeps_only_places_whose_link_is_a_result(monkeypatch):
    # model returns Ayubia (guide link), Made-up Gali (https://invented.example), Patriata (trips link)
    assert [(p.name, p.source_url) for p in places] == [("Ayubia", "https://guide.example/galiyat"), ("Patriata", "https://trips.example/murree")]

def test_caps_at_four_and_drops_repeats(monkeypatch):
    # model returns 6 places with result links, "Ayubia" and "ayubia" among them
    assert len(places) == 4 and len({p.name.lower() for p in places}) == 4

def test_falls_back_to_the_models_knowledge_when_the_search_fails(monkeypatch):
    # tavily.search raises RuntimeError; the one model call returns Ayubia with a link
    assert [(p.name, p.source_url) for p in places] == [("Ayubia", "")] and len(calls) == 1
    assert "Search results" not in calls[0]

def test_falls_back_when_no_place_has_a_real_link(monkeypatch):
    # first call: only invented links; second (fallback) call: Ayubia
    assert [p.name for p in places] == ["Ayubia"] and len(calls) == 2

def test_without_tavily_it_suggests_from_knowledge(monkeypatch):
    # tavily.configured() is False; search must not be called
    assert [p.source_url for p in places] == [""] and len(calls) == 1

def test_no_suggestions_when_the_model_fails(monkeypatch):
    # ask_llm raises PlannerError("...")
    assert places == []
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_suggest.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.agent.suggest'`.

- [ ] **Step 3: Add `SUGGEST_PLACES_PROMPT`** to `prompts.py`, with `{count}` and `{source}` placeholders (`source` is "the web search results" or "what you know"). Its rules: pick `{count}` places that fit what the traveler wants, the season of their dates, their start city, budget and group; never a place they ruled out; names as commonly spelled; a one-line reason each (why it fits: distance from their start, cost, the season); `source_url` is the URL of the result the place comes from, "" when from what you know.

- [ ] **Step 4: Implement `suggestion_query` and `suggest_places`** in `backend/app/agent/suggest.py` as specified under Interfaces. The request lists the wish, dates, start city and transport, travelers, budget in `currency` and preferences from `reading`, then `"Search results:\n\n" + describe_search_results(results)` (only in the search call). Module docstring: what the step does and why places must come from the results (models make links up).

- [ ] **Step 5: Run the tests to see them pass**

Run: `uv run pytest tests/test_suggest.py -v`
Expected: 8 passed.

- [ ] **Step 6: Leave the changes uncommitted.**

---

### Task 3: Ask with the suggestions, once per wish

**Files:**
- Modify: `backend/app/agent/suggest.py` (`suggestions_for`)
- Modify: `backend/app/agent/intake.py` (`understand_request`, `build_questions`)
- Modify: `backend/app/agent/prompts.py` (`SUGGESTION_QUESTION`)
- Modify: `backend/app/agent/state.py` (`suggested_for: str`, `suggested_places: list[PlaceOption]`)
- Create: `backend/tests/test_suggestion_question.py`

**Interfaces:**
- Consumes: `suggest_places`, `PlaceOption`, `Question.options` (Tasks 1-2).
- Produces:
  - `suggestions_for(reading: Intake, currency: Currency, state: TripState, start: date | None) -> tuple[list[PlaceOption], TripState]`: the wish's key is `reading.destination_wish.strip().lower()`; when it equals `state["suggested_for"]`, returns `state["suggested_places"]` and `{}`; otherwise calls `suggest_places(reading, currency, start)` and returns the places and `{"suggested_for": key, "suggested_places": places}`. `understand_request` passes `start=parse_date(reading.start_date)` (suggest.py must not import intake.py, which imports it).
  - `build_questions(problems, reading, currency, may_add_own_questions, places: list[PlaceOption])` (its one caller passes `[]` when there are none): when `places` is non-empty, the destination question's text is `SUGGESTION_QUESTION` and its `options` are `places`.
  - `SUGGESTION_QUESTION = "Here are a few places that fit what you described. Which one would you like?"`
  - `understand_request` calls `suggestions_for` only when `"destination"` is a problem, the wish is non-empty, and `trip_details.destination` is blank; its state update joins the questions message's return.

- [ ] **Step 1: Write the tests** in `backend/tests/test_suggestion_question.py`. Fakes: `monkeypatch` `intake.read_with_model` (returns `reading(destination_wish=...)` from `intake_reading`), `intake.look_up_journey_time` (returns `{}`), `intake.announce` (no-op), and `suggest.suggest_places` (records the wish, returns `PLACES = [PlaceOption(name="Ayubia", reason="Pine walks", source_url="https://a.example"), PlaceOption(name="Patriata", reason="Chairlift", source_url="https://b.example")]`). Call `intake.understand_request({"messages": [HumanMessage("...")], "trip_details": details, "currency": "PKR", **saved}, {"configurable": {"today": "2026-12-01"}})`.

```python
WISH = "quiet hill station near Murree; not Murree"

def test_a_wish_offers_places(monkeypatch):
    question = destination_question(update)  # from update["messages"][-1].additional_kwargs["questions"]
    assert question["text"] == SUGGESTION_QUESTION
    assert [o["name"] for o in question["options"]] == ["Ayubia", "Patriata"]
    assert update["suggested_for"] == WISH.lower() and searched == [WISH]

def test_the_same_wish_is_not_searched_again(monkeypatch):
    # wish " Quiet hill station near Murree; not Murree " with saved {"suggested_for": WISH.lower(), "suggested_places": PLACES}
    assert searched == [] and [o["name"] for o in destination_question(update)["options"]] == ["Ayubia", "Patriata"]

def test_a_new_wish_is_searched(monkeypatch):
    # wish "a quiet beach" with the same saved suggestions
    assert searched == ["a quiet beach"]

def test_trip_details_destination_wins(monkeypatch):
    # details TripDetails(destination="Ayubia"), wish WISH
    assert searched == [] and update["trip"].destination == "Ayubia"

def test_no_wish_asks_plainly(monkeypatch):
    # wish ""
    assert searched == [] and destination_question(update)["options"] == []
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_suggestion_question.py -v`
Expected: FAIL: `suggest.suggestions_for` / `SUGGESTION_QUESTION` don't exist, and the destination question has no options.

- [ ] **Step 3: Implement** `suggestions_for`, `SUGGESTION_QUESTION`, the `build_questions` parameter, the state fields and the `understand_request` call, as specified under Interfaces.

- [ ] **Step 4: Run every backend test**

Run: `uv run pytest -v`
Expected: 15 passed.

- [ ] **Step 5: Leave the changes uncommitted.**

---

### Task 4: The pick-one list in the question card

**Files:**
- Modify: `frontend/src/lib/types.ts` (`PlaceOption`, `Question.options`)
- Modify: `frontend/src/components/QuestionCard.tsx`

**Interfaces:**
- Consumes: questions from the API with `options: {name, reason, source_url}[]` (always present: the backend fills `[]`).
- Produces: `export type PlaceOption = { name: string; reason: string; source_url: string }`; `Question = { field: string; text: string; options: PlaceOption[] }`.

- [ ] **Step 1: Update the types** in `types.ts` as under Interfaces.

- [ ] **Step 2: Render options in `QuestionCard`.** A question with options shows, under its label, a radiogroup: one radio per option (name in medium weight, the reason in muted text, and `<SourceLink url={source_url} />` only when `source_url` is set), then a last radio "Somewhere else" that, when picked, shows a text input (focused) for the user's own place. No radio is picked at first (a blank answer is allowed, as for other questions). The answer sent for the field is the picked option's name, or the typed text when "Somewhere else" is picked. Reuse the look of `Choices` in `OutlineCard.tsx` (bordered rows, accent border and soft accent background when picked). Questions without options keep their text box; the folded, answered view is unchanged.

- [ ] **Step 3: Type-check and lint**

Run (from `frontend/`): `npx tsc --noEmit && npm run lint`
Expected: no errors.

- [ ] **Step 4: Leave the changes uncommitted.**

---

### Task 5: Live check of the whole flow

**Files:** none in the repo (a scratch script in the session scratchpad).

- [ ] **Step 1: Run the real graph in memory** (`build_graph(InMemorySaver())`, `stream_mode=["custom", "updates"]`, `today` 2026-12-01, currency PKR) with the message from the spec: "Plan a trip to areas near murree not murree but near it. not nathaia gali too. a Cheap one and i am going alone". Uses Tavily, Groq, Gemini and at most 1 SerpApi search.

Expected: a questions message whose destination question has `SUGGESTION_QUESTION` as text and 1-4 options, none named Murree or Nathia Gali, each with a `source_url` from the search (or all "" if the fallback ran: say so in the report); no "Did you mean" question.

- [ ] **Step 2: Answer with the first option's name** for `destination`, "11 Dec to 13 Dec" for dates, "not sure" for the budget, "Lahore by bus" for getting there (answer every field the card asks), and resume until the outline.

Expected: the outline's `trip.destination` is the picked place.

- [ ] **Step 3: Report** the suggested places with their links and reasons, and the outline's destination, to the user, who checks the card in the running app (restart the backend if it isn't on `--reload`).

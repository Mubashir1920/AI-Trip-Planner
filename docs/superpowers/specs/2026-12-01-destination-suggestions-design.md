# Destination suggestions: design

## Intent

When the user describes the kind of place they want instead of naming one ("areas near Murree, not Murree,
not Nathia Gali, a cheap one, going alone"), the agent suggests real places that fit and lets the user pick.
Today the intake model copies the description as the destination, the place check flags it as unknown, and
the agent asks "Did you mean Murree?", which is the place the user ruled out.

## Goals

- Tell a description from a place name, and keep the description as the user's wish.
- Suggest 4 places that fit the wish, the dates (season), budget, start city, who's going and anything ruled out.
- Each suggestion comes from a web search, with a one-line reason and the link it comes from.
- The user picks one in the question card, or types their own place.

## Non-goals

- Suggesting alternatives when the user has named a place.
- Photos, maps or prices in the suggestions (the research step looks up prices once a place is picked).

## Anti-goals

- Suggesting a place the user ruled out, or one the model made up.
- Asking "Did you mean X?" about a description.

## Approaches considered

1. The model's own knowledge, in a separate step: fast, no search quota, but its knowledge of which places
   are worth visiting (and open) goes out of date.
2. **A web search first (Tavily), the model picks from the results (chosen).** Current, and each place links to
   a source, like the rest of the app's facts. Costs a few seconds and one Tavily search per wish.
3. The intake model suggests in the same call: no extra call, but that call runs on Groq, whose per-minute
   token limit is tight, and it guessed values the user hadn't given in testing.

The user chose 2, with two guards:

- **Only places from the search.** Python keeps a suggestion only when its link is one of the search results
  (models make links up). The model's own knowledge only judges fit.
- **A fallback.** When the search fails or nothing survives the check, the model suggests from its own
  knowledge, without links, so the user still gets choices.

## Design

- **Intake** (`Intake` schema, `INTAKE_PROMPT`): a new `destination_wish` field holds what the user wants when
  they describe a place instead of naming one ("quiet, cheap hill station near Murree; not Murree or Nathia
  Gali"). `destination` stays "" then, and `destination_unrecognised` stays false, so the place check doesn't
  fire. A user asking the agent to suggest somewhere counts as a wish.
- **Suggestion step** (in `understand_request`, only when the destination is missing and there's a wish):
  one Tavily search built from the wish and the month of travel; Gemini picks 4 places from the results that
  fit the trip, each with a one-line reason and the result link it used. Python drops suggestions whose link
  isn't a result. The fallback above applies when none are left.
- **Repeats:** suggestions are kept in state by the wish they answer, so the same wish isn't searched twice.
- **Question:** the destination question carries the suggestions as options (`Question.options`: name,
  reason, link). The card shows them as a pick-one list with a "Somewhere else" text box, with the other
  missing details asked in the same card. The answer is the picked place's name, or the typed text, so the
  intake model reads it like any typed answer.
- **Trip details panel:** a destination set there still wins; no suggestions then.

## Left to the builder

- The exact prompt wording, and the search query built from the wish.
- How the options look in the card, within the app's existing style.
- Which provider is the fallback for the suggestion call (the codebase pattern: primary plus fallback).

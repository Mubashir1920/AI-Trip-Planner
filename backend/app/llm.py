"""Chat models for every provider the app uses. Callers choose a provider by name."""

from functools import lru_cache
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from pydantic import BaseModel

from app.config import get_settings

Provider = Literal["groq", "gemini"]
PROVIDERS: tuple[Provider, ...] = ("groq", "gemini")

# Fail fast instead of hanging: a slow or overloaded provider hands over to the fallback.
# Gemini usually answers in 5-8 s but sometimes stalls for a minute, so it gets a shorter limit;
# Groq writes the long day-by-day output, which can take longer on long trips.
TIMEOUT_SECONDS: dict[Provider, int] = {"groq": 60, "gemini": 25}
MAX_RETRIES = 1


@lru_cache
def get_llm(provider: Provider) -> BaseChatModel:
    """Return the (cached) chat model for a provider, e.g. get_llm("gemini")."""
    settings = get_settings()

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            timeout=TIMEOUT_SECONDS["groq"],
            max_retries=MAX_RETRIES,
        )

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.google_api_key,
            timeout=TIMEOUT_SECONDS["gemini"],
            max_retries=MAX_RETRIES,
        )

    raise ValueError(f"Unknown LLM provider: {provider}")


def structured_llm(schema: type[BaseModel], primary: Provider, fallback: Provider) -> Runnable:
    """A model that returns `schema` objects; if `primary` fails, the same input goes to `fallback`."""

    def with_schema(provider: Provider) -> Runnable:
        llm = get_llm(provider)
        if provider == "groq":
            # Strict JSON-schema mode: Groq can only generate output that matches the schema.
            # (Its default tool-calling mode lets the model invent invalid values, which then fail.)
            return llm.with_structured_output(schema, method="json_schema", strict=True)
        return llm.with_structured_output(schema)

    return with_schema(primary).with_fallbacks([with_schema(fallback)])


def providers_configured() -> dict[Provider, bool]:
    """Which providers have an API key set (does not call the APIs)."""
    settings = get_settings()
    keys = {"groq": settings.groq_api_key, "gemini": settings.google_api_key}
    return {provider: bool(keys[provider]) for provider in PROVIDERS}

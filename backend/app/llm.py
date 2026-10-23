"""Chat models for every provider the app uses. Callers choose a provider by name."""

from functools import lru_cache
from typing import Literal

from langchain_core.language_models import BaseChatModel

from app.config import get_settings

Provider = Literal["groq", "gemini"]
PROVIDERS: tuple[Provider, ...] = ("groq", "gemini")


@lru_cache
def get_llm(provider: Provider) -> BaseChatModel:
    """Return the (cached) chat model for a provider, e.g. get_llm("gemini")."""
    settings = get_settings()

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key)

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.gemini_model, google_api_key=settings.google_api_key
        )

    raise ValueError(f"Unknown LLM provider: {provider}")


def providers_configured() -> dict[Provider, bool]:
    """Which providers have an API key set (does not call the APIs)."""
    settings = get_settings()
    keys = {"groq": settings.groq_api_key, "gemini": settings.google_api_key}
    return {provider: bool(keys[provider]) for provider in PROVIDERS}

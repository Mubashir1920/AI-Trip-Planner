"""App settings, loaded once from environment variables / backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env, found relative to this file so it loads no matter where the server is started from.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    # Each field is filled from the env var of the same name (case-insensitive),
    # e.g. groq_api_key <- GROQ_API_KEY, from the OS environment or ENV_FILE.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # Both providers are available at once; each graph node picks the one it needs.
    groq_model: str = "openai/gpt-oss-120b"
    gemini_model: str = "gemini-3.5-flash-lite"

    # API keys — passed explicitly to the chat models in llm.py.
    groq_api_key: str = ""
    google_api_key: str = ""
    # Web research (Tavily). Optional: without it, plans use the models' own estimates.
    tavily_api_key: str = ""
    # Live hotel and flight prices (SerpApi: Google Hotels, Google Flights). Optional: without it,
    # the stay is an estimate and flights aren't shown.
    serp_api_key: str = ""

    # Supabase Postgres connection string; conversations are saved there. Empty = kept in memory.
    database_url: str = ""

    # Frontend origins allowed to call this API from the browser (CORS).
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()

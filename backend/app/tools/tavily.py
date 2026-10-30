"""Web search with Tavily. Optional: without TAVILY_API_KEY, configured() is False and the agent
plans from the models' own knowledge."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from tavily import TavilyClient

from app.config import get_settings
from app.schemas import WebResult

# Research runs while the user waits, so searches are quick ones.
TIMEOUT_SECONDS = 15
MAX_RESULTS = 5
MAX_CONTENT = 600  # characters of each result's text passed on to the model


def configured() -> bool:
    return bool(get_settings().tavily_api_key)


@lru_cache
def client() -> TavilyClient:
    return TavilyClient(api_key=get_settings().tavily_api_key)


def search(query: str, recent: bool = False) -> list[WebResult]:
    """The top results for a query; `recent` keeps only pages from the past month (for news like
    road closures, which go stale). Raises on network or API errors."""
    response = client().search(
        query,
        search_depth="basic",
        max_results=MAX_RESULTS,
        time_range="month" if recent else None,
        timeout=TIMEOUT_SECONDS,
    )
    return [
        WebResult(title=result["title"], url=result["url"], content=result["content"][:MAX_CONTENT])
        for result in response["results"]
    ]


def search_all(queries: list[tuple[str, bool]]) -> list[WebResult]:
    """Runs the searches (query, recent) at the same time. A search that fails is skipped; the
    same page found by two searches is kept once."""
    # Start every search at once, then wait for them all.
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        pending_searches = [pool.submit(search, query, recent) for query, recent in queries]

    # Collect the results by URL, so a page found twice is kept once.
    results_by_url: dict[str, WebResult] = {}
    for pending in pending_searches:
        try:
            for result in pending.result():
                results_by_url.setdefault(result.url, result)
        except Exception:
            continue  # this search failed; the others still count
    return list(results_by_url.values())

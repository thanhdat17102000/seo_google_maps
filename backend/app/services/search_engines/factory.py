"""Search engine factory."""

from __future__ import annotations

from app.services.phien_utils import ALLOWED_SEARCH_ENGINES
from app.services.search_engines.duckduckgo import DuckDuckGoSearchEngine
from app.services.search_engines.google import GoogleSearchEngine
from app.services.search_engines.yahoo import YahooSearchEngine

_ENGINES = {
    "google": GoogleSearchEngine(),
    "yahoo": YahooSearchEngine(),
    "duckduckgo": DuckDuckGoSearchEngine(),
}


def get_search_engine(name: str) -> GoogleSearchEngine | YahooSearchEngine | DuckDuckGoSearchEngine:
    key = (name or "google").strip().lower()
    if key not in ALLOWED_SEARCH_ENGINES:
        key = "google"
    return _ENGINES[key]

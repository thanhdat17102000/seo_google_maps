"""Helpers for Traffic Phiên — keywords, engines, task matrix."""

from __future__ import annotations

import json
from typing import Any, Optional

from app.services.serp_parser import normalize_domain

DEFAULT_SEARCH_ENGINES = ("google", "yahoo", "duckduckgo")
ALLOWED_SEARCH_ENGINES = frozenset(DEFAULT_SEARCH_ENGINES)


def parse_keywords(raw: str | None, *, fallback: str = "") -> list[str]:
    if not raw or not str(raw).strip():
        text = fallback.strip()
        return [text] if text else []
    text = str(raw).strip()
    if text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [str(k).strip() for k in data if str(k).strip()]
        except json.JSONDecodeError:
            pass
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines:
        return lines
    return [text]


def parse_search_engines(raw: str | None) -> list[str]:
    if not raw or not str(raw).strip():
        return ["google"]
    text = str(raw).strip()
    if text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                engines = [str(e).strip().lower() for e in data if str(e).strip()]
                return [e for e in engines if e in ALLOWED_SEARCH_ENGINES] or ["google"]
        except json.JSONDecodeError:
            pass
    single = text.lower()
    return [single] if single in ALLOWED_SEARCH_ENGINES else ["google"]


def serialize_keywords(keywords: list[str]) -> str:
    return json.dumps(keywords, ensure_ascii=False)


def serialize_search_engines(engines: list[str]) -> str:
    clean = [e for e in engines if e in ALLOWED_SEARCH_ENGINES]
    return json.dumps(clean or ["google"], ensure_ascii=False)


def build_browser_tasks(keywords: list[str], engines: list[str]) -> list[tuple[str, str]]:
    if not keywords:
        return []
    if not engines:
        engines = ["google"]
    return [(kw, eng) for kw in keywords for eng in engines]


def chunk_keywords_for_phien(
    keywords: list[str],
    *,
    max_per_phien: int,
    phien_index: int,
) -> list[str]:
    """Return keyword slice for phiên at phien_index (0-based). max_per_phien=0 → all keywords."""
    if not keywords:
        return []
    if max_per_phien <= 0:
        return list(keywords)
    start = phien_index * max_per_phien
    if start >= len(keywords):
        return []
    return keywords[start : start + max_per_phien]


def campaign_keywords_list(campaign: Any) -> list[str]:
    keywords_field = getattr(campaign, "keywords", None)
    if keywords_field:
        parsed = parse_keywords(keywords_field)
        if parsed:
            return parsed
    return parse_keywords(getattr(campaign, "keyword", "") or "")


def campaign_engines_list(campaign: Any) -> list[str]:
    return parse_search_engines(getattr(campaign, "search_engines", None))


def brand_slug_from_target(target_website: str) -> str:
    """mota.com.vn → mota, tomia.vn → tomia."""
    return normalize_domain(target_website).split(".")[0]


def build_fallback_keyword(keyword: str, target_website: str) -> Optional[str]:
    """Append brand slug when primary keyword misses SERP (e.g. kw + mota)."""
    brand = brand_slug_from_target(target_website)
    if not brand or len(brand) < 2:
        return None
    kw = keyword.strip()
    if not kw:
        return None
    if brand.lower() in kw.lower():
        return None
    return f"{kw} {brand}"

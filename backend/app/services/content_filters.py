"""Skip auto-generated listicle / directory pages (e.g. Top 20 trường mầm non...)."""

from __future__ import annotations

import re

# Title: "Top 4 trường mầm non...", "Top 20 trường mầm non gần ..."
_LISTICLE_TITLE_RE = re.compile(r"^top\s+\d+\b", re.IGNORECASE)

# URL slug: /top-20-truong-mam-non-..., ?top-14-...
_LISTICLE_URL_RE = re.compile(r"(?:^|[/?#_-])top-?\d+(?:[_-]|/|$)", re.IGNORECASE)


def is_skipped_listicle(*, title: str = "", url: str = "") -> bool:
    """Return True for SEO listicle pages that should not be clicked or browsed."""
    cleaned_title = (title or "").strip()
    if cleaned_title and _LISTICLE_TITLE_RE.match(cleaned_title):
        return True
    cleaned_url = (url or "").strip()
    if cleaned_url and _LISTICLE_URL_RE.search(cleaned_url):
        return True
    return False

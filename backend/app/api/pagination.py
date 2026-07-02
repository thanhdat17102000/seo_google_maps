"""Shared pagination helpers for list API endpoints."""

from __future__ import annotations

from typing import Any, TypeVar

T = TypeVar("T")


def clamp_page_size(page_size: int, *, max_size: int = 100) -> int:
    return max(1, min(page_size, max_size))


def page_to_offset(page: int, page_size: int) -> int:
    return max(0, (max(1, page) - 1) * page_size)


def paginated(
    items: list[Any],
    *,
    total: int,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }

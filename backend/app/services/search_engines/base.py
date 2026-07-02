"""Search engine protocol for traffic bot."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol


@dataclass
class SearchEngineContext:
    page: Any
    trace: Callable[..., None]
    log_action: Callable[..., None]
    human: Any
    is_cancelled: Callable[[], bool]
    short_error: Callable[[Exception], str]


class SearchEngineProvider(Protocol):
    name: str

    def home_url(self) -> str: ...

    def open_home(self, ctx: SearchEngineContext) -> tuple[bool, Optional[str]]: ...

    def perform_search(self, ctx: SearchEngineContext, *, keyword: str) -> tuple[bool, Optional[str]]: ...

    def dismiss_interstitials(self, ctx: SearchEngineContext) -> None: ...

    def is_captcha_page(self, ctx: SearchEngineContext) -> bool: ...

    def parse_organic_js(self) -> str: ...

    def go_next_serp_page(self, ctx: SearchEngineContext) -> bool: ...

    def get_search_box(self, page: Any) -> Any: ...

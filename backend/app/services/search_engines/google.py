"""Google search engine provider."""

from __future__ import annotations

import random
from typing import Any, Optional

from app.config import settings
from app.services.cloak_human import get_search_box, human_click_element, human_pause, human_type_text
from app.services.search_engines.base import SearchEngineContext
from app.services.serp_parser import (
    CAPTCHA_MARKERS,
    CHROME_PROMO_MARKERS,
    CONSENT_SELECTORS,
    FIND_CHROME_PROMO_DISMISS_JS,
    PARSE_ORGANIC_JS,
)
from app.services.cloak_human import human_click_selector


class GoogleSearchEngine:
    name = "google"

    def home_url(self) -> str:
        google_url = settings.seo.google_url.rstrip("/")
        if not google_url.endswith("google.com"):
            google_url = "https://www.google.com"
        hl = settings.traffic_bot.geo_hl
        gl = settings.traffic_bot.geo_gl
        return f"{google_url}/?hl={hl}&gl={gl}"

    def get_search_box(self, page: Any) -> Any:
        return get_search_box(page)

    def parse_organic_js(self) -> str:
        return PARSE_ORGANIC_JS

    def is_captcha_page(self, ctx: SearchEngineContext) -> bool:
        url = (ctx.page.url or "").lower()
        try:
            body = ctx.page.evaluate("document.body ? document.body.innerText.slice(0, 2000) : ''") or ""
        except Exception:
            body = ""
        combined = f"{url} {str(body).lower()}"
        return any(marker in combined for marker in CAPTCHA_MARKERS)

    def _is_chrome_promo_visible(self, ctx: SearchEngineContext) -> bool:
        try:
            body = ctx.page.evaluate("document.body ? document.body.innerText.slice(0, 4000) : ''") or ""
        except Exception:
            body = ""
        combined = str(body).lower()
        return any(marker in combined for marker in CHROME_PROMO_MARKERS)

    def _handle_consent(self, ctx: SearchEngineContext) -> bool:
        for selector in CONSENT_SELECTORS:
            if human_click_selector(ctx.page, selector):
                human_pause(1.5, 2.5)
                ctx.trace("consent_clicked", selector=selector)
                ctx.log_action(action_type="click", metadata={"target": "consent_button", "selector": selector})
                return True
        ctx.trace("consent_skipped", reason="no_button_found")
        return False

    def _handle_chrome_promo(self, ctx: SearchEngineContext) -> bool:
        if not self._is_chrome_promo_visible(ctx):
            return False
        try:
            raw = ctx.page.evaluate(FIND_CHROME_PROMO_DISMISS_JS)
        except Exception as exc:
            ctx.trace("chrome_promo_error", error=str(exc)[:200])
            return False
        if not isinstance(raw, dict) or not raw.get("found"):
            ctx.trace("chrome_promo_visible", dismissed=False, reason="dismiss_button_not_found")
            return False
        x, y = int(raw.get("x", 0)), int(raw.get("y", 0))
        if x <= 0 or y <= 0:
            return False
        ctx.page.mouse.move(x, y)
        human_pause(0.08, 0.2)
        ctx.page.mouse.click(x, y)
        human_pause(0.8, 1.4)
        ctx.trace("chrome_promo_dismissed", button_text=raw.get("text", ""))
        ctx.log_action(action_type="click", metadata={"target": "chrome_promo_dismiss", "text": raw.get("text", "")})
        return True

    def dismiss_interstitials(self, ctx: SearchEngineContext) -> None:
        if self._handle_consent(ctx):
            human_pause(0.3, 0.6)
        self._handle_chrome_promo(ctx)

    def open_home(self, ctx: SearchEngineContext) -> tuple[bool, Optional[str]]:
        url = self.home_url()
        ctx.trace("step1_navigate_home", url=url, engine=self.name)
        try:
            ctx.page.goto(url, timeout=45000, wait_until="domcontentloaded")
        except Exception as exc:
            return False, ctx.short_error(exc)
        human_pause(0.6, 1.2)
        ctx.trace("step2_home_loaded", page_url=ctx.page.url, title=ctx.page.title(), engine=self.name)
        self.dismiss_interstitials(ctx)
        ctx.log_action(action_type="navigate", metadata={"url": ctx.page.url, "step": "search_home", "engine": self.name})
        if ctx.human and random.random() < 0.5:
            ctx.human.explore_page(intensity="light", max_actions=random.randint(1, 2), safe=True)
        return True, None

    def perform_search(self, ctx: SearchEngineContext, *, keyword: str) -> tuple[bool, Optional[str]]:
        if self.is_captcha_page(ctx):
            return False, "CAPTCHA trên homepage"

        ctx.trace("step3_consent", engine=self.name)
        self.dismiss_interstitials(ctx)
        human_pause(0.25, 0.55)

        if self.is_captcha_page(ctx):
            return False, "CAPTCHA sau consent"

        search_box = self.get_search_box(ctx.page)
        if not search_box:
            if self._is_chrome_promo_visible(ctx):
                return False, "Popup Chrome đang chặn trang Google"
            return False, "Không tìm thấy ô search Google"

        ctx.trace("step4_click_search_box", engine=self.name)
        if not human_click_element(ctx.page, search_box):
            return False, "Không click được ô search"
        ctx.log_action(action_type="click", metadata={"target": "search_box", "engine": self.name})
        human_pause(0.1, 0.25)

        ctx.trace("step5_type_keyword", keyword=keyword, engine=self.name)
        human_type_text(ctx.page, keyword)
        ctx.log_action(action_type="type", metadata={"text": keyword, "engine": self.name})
        human_pause(0.08, 0.2)

        ctx.trace("step6_press_enter", engine=self.name)
        ctx.page.keyboard.press("Enter")
        human_pause(1.0, 1.6)
        try:
            ctx.page.wait_for_load_state("domcontentloaded", timeout=20000)
        except Exception:
            pass

        ctx.trace("step6_serp_loaded", page_url=ctx.page.url, title=ctx.page.title(), engine=self.name)
        self.dismiss_interstitials(ctx)
        ctx.log_action(action_type="search_submit", metadata={"keyword": keyword, "url": ctx.page.url, "engine": self.name})
        return True, None

    def go_next_serp_page(self, ctx: SearchEngineContext) -> bool:
        next_button = ctx.page.query_selector(
            "a#pnnext, a[aria-label='Next'], a[aria-label='Trang tiếp theo']"
        )
        if next_button and human_click_element(ctx.page, next_button):
            human_pause(0.4, 0.75)
            return True
        return False

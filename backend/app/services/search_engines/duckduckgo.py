"""DuckDuckGo search engine provider."""

from __future__ import annotations

from typing import Any, Optional

from app.services.cloak_human import human_click_element, human_pause, human_type_text
from app.services.search_engines.base import SearchEngineContext

DDG_HOME = "https://duckduckgo.com/"
DDG_PARSE_ORGANIC_JS = """
(() => {
  const results = [];
  const containers = document.querySelectorAll('article[data-testid="result"], li[data-layout="organic"], .result');
  containers.forEach((node) => {
    const link = node.querySelector('a[href^="http"]');
    if (!link) return;
    const href = link.href || '';
    if (!href || href.includes('duckduckgo.com')) return;
    const rect = link.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    results.push({
      index: results.length + 1,
      url: href,
      title: (link.innerText || '').slice(0, 120),
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
      width: rect.width,
      height: rect.height,
    });
  });
  return results;
})()
"""


class DuckDuckGoSearchEngine:
    name = "duckduckgo"

    def home_url(self) -> str:
        return DDG_HOME

    def get_search_box(self, page: Any) -> Any:
        return page.query_selector('input[name="q"], #searchbox_input, input[type="search"]')

    def parse_organic_js(self) -> str:
        return DDG_PARSE_ORGANIC_JS

    def is_captcha_page(self, ctx: SearchEngineContext) -> bool:
        url = (ctx.page.url or "").lower()
        return "captcha" in url or "/anomaly" in url

    def dismiss_interstitials(self, ctx: SearchEngineContext) -> None:
        return

    def open_home(self, ctx: SearchEngineContext) -> tuple[bool, Optional[str]]:
        ctx.trace("step1_navigate_home", url=self.home_url(), engine=self.name)
        try:
            ctx.page.goto(self.home_url(), timeout=45000, wait_until="domcontentloaded")
        except Exception as exc:
            return False, ctx.short_error(exc)
        human_pause(0.5, 1.0)
        ctx.trace("step2_home_loaded", page_url=ctx.page.url, engine=self.name)
        return True, None

    def perform_search(self, ctx: SearchEngineContext, *, keyword: str) -> tuple[bool, Optional[str]]:
        search_box = self.get_search_box(ctx.page)
        if not search_box:
            return False, "Không tìm thấy ô search DuckDuckGo"
        if not human_click_element(ctx.page, search_box):
            return False, "Không click được ô search DuckDuckGo"
        human_type_text(ctx.page, keyword)
        human_pause(0.1, 0.2)
        ctx.page.keyboard.press("Enter")
        human_pause(1.0, 1.5)
        try:
            ctx.page.wait_for_load_state("domcontentloaded", timeout=20000)
        except Exception:
            pass
        ctx.trace("step6_serp_loaded", page_url=ctx.page.url, engine=self.name)
        return True, None

    def go_next_serp_page(self, ctx: SearchEngineContext) -> bool:
        next_link = ctx.page.query_selector('a.result--more__btn, a[rel="next"], .pagination a[href*="s="]')
        if next_link and human_click_element(ctx.page, next_link):
            human_pause(0.5, 1.0)
            return True
        return False

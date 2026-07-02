"""Yahoo search engine provider."""

from __future__ import annotations

from typing import Any, Optional

from app.services.cloak_human import human_click_element, human_pause, human_type_text
from app.services.search_engines.base import SearchEngineContext

YAHOO_HOME = "https://search.yahoo.com/"
YAHOO_PARSE_ORGANIC_JS = """
(() => {
  const results = [];
  const containers = document.querySelectorAll('.algo, .dd.algo, li[data-bm]');
  containers.forEach((node) => {
    const link = node.querySelector('a[href^="http"]');
    if (!link) return;
    const href = link.href || '';
    if (!href || href.includes('yahoo.com/search') || href.includes('r.search.yahoo.com')) return;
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


class YahooSearchEngine:
    name = "yahoo"

    def home_url(self) -> str:
        return YAHOO_HOME

    def get_search_box(self, page: Any) -> Any:
        return page.query_selector('input[name="p"], input[type="search"], #yschsp')

    def parse_organic_js(self) -> str:
        return YAHOO_PARSE_ORGANIC_JS

    def is_captcha_page(self, ctx: SearchEngineContext) -> bool:
        url = (ctx.page.url or "").lower()
        return "captcha" in url or "blocked" in url

    def dismiss_interstitials(self, ctx: SearchEngineContext) -> None:
        for selector in ('button[name="agree"]', 'button.accept-all', '#consent-page button'):
            el = ctx.page.query_selector(selector)
            if el and human_click_element(ctx.page, el):
                human_pause(0.5, 1.0)
                return

    def open_home(self, ctx: SearchEngineContext) -> tuple[bool, Optional[str]]:
        ctx.trace("step1_navigate_home", url=self.home_url(), engine=self.name)
        try:
            ctx.page.goto(self.home_url(), timeout=45000, wait_until="domcontentloaded")
        except Exception as exc:
            return False, ctx.short_error(exc)
        human_pause(0.5, 1.0)
        self.dismiss_interstitials(ctx)
        ctx.trace("step2_home_loaded", page_url=ctx.page.url, engine=self.name)
        return True, None

    def perform_search(self, ctx: SearchEngineContext, *, keyword: str) -> tuple[bool, Optional[str]]:
        search_box = self.get_search_box(ctx.page)
        if not search_box:
            return False, "Không tìm thấy ô search Yahoo"
        if not human_click_element(ctx.page, search_box):
            return False, "Không click được ô search Yahoo"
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
        next_link = ctx.page.query_selector('a.next, a[aria-label="Next page"], .pagination a[href*="b="]')
        if next_link and human_click_element(ctx.page, next_link):
            human_pause(0.5, 1.0)
            return True
        return False

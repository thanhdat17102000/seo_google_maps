"""Google SERP parsing and rank detection."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlparse

from app.services.cdp_client import CdpClient
from app.services.content_filters import is_skipped_listicle

CAPTCHA_MARKERS = (
    "unusual traffic",
    "/sorry/",
    "recaptcha",
    "captcha",
    "detected unusual",
)

CONSENT_SELECTORS = [
    'button[id="L2AGLb"]',
    'button[aria-label*="Accept"]',
    'button[aria-label*="Đồng ý"]',
    'form[action*="consent"] button',
]

# Google shows this when the browser is not recognized as installed Chrome (e.g. CloakBrowser).
FIND_CHROME_PROMO_DISMISS_JS = """
(() => {
  const markers = [
    'không dùng chrome',
    "don't use chrome",
    'not use chrome',
    'no usar chrome',
  ];
  const nodes = Array.from(document.querySelectorAll(
    'button, a, [role="button"], div[role="button"], span[role="button"]'
  ));
  for (const el of nodes) {
    const text = (el.innerText || el.textContent || '').trim().toLowerCase();
    if (!text) continue;
    if (!markers.some((m) => text.includes(m))) continue;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) {
      return {
        found: true,
        text: text.slice(0, 120),
        x: r.left + r.width / 2,
        y: r.top + r.height / 2,
        w: r.width,
        h: r.height,
      };
    }
  }
  return { found: false };
})()
"""

CHROME_PROMO_MARKERS = (
    "hãy chọn chrome",
    "choose chrome",
    "tải chrome xuống",
    "download chrome",
)


@dataclass
class SerpResult:
    rank: Optional[int]
    serp_page: int
    result_url: Optional[str]
    link_index: Optional[int]
    all_results: list[dict[str, Any]]


def normalize_domain(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("http"):
        value = urlparse(value).netloc
    value = value.removeprefix("www.")
    return value


def domain_matches(url: str, target_domain: str) -> bool:
    try:
        host = urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:
        return False
    target = normalize_domain(target_domain)
    return host == target or host.endswith("." + target)


def href_matches_target(href: str, target_website: str, *, result_url: str = "") -> bool:
    """Match organic href including Google /url?q= redirect wrappers."""
    if not href:
        return False
    lower = href.lower()
    target = normalize_domain(target_website)
    if domain_matches(href, target):
        return True
    if target in lower:
        return True
    if result_url and result_url.lower() in lower:
        return True
    return False


def find_target_rank_in_pages(
    *,
    pages: list[list[dict[str, Any]]],
    target_website: str,
) -> tuple[Optional[int], Optional[int], Optional[str], Optional[dict[str, Any]]]:
    """Return global rank, SERP page, result URL, and matching link item."""
    cumulative_rank = 0
    for page_num, page_results in enumerate(pages, start=1):
        for item in page_results:
            cumulative_rank += 1
            url = item.get("url", "")
            if not domain_matches(url, target_website):
                continue
            if is_skipped_listicle(title=str(item.get("title", "")), url=url):
                continue
            return cumulative_rank, page_num, url, item
    return None, None, None, None


PARSE_ORGANIC_JS = """
(() => {
  const results = [];
  const seen = new Set();
  const containers = document.querySelectorAll(
    '#search .g, #rso .MjjYud, div[data-sokoban-container] .g, .Gx5Zad, .hlcw0c'
  );
  containers.forEach((node, idx) => {
    if (node.closest('#tads, #bottomads, .commercial-unit')) return;
    const link = node.querySelector('a[href^="http"]:not([href*="google.com/search"])');
    if (!link) return;
    const href = link.href;
    if (!href || seen.has(href)) return;
    seen.add(href);
    const rect = link.getBoundingClientRect();
    results.push({
      index: results.length + 1,
      url: href,
      title: (link.innerText || '').slice(0, 120),
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
      width: rect.width,
      height: rect.height,
      domIndex: idx
    });
  });
  return results;
})()
"""


class SerpParser:
    def __init__(self, cdp: CdpClient) -> None:
        self.cdp = cdp

    async def is_captcha_page(self) -> bool:
        url = (await self.cdp.get_current_url()).lower()
        body_text = str(await self.cdp.evaluate("document.body ? document.body.innerText.slice(0, 2000) : ''")).lower()
        combined = url + " " + body_text
        return any(marker in combined for marker in CAPTCHA_MARKERS)

    async def handle_consent(self) -> bool:
        for selector in CONSENT_SELECTORS:
            js = f"""
            (() => {{
              const el = document.querySelector({json.dumps(selector)});
              if (!el) return null;
              const r = el.getBoundingClientRect();
              return {{x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height}};
            }})()
            """
            box = await self.cdp.evaluate(js)
            if box:
                return True  # caller will click
        return False

    async def get_consent_button(self) -> Optional[dict[str, float]]:
        for selector in CONSENT_SELECTORS:
            js = f"""
            (() => {{
              const el = document.querySelector({json.dumps(selector)});
              if (!el) return null;
              const r = el.getBoundingClientRect();
              return {{x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height}};
            }})()
            """
            box = await self.cdp.evaluate(js)
            if box and box.get("w", 0) > 0:
                return box
        return None

    async def get_search_box(self) -> Optional[dict[str, float]]:
        js = """
        (() => {
          const el = document.querySelector('textarea[name="q"], input[name="q"]');
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return {x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height};
        })()
        """
        return await self.cdp.evaluate(js)

    async def parse_organic_results(self) -> list[dict[str, Any]]:
        raw = await self.cdp.evaluate(PARSE_ORGANIC_JS)
        return raw if isinstance(raw, list) else []

    async def find_rank(self, target_website: str, serp_page: int = 1) -> SerpResult:
        results = await self.parse_organic_results()
        target = normalize_domain(target_website)
        found_url = None
        found_rank = None
        found_index = None
        for item in results:
            url = item.get("url", "")
            if not domain_matches(url, target):
                continue
            if is_skipped_listicle(title=str(item.get("title", "")), url=url):
                continue
            found_rank = item.get("index")
            found_url = url
            found_index = item.get("index")
            break
        return SerpResult(
            rank=found_rank,
            serp_page=serp_page,
            result_url=found_url,
            link_index=found_index,
            all_results=results,
        )

    async def get_next_page_button(self) -> Optional[dict[str, Any]]:
        js = """
        (() => {
          const links = Array.from(document.querySelectorAll('a[href*="start="], a#pnnext, span a'));
          for (const a of links) {
            const text = (a.innerText || '').toLowerCase();
            const href = a.href || '';
            if (text.includes('next') || text.includes('tiếp') || a.id === 'pnnext' || /start=\\d+/.test(href)) {
              const r = a.getBoundingClientRect();
              if (r.width > 0 && r.height > 0) {
                return {x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height, href};
              }
            }
          }
          return null;
        })()
        """
        return await self.cdp.evaluate(js)

    async def find_rank_multi_page(self, target_website: str, max_pages: int = 5) -> SerpResult:
        cumulative_rank = 0
        for page_num in range(1, max_pages + 1):
            if await self.is_captcha_page():
                return SerpResult(rank=None, serp_page=page_num, result_url=None, link_index=None, all_results=[])
            page_results = await self.parse_organic_results()
            for item in page_results:
                cumulative_rank += 1
                url = item.get("url", "")
                if not domain_matches(url, target_website):
                    continue
                if is_skipped_listicle(title=str(item.get("title", "")), url=url):
                    continue
                item["global_rank"] = cumulative_rank
                return SerpResult(
                        rank=cumulative_rank,
                        serp_page=page_num,
                        result_url=url,
                        link_index=item.get("index"),
                        all_results=page_results,
                    )
            if page_num >= max_pages:
                break
            next_btn = await self.get_next_page_button()
            if not next_btn:
                break
            return SerpResult(
                rank=None,
                serp_page=page_num,
                result_url=None,
                link_index=None,
                all_results=page_results,
            )
        last_results = await self.parse_organic_results()
        return SerpResult(rank=None, serp_page=max_pages, result_url=None, link_index=None, all_results=last_results)

    def find_target_in_results(self, results: list[dict[str, Any]], target_website: str) -> Optional[dict[str, Any]]:
        for item in results:
            url = item.get("url", "")
            if not domain_matches(url, target_website):
                continue
            if is_skipped_listicle(title=str(item.get("title", "")), url=url):
                continue
            return item
        return None

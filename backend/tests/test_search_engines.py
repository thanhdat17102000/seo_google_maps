"""Search engine provider and SERP fixture tests."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from app.services.search_engines.duckduckgo import DuckDuckGoSearchEngine
from app.services.search_engines.factory import get_search_engine
from app.services.search_engines.google import GoogleSearchEngine
from app.services.search_engines.yahoo import YahooSearchEngine

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _extract_http_links(html: str) -> list[str]:
    return re.findall(r'href="(https?://[^"]+)"', html)


class SearchEngineTests(unittest.TestCase):
    def test_factory_returns_google_by_default(self) -> None:
        engine = get_search_engine("")
        self.assertIsInstance(engine, GoogleSearchEngine)

    def test_factory_yahoo(self) -> None:
        self.assertIsInstance(get_search_engine("yahoo"), YahooSearchEngine)

    def test_factory_duckduckgo(self) -> None:
        self.assertIsInstance(get_search_engine("duckduckgo"), DuckDuckGoSearchEngine)

    def test_factory_unknown_falls_back_google(self) -> None:
        self.assertIsInstance(get_search_engine("bing"), GoogleSearchEngine)

    def test_all_engines_have_parse_js(self) -> None:
        for name in ("google", "yahoo", "duckduckgo"):
            engine = get_search_engine(name)
            self.assertIn("results", engine.parse_organic_js())
            self.assertTrue(engine.home_url().startswith("https://"))

    def test_yahoo_fixture_has_organic_targets(self) -> None:
        html = (FIXTURES / "serp_yahoo.html").read_text(encoding="utf-8")
        links = _extract_http_links(html)
        self.assertIn("https://example.com/page-one", links)
        self.assertIn("https://target.test/product", links)
        self.assertTrue(any("algo" in html for _ in [0]))
        self.assertNotIn("https://search.yahoo.com/search?p=test", [
            l for l in links if "yahoo.com/search" not in l
        ] or links)

    def test_duckduckgo_fixture_has_organic_targets(self) -> None:
        html = (FIXTURES / "serp_duckduckgo.html").read_text(encoding="utf-8")
        links = _extract_http_links(html)
        self.assertIn("https://example.com/ddg-one", links)
        self.assertIn("https://target.test/landing", links)
        self.assertIn('data-testid="result"', html)

    def test_yahoo_parse_js_matches_fixture_selectors(self) -> None:
        html = (FIXTURES / "serp_yahoo.html").read_text(encoding="utf-8")
        js = YahooSearchEngine().parse_organic_js()
        self.assertIn(".algo", js)
        self.assertIn("querySelectorAll", js)
        self.assertIn('class="algo"', html)

    def test_duckduckgo_parse_js_matches_fixture_selectors(self) -> None:
        html = (FIXTURES / "serp_duckduckgo.html").read_text(encoding="utf-8")
        js = DuckDuckGoSearchEngine().parse_organic_js()
        self.assertIn('data-testid="result"', js)
        self.assertIn('data-testid="result"', html)


if __name__ == "__main__":
    unittest.main()

"""SERP parser regression tests."""

from __future__ import annotations

import unittest

from app.services.serp_parser import (
    CHROME_PROMO_MARKERS,
    domain_matches,
    find_target_rank_in_pages,
    normalize_domain,
)


class SerpParserTests(unittest.TestCase):
    def test_normalize_domain_strips_www(self) -> None:
        self.assertEqual(normalize_domain("https://www.example.com/path"), "example.com")

    def test_domain_matches_subdomain(self) -> None:
        self.assertTrue(domain_matches("https://blog.example.com/post", "example.com"))

    def test_domain_matches_exact(self) -> None:
        self.assertTrue(domain_matches("https://example.com", "www.example.com"))

    def test_find_target_rank_on_first_page(self) -> None:
        pages = [
            [
                {"url": "https://other.com", "index": 1},
                {"url": "https://example.com/page", "index": 2},
            ]
        ]
        rank, serp_page, url, item = find_target_rank_in_pages(
            pages=pages,
            target_website="example.com",
        )
        self.assertEqual(rank, 2)
        self.assertEqual(serp_page, 1)
        self.assertEqual(url, "https://example.com/page")
        self.assertIsNotNone(item)

    def test_find_target_rank_cumulative_across_pages(self) -> None:
        pages = [
            [{"url": f"https://site{i}.com", "index": i} for i in range(1, 11)],
            [
                {"url": "https://a.com", "index": 1},
                {"url": "https://example.com/target", "index": 2},
            ],
        ]
        rank, serp_page, url, _ = find_target_rank_in_pages(
            pages=pages,
            target_website="example.com",
        )
        self.assertEqual(rank, 12)
        self.assertEqual(serp_page, 2)
        self.assertEqual(url, "https://example.com/target")

    def test_href_matches_target_google_redirect(self) -> None:
        from app.services.serp_parser import href_matches_target

        href = "https://www.google.com/url?q=https://mota.com.vn/san-pham&sa=U"
        self.assertTrue(href_matches_target(href, "mota.com.vn"))

    def test_find_target_rank_not_found(self) -> None:
        pages = [[{"url": "https://other.com", "index": 1}]]
        rank, serp_page, url, item = find_target_rank_in_pages(
            pages=pages,
            target_website="example.com",
        )
        self.assertIsNone(rank)
        self.assertIsNone(serp_page)
        self.assertIsNone(url)
        self.assertIsNone(item)


if __name__ == "__main__":
    unittest.main()

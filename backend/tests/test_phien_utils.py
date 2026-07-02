"""Tests for phiên utilities."""

from __future__ import annotations

import unittest

from app.services.phien_utils import (
    build_browser_tasks,
    parse_keywords,
    parse_search_engines,
    serialize_keywords,
    serialize_search_engines,
)


class PhienUtilsTests(unittest.TestCase):
    def test_parse_keywords_multiline(self) -> None:
        raw = "kw one\nkw two\n"
        self.assertEqual(parse_keywords(raw), ["kw one", "kw two"])

    def test_parse_keywords_json(self) -> None:
        self.assertEqual(parse_keywords('["a", "b"]'), ["a", "b"])

    def test_parse_keywords_fallback(self) -> None:
        self.assertEqual(parse_keywords(None, fallback="solo"), ["solo"])

    def test_parse_search_engines_default(self) -> None:
        self.assertEqual(parse_search_engines(None), ["google"])

    def test_parse_search_engines_json(self) -> None:
        self.assertEqual(parse_search_engines('["google", "yahoo"]'), ["google", "yahoo"])

    def test_parse_search_engines_filters_invalid(self) -> None:
        self.assertEqual(parse_search_engines('["google", "bing"]'), ["google"])

    def test_build_browser_tasks_cartesian(self) -> None:
        tasks = build_browser_tasks(["kw1", "kw2"], ["google", "yahoo"])
        self.assertEqual(len(tasks), 4)
        self.assertIn(("kw1", "google"), tasks)
        self.assertIn(("kw2", "yahoo"), tasks)

    def test_serialize_roundtrip(self) -> None:
        kw = ["x", "y"]
        eng = ["google", "duckduckgo"]
        self.assertEqual(parse_keywords(serialize_keywords(kw)), kw)
        self.assertEqual(parse_search_engines(serialize_search_engines(eng)), eng)

    def test_chunk_keywords_for_phien(self) -> None:
        from app.services.phien_utils import chunk_keywords_for_phien

        keywords = [f"kw{i}" for i in range(1, 10)]
        self.assertEqual(
            chunk_keywords_for_phien(keywords, max_per_phien=5, phien_index=0),
            ["kw1", "kw2", "kw3", "kw4", "kw5"],
        )
        self.assertEqual(
            chunk_keywords_for_phien(keywords, max_per_phien=5, phien_index=1),
            ["kw6", "kw7", "kw8", "kw9"],
        )
        self.assertEqual(chunk_keywords_for_phien(keywords, max_per_phien=5, phien_index=2), [])
        self.assertEqual(chunk_keywords_for_phien(keywords, max_per_phien=0, phien_index=0), keywords)


if __name__ == "__main__":
    unittest.main()

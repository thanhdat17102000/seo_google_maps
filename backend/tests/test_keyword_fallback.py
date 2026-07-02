"""Keyword fallback helper tests."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from app.services.phien_utils import brand_slug_from_target, build_fallback_keyword


class KeywordFallbackTests(unittest.TestCase):
    def test_brand_slug_mota(self) -> None:
        self.assertEqual(brand_slug_from_target("mota.com.vn"), "mota")

    def test_brand_slug_strips_www(self) -> None:
        self.assertEqual(brand_slug_from_target("https://www.tomia.vn"), "tomia")

    def test_build_fallback_keyword(self) -> None:
        self.assertEqual(
            build_fallback_keyword("nội thất trường học", "mota.com.vn"),
            "nội thất trường học mota",
        )

    def test_build_fallback_skips_when_brand_present(self) -> None:
        self.assertIsNone(build_fallback_keyword("giáo cụ montessori mota", "mota.com.vn"))

    def test_build_fallback_empty_keyword(self) -> None:
        self.assertIsNone(build_fallback_keyword("", "mota.com.vn"))

    def test_build_fallback_short_brand(self) -> None:
        self.assertIsNone(build_fallback_keyword("test kw", "a.vn"))


class Phase1FallbackFlowTests(unittest.TestCase):
    """Primary scan then fallback scan when primary misses."""

    @patch("app.services.traffic_runner.settings")
    def test_phase1_calls_scan_twice_on_fallback(self, mock_settings: MagicMock) -> None:
        from app.services.traffic_runner import TrafficRunner

        mock_settings.traffic_bot.max_pages_search = 20
        mock_settings.traffic_bot.keyword_fallback_enabled = True

        runner = TrafficRunner.__new__(TrafficRunner)
        runner._trace = MagicMock()
        runner._log_action = MagicMock()
        runner._save_rank_tracking = MagicMock()
        runner._search_engine_name = "google"
        runner.page = MagicMock()
        runner.page.url = "https://www.google.com/search?q=test"
        runner._open_search_home = MagicMock(return_value=(True, None))
        runner._perform_human_search = MagicMock(return_value=(True, None))
        runner._is_captcha_page = MagicMock(return_value=False)

        scan_calls: list[dict[str, object]] = []

        def fake_scan(**kwargs: object) -> tuple[bool, str | None]:
            scan_calls.append(kwargs)
            return (False, None)

        runner._scan_serp_for_target = MagicMock(side_effect=fake_scan)

        ok, err = TrafficRunner._phase1_google_search(
            runner,
            "nội thất trường học",
            "mota.com.vn",
            campaign_id=1,
        )

        self.assertFalse(ok)
        self.assertIsNotNone(err)
        self.assertEqual(len(scan_calls), 2)
        self.assertEqual(scan_calls[0]["search_keyword"], "nội thất trường học")
        self.assertFalse(scan_calls[0]["fallback_used"])
        self.assertEqual(scan_calls[0]["max_pages"], 20)
        self.assertEqual(scan_calls[1]["search_keyword"], "nội thất trường học mota")
        self.assertTrue(scan_calls[1]["fallback_used"])
        self.assertEqual(scan_calls[1]["max_pages"], 20)
        runner._trace.assert_any_call(
            "keyword_fallback_start",
            primary="nội thất trường học",
            fallback="nội thất trường học mota",
        )


if __name__ == "__main__":
    unittest.main()

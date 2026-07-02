"""Tests for screen_metrics viewport fitting."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from app.services.screen_metrics import (
    BROWSER_CHROME_HEIGHT,
    get_work_area,
    outer_window_size,
    pick_viewport_size,
)


class ScreenMetricsTests(unittest.TestCase):
    def test_outer_window_includes_chrome(self) -> None:
        viewport = {"width": 1280, "height": 720}
        w, h = outer_window_size(viewport)
        self.assertEqual(w, 1280)
        self.assertEqual(h, 720 + BROWSER_CHROME_HEIGHT)

    @patch("app.services.screen_metrics.get_work_area", return_value=(1366, 768))
    def test_pick_viewport_caps_to_work_area(self, _mock: object) -> None:
        vp = pick_viewport_size(
            preferred_widths=[1920, 1440, 1280],
            preferred_heights=[1080, 900, 720],
        )
        max_h = 768 - 12 - BROWSER_CHROME_HEIGHT
        self.assertLessEqual(vp["width"], 1366 - 12)
        self.assertLessEqual(vp["height"], max_h)
        self.assertGreaterEqual(vp["height"], 480)

    def test_get_work_area_returns_positive(self) -> None:
        w, h = get_work_area()
        self.assertGreater(w, 0)
        self.assertGreater(h, 0)


if __name__ == "__main__":
    unittest.main()

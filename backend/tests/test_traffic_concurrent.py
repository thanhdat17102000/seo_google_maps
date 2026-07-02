"""Tests for concurrent browser worker pool in TrafficQueue."""

from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from app.services.traffic_queue import TrafficQueue, _effective_max_concurrent_browsers


class EffectiveMaxConcurrentTests(unittest.TestCase):
    @patch("app.services.traffic_queue.settings")
    def test_clamps_between_1_and_8(self, mock_settings: MagicMock) -> None:
        mock_settings.traffic_bot.max_concurrent_browsers = 0
        self.assertEqual(_effective_max_concurrent_browsers(), 1)
        mock_settings.traffic_bot.max_concurrent_browsers = 2
        self.assertEqual(_effective_max_concurrent_browsers(), 2)
        mock_settings.traffic_bot.max_concurrent_browsers = 99
        self.assertEqual(_effective_max_concurrent_browsers(), 8)


class ConcurrentBrowserPoolTests(unittest.TestCase):
    def setUp(self) -> None:
        TrafficQueue._instance = None

    @patch("app.services.traffic_queue.settings")
    def test_parallel_peak_exceeds_one(self, mock_settings: MagicMock) -> None:
        mock_settings.traffic_bot.max_concurrent_browsers = 2
        mock_settings.traffic_bot.inter_browser_delay_min = 0.0
        mock_settings.traffic_bot.inter_browser_delay_max = 0.0
        mock_settings.vpsttt.enabled = False

        peak = 0
        lock = threading.Lock()
        active = 0

        queue = TrafficQueue.__new__(TrafficQueue)
        queue._cancel_requested = False
        queue._cancel_event = threading.Event()
        queue._proxy_manager = None
        queue._runners_lock = threading.Lock()
        queue._active_runners = {}
        queue._active_session_ids = set()
        queue._current_session_id = None

        def fake_run_browser_task(self: TrafficQueue, **kwargs: object) -> bool:
            nonlocal peak, active
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.15)
            with lock:
                active -= 1
            return True

        queue._run_browser_task = fake_run_browser_task.__get__(queue, TrafficQueue)  # type: ignore[method-assign]
        queue._maybe_notify_webhook = MagicMock()

        tasks = [("kw1", "google"), ("kw2", "google"), ("kw3", "google"), ("kw4", "google")]
        completed = queue._run_browser_tasks(
            phien_id=1,
            campaign_id=1,
            tasks=tasks,
            use_proxy=False,
            proxy_data={"public_ip": "direct"},
            proxy_ip="direct",
        )

        self.assertEqual(completed, 4)
        self.assertGreaterEqual(peak, 2)

    @patch("app.services.traffic_queue.settings")
    def test_sequential_when_max_one(self, mock_settings: MagicMock) -> None:
        mock_settings.traffic_bot.max_concurrent_browsers = 1
        mock_settings.traffic_bot.inter_browser_delay_min = 0.0
        mock_settings.traffic_bot.inter_browser_delay_max = 0.0

        peak = 0
        lock = threading.Lock()
        active = 0

        queue = TrafficQueue.__new__(TrafficQueue)
        queue._cancel_requested = False
        queue._cancel_event = threading.Event()
        queue._proxy_manager = None
        queue._runners_lock = threading.Lock()
        queue._active_runners = {}
        queue._active_session_ids = set()
        queue._current_session_id = None

        def fake_run_browser_task(self: TrafficQueue, **kwargs: object) -> bool:
            nonlocal peak, active
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return True

        queue._run_browser_task = fake_run_browser_task.__get__(queue, TrafficQueue)  # type: ignore[method-assign]
        queue._maybe_notify_webhook = MagicMock()

        tasks = [("kw1", "google"), ("kw2", "google")]
        completed = queue._run_browser_tasks(
            phien_id=1,
            campaign_id=1,
            tasks=tasks,
            use_proxy=False,
            proxy_data={"public_ip": "direct"},
            proxy_ip="direct",
        )

        self.assertEqual(completed, 2)
        self.assertEqual(peak, 1)


if __name__ == "__main__":
    unittest.main()

"""Tests for SERP debug capture."""

from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from app.config import ROOT_DIR
from app.services.debug_session import SerpDebugCapture, debug_session_dir


class _FakePage:
    def __init__(self) -> None:
        self.url = "https://www.google.com/search?q=test"

    def screenshot(self, *, path: str, full_page: bool = True) -> None:
        Path(path).write_bytes(b"png")

    def content(self) -> str:
        return "<html><body><a id='pnnext' href='?start=10'>Next</a></body></html>"

    def title(self) -> str:
        return "test - Google Search"

    def evaluate(self, js: str) -> dict:
        return {
            "viewport": {"width": 1280, "height": 720},
            "scrollY": 0,
            "scrollHeight": 3000,
            "candidates": [{"id": "pnnext", "in_viewport": False}],
            "pnnext_found": True,
            "pnnext_visible": False,
            "pnnext_bbox": {"top": 2500, "left": 100, "width": 60, "height": 30},
            "traffic_selectors": {"pnnext": True, "aria_next": False, "aria_tiep": False},
            "page_url": self.url,
        }


class SerpDebugCaptureTests(unittest.TestCase):
    def tearDown(self) -> None:
        session_dir = debug_session_dir(99999)
        if session_dir.exists():
            shutil.rmtree(session_dir)

    def test_capture_writes_manifest_and_artifacts(self) -> None:
        capture = SerpDebugCapture(99999, enabled=True, html_max_bytes=1024)
        capture.set_session_meta(keyword="kw", target_website="example.com", campaign_id=1)
        capture.record_trace("explore_page_start", elapsed_ms=0, page=1)

        page = _FakePage()
        out = capture.capture_serp_page(
            page,
            1,
            [{"url": "https://example.com", "index": 1}],
            keyword="kw",
            target="example.com",
            explore_duration_ms=42000,
        )
        self.assertIsNotNone(out)
        assert out is not None

        capture.finalize(status="failed", error="pagination failed")
        manifest_path = out / "manifest.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["session_id"], 99999)
        self.assertEqual(manifest["keyword"], "kw")
        self.assertEqual(len(manifest["pages_captured"]), 1)
        self.assertEqual(manifest["pages_captured"][0]["explore_duration_ms"], 42000)
        self.assertTrue((out / "serp_page_01_screenshot.png").is_file())
        self.assertTrue((out / "serp_page_01.html").is_file())
        self.assertTrue((out / "serp_page_01_results.json").is_file())
        self.assertTrue((out / "serp_page_01_pagination.json").is_file())

    def test_disabled_capture_skips_files(self) -> None:
        capture = SerpDebugCapture(99999, enabled=False)
        result = capture.capture_serp_page(
            MagicMock(),
            1,
            [],
            keyword="k",
            target="t",
        )
        self.assertIsNone(result)
        self.assertFalse(debug_session_dir(99999).exists())


if __name__ == "__main__":
    unittest.main()

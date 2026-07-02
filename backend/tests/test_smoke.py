"""Smoke tests for SEO Google Search tool."""

from __future__ import annotations

import asyncio
import unittest

from app.services.human_profile import build_humanization_profile
from app.services.serp_parser import domain_matches, normalize_domain


class SerpParserTest(unittest.TestCase):
    def test_normalize_domain(self):
        self.assertEqual(normalize_domain("https://www.example.com/path"), "example.com")
        self.assertEqual(normalize_domain("example.com"), "example.com")

    def test_domain_matches(self):
        self.assertTrue(domain_matches("https://blog.example.com/page", "example.com"))
        self.assertFalse(domain_matches("https://other.com", "example.com"))


class HumanProfileTest(unittest.TestCase):
    def test_profile_deterministic(self):
        p1 = build_humanization_profile(seed=12345)
        p2 = build_humanization_profile(seed=12345)
        self.assertEqual(p1.seed, p2.seed)
        self.assertEqual(p1.key_delay_min, p2.key_delay_min)


class CdpImportTest(unittest.TestCase):
    def test_imports(self):
        from app.services.cdp_client import CdpClient
        from app.services.chrome_launcher import ChromeLauncher, find_chrome_executable

        path = find_chrome_executable()
        self.assertTrue(path.endswith("chrome.exe") or "Chrome" in path)


if __name__ == "__main__":
    unittest.main()

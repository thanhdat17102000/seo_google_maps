"""API tests for traffic endpoints."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from app.db.repository import Repository, get_session, init_db
from app.main import app


class TrafficApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()
        cls.client = TestClient(app)

    def test_health(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn(data["status"], ("ok", "degraded"))
        self.assertEqual(data["port"], 8767)

    def test_campaigns_pagination_shape(self) -> None:
        res = self.client.get("/api/traffic/campaigns?page=1&page_size=10")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("items", data)
        self.assertIn("total", data)
        self.assertIsInstance(data["items"], list)

    def test_sessions_pagination_shape(self) -> None:
        res = self.client.get("/api/traffic/sessions?page=1&page_size=10")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("items", data)
        self.assertIn("total_pages", data)

    def test_stats_sql_aggregation(self) -> None:
        campaign_id = 0
        with get_session() as session:
            repo = Repository(session)
            campaign = repo.create_traffic_campaign(
                name="test-stats",
                keyword="kw",
                target_website="example.com",
                session_count=1,
            )
            campaign_id = campaign.id
            repo.create_traffic_session(campaign_id=campaign_id)
        res = self.client.get(f"/api/traffic/stats?campaign_id={campaign_id}")
        self.assertEqual(res.status_code, 200)
        stats = res.json()
        self.assertGreaterEqual(stats["total_sessions"], 1)

    def test_queue_status(self) -> None:
        res = self.client.get("/api/traffic/queue/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("running", data)
        self.assertIn("current_phien_id", data)
        self.assertIn("dev_mode", data)
        self.assertIn("max_concurrent_browsers", data)
        self.assertIn("active_session_ids", data)
        self.assertIn("active_browser_count", data)

    def test_phien_list_shape(self) -> None:
        res = self.client.get("/api/traffic/phien?page=1&page_size=10")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("items", data)
        self.assertIn("total", data)

    def test_create_phien_from_campaign(self) -> None:
        with get_session() as session:
            repo = Repository(session)
            campaign = repo.create_traffic_campaign(
                name="phien-test",
                keyword="kw1",
                target_website="example.com",
                session_count=1,
                keywords='["kw1", "kw2"]',
                search_engines='["google", "yahoo"]',
            )
            campaign_id = campaign.id
        res = self.client.post(f"/api/traffic/phien?campaign_id={campaign_id}")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["campaign_id"], campaign_id)
        self.assertEqual(data["total_browsers"], 4)
        self.assertEqual(len(data["keywords"]), 2)
        self.assertEqual(len(data["search_engines"]), 2)

    def test_create_campaign_with_keywords_engines(self) -> None:
        res = self.client.post(
            "/api/traffic/campaigns"
            "?name=multi-kw&keyword=first&target_website=example.com"
            "&session_count=2&keywords=alpha%0Abeta&search_engines=%5B%22google%22%2C%22duckduckgo%22%5D"
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["keywords"], ["alpha", "beta"])
        self.assertEqual(data["search_engines"], ["google", "duckduckgo"])
        self.assertEqual(data["phien_count"], 2)

    def test_debug_bundle_download(self) -> None:
        session_id = 0
        with get_session() as session:
            repo = Repository(session)
            campaign = repo.create_traffic_campaign(
                name="debug-bundle-test",
                keyword="kw",
                target_website="example.com",
                session_count=1,
            )
            traffic_session = repo.create_traffic_session(campaign_id=campaign.id)
            session_id = traffic_session.id

        missing = self.client.get(f"/api/traffic/sessions/{session_id}/debug-bundle")
        self.assertEqual(missing.status_code, 404)

        from app.services.debug_session import SerpDebugCapture

        capture = SerpDebugCapture(session_id, enabled=True)
        capture.set_session_meta(keyword="kw", target_website="example.com")
        capture.finalize(status="failed", error="test")

        res = self.client.get(f"/api/traffic/sessions/{session_id}/debug-bundle")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("content-type"), "application/zip")
        self.assertIn(f"session_{session_id}_debug.zip", res.headers.get("content-disposition", ""))


if __name__ == "__main__":
    unittest.main()

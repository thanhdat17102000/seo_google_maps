"""Repository stats tests."""

from __future__ import annotations

import unittest

from app.db.repository import Repository, get_session, init_db


class RepositoryStatsTests(unittest.TestCase):
    def setUp(self) -> None:
        init_db()

    def test_traffic_stats_counts(self) -> None:
        with get_session() as session:
            repo = Repository(session)
            campaign = repo.create_traffic_campaign(
                name="stats-campaign",
                keyword="test",
                target_website="example.com",
            )
            s1 = repo.create_traffic_session(campaign_id=campaign.id)
            s2 = repo.create_traffic_session(campaign_id=campaign.id)
            repo.mark_traffic_session_completed(s1.id, actions_count=5, page_found=True)
            repo.mark_traffic_session_failed(s2.id, error="test error")

            stats = repo.get_traffic_stats(campaign_id=campaign.id)
            self.assertEqual(stats["total_sessions"], 2)
            self.assertEqual(stats["completed"], 1)
            self.assertEqual(stats["failed"], 1)

    def test_traffic_rank_snapshot_and_query(self) -> None:
        with get_session() as session:
            repo = Repository(session)
            campaign = repo.create_traffic_campaign(
                name="rank-campaign",
                keyword="dịch vụ seo",
                target_website="example.com",
            )
            traffic_session = repo.create_traffic_session(campaign_id=campaign.id)
            repo.save_traffic_rank_snapshot(
                session_id=traffic_session.id,
                campaign_id=campaign.id,
                keyword="dịch vụ seo",
                website="example.com",
                rank=5,
                serp_page=1,
                result_url="https://example.com/",
                proxy_ip="1.2.3.4",
            )
            repo.save_traffic_rank_snapshot(
                session_id=traffic_session.id,
                campaign_id=campaign.id,
                keyword="dịch vụ seo",
                website="example.com",
                rank=None,
                serp_page=None,
                result_url=None,
                proxy_ip="1.2.3.4",
            )

            total = repo.count_traffic_rank_snapshots(keyword="dịch vụ seo", website="example.com")
            self.assertGreaterEqual(total, 2)

            rows = repo.list_traffic_rank_snapshots(
                keyword="dịch vụ seo",
                website="example.com",
                limit=10,
            )
            ranks = {row.rank for row in rows}
            self.assertIn(5, ranks)
            self.assertIn(None, ranks)

            latest = repo.get_latest_rank(keyword="dịch vụ seo", website="example.com")
            self.assertIsNotNone(latest)
            self.assertEqual(latest["source"], "traffic")

    def test_mark_traffic_session_completed_writes_rank(self) -> None:
        with get_session() as session:
            repo = Repository(session)
            campaign = repo.create_traffic_campaign(
                name="rank-session",
                keyword="test kw",
                target_website="example.com",
            )
            traffic_session = repo.create_traffic_session(campaign_id=campaign.id)
            repo.mark_traffic_session_completed(
                traffic_session.id,
                actions_count=3,
                page_found=True,
                rank=7,
                serp_page=2,
                result_url="https://example.com/landing",
            )
            updated = repo.get_traffic_session(traffic_session.id)
            assert updated is not None
            self.assertEqual(updated.rank, 7)
            self.assertEqual(updated.serp_page, 2)
            self.assertEqual(updated.result_url, "https://example.com/landing")


if __name__ == "__main__":
    unittest.main()

"""Chạy test CloakBrowser thật: 2 Chrome song song, profile sạch mỗi session."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from app.db.repository import Repository, get_session, init_db
from app.services.phien_utils import serialize_keywords, serialize_search_engines
from app.services.traffic_queue import TrafficQueue, subscribe_traffic_events


def main() -> int:
    init_db()
    keywords = ["giáo cụ montessori", "nội thất trường học"]
    engines = ["google"]

    with get_session() as session:
        repo = Repository(session)
        campaign = repo.create_traffic_campaign(
            name="CloakBrowser concurrent live test",
            keyword=keywords[0],
            target_website="mota.com.vn",
            session_count=1,
            keywords=serialize_keywords(keywords),
            search_engines=serialize_search_engines(engines),
        )
        campaign_id = campaign.id

    events: list[str] = []

    def on_event(ev: dict) -> None:
        t = ev.get("type", "")
        if t in ("browser_run_started", "browser_run_finished", "phien_completed", "phien_started"):
            events.append(f"{t}: session={ev.get('session_id')} kw={ev.get('keyword')} ok={ev.get('success')}")

    subscribe_traffic_events(on_event)

    queue = TrafficQueue.get()
    print(f"Campaign #{campaign_id} — {len(keywords)} keywords, max_concurrent_browsers from config")
    result = queue.start_campaign(campaign_id, use_proxy=False)
    if not result.get("started"):
        print("Failed to start:", result)
        return 1

    deadline = time.time() + 1200
    peak = 0
    while time.time() < deadline:
        st = queue.get_status()
        peak = max(peak, st.get("active_browser_count") or 0)
        active = st.get("active_session_ids") or []
        if active:
            print(f"  active Chrome: {active} (peak={peak})")
        if not st.get("running"):
            break
        time.sleep(5)

    print(f"\nPeak concurrent Chrome: {peak}")
    for line in events:
        print(line)

    with get_session() as session:
        repo = Repository(session)
        phien_list = repo.list_traffic_phiens(campaign_id=campaign_id, limit=1, offset=0)
        if phien_list:
            phien = phien_list[0]
            runs = repo.list_traffic_sessions(phien_id=phien.id, limit=20, offset=0)
            print(f"\nPhiên #{phien.id}: {phien.status}, browsers {phien.completed_browsers}/{phien.total_browsers}")
            for r in runs:
                print(f"  #{r.id} {r.keyword}: {r.status}, rank={r.rank}, err={r.error_message or '-'}")

    return 0


if __name__ == "__main__":
    sys.exit(main())

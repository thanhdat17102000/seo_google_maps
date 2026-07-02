"""Smoke test: 2 Chrome song song (CloakBrowser), profile sạch mỗi session."""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "http://127.0.0.1:8767"


def wait_for_server(timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            get("/health")
            return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2)
    raise TimeoutError(f"Server not ready at {BASE} after {timeout}s")


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE}{path}", timeout=15) as resp:
        return json.loads(resp.read().decode())


def post(path: str) -> dict:
    req = urllib.request.Request(f"{BASE}{path}", method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    wait_for_server()
    keywords = ["giáo cụ montessori", "nội thất trường học"]
    params = urllib.parse.urlencode(
        {
            "name": "Concurrent CloakBrowser smoke",
            "keyword": keywords[0],
            "target_website": "mota.com.vn",
            "session_count": "1",
            "keywords": "\n".join(keywords),
            "search_engines": json.dumps(["google"]),
        }
    )
    camp = post(f"/api/traffic/campaigns?{params}")
    cid = camp["id"]
    print(f"Campaign #{cid} created — {len(keywords)} keywords, target mota.com.vn")

    start = post(f"/api/traffic/sessions/start?campaign_id={cid}&use_proxy=false")
    print(f"Queue started: {start.get('message')}")
    print(f"max_concurrent_browsers={get('/api/traffic/queue/status').get('max_concurrent_browsers')}")
    print("Watching queue (Ctrl+C to stop watching)...")

    seen_active: set[int] = set()
    deadline = time.time() + 900
    while time.time() < deadline:
        q = get("/api/traffic/queue/status")
        active = q.get("active_session_ids") or []
        for sid in active:
            if sid not in seen_active:
                seen_active.add(sid)
                print(f"  Chrome session #{sid} running (active={active})")
        if not q.get("running"):
            break
        time.sleep(3)

    q = get("/api/traffic/queue/status")
    print(f"\nQueue done. running={q.get('running')}")

    phien = get("/api/traffic/phien?page=1&page_size=5")
    items = phien.get("items") or []
    latest_phien = next((p for p in items if p.get("campaign_id") == cid), items[0] if items else None)
    if latest_phien:
        pid = latest_phien["id"]
        detail = get(f"/api/traffic/phien/{pid}")
        print(f"Phiên #{pid}: status={detail.get('status')}, browsers={detail.get('completed_browsers')}/{detail.get('total_browsers')}")
        for s in detail.get("browser_runs") or []:
            rank_part = f" rank #{s['rank']}" if s.get("rank") else ""
            print(f"  session #{s['id']}: {s.get('keyword')} — {s.get('status')}{rank_part}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

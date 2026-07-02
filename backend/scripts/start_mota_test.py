"""Create mota.com.vn 1-keyword phiên and start queue."""

from __future__ import annotations

import json
import sys
import time

import requests

BASE = "http://127.0.0.1:8767"
KEYWORD = "giáo cụ montessori"
TARGET = "mota.com.vn"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    params = {
        "name": "Mota — click+phase2 test",
        "keyword": KEYWORD,
        "target_website": TARGET,
        "session_count": 1,
        "keywords": KEYWORD,
        "search_engines": json.dumps(["google"], ensure_ascii=False),
    }
    camp = requests.post(f"{BASE}/api/traffic/campaigns", params=params, timeout=30)
    camp.raise_for_status()
    data = camp.json()
    cid = data["id"]
    print(f"Campaign #{cid} created")

    start = requests.post(
        f"{BASE}/api/traffic/sessions/start",
        params={"campaign_id": cid, "use_proxy": "false"},
        timeout=30,
    )
    start.raise_for_status()
    print("Queue started:", start.json())

    for _ in range(20):
        time.sleep(3)
        q = requests.get(f"{BASE}/api/traffic/queue/status", timeout=10).json()
        print(
            f"running={q.get('running')} phien={q.get('current_phien_id')} "
            f"session={q.get('current_session_id')}"
        )
        if not q.get("running"):
            break

    if q.get("current_phien_id"):
        p = requests.get(f"{BASE}/api/traffic/phien/{q['current_phien_id']}", timeout=10).json()
        print("Phien:", json.dumps(p, ensure_ascii=False, indent=2)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""One-shot: create tomia.vn traffic campaign and start 1 phiên."""

from __future__ import annotations

import json
import sys
import time

import requests

BASE = "http://127.0.0.1:8767"

KEYWORDS = """giáo án điện tử
quản lý giáo dục
sổ liên lạc điện tử
phần mềm bán trú
phần mềm bán trú mầm non
phần mềm dinh dưỡng mầm non
phần mềm nhân sự
phần mềm quản lý mầm non
phần mềm quản lý nhân sự
quan ly mam non
phần mềm quản lý bán trú
phần mềm quản lý công việc
phần mềm quản lý giáo dục
phần mềm xuất hóa đơn điện tử
quản lý học sinh
quản lý nhà trường
quản lý trường học
sổ liên lạc mầm non
hệ thống quản lý học sinh
phần mềm quản lý học phí
phần mềm quản lý học sinh miễn phí
phần mềm quản lý lớp học miễn phí
phần mềm quản lý nhà trường
phần mềm quản lý trường mầm non
phần mềm điểm danh tự động
quản lý dinh dưỡng mầm non
quản lý hồ sơ sức khỏe
quản lý thông tin học sinh
điểm danh tự động"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")

    settings = requests.get(f"{BASE}/api/settings", timeout=10).json()
    dev_mode = settings.get("app", {}).get("dev_mode")
    max_kw = settings.get("traffic_bot", {}).get("max_keywords_per_phien", 0)
    print(f"dev_mode={dev_mode}, max_keywords_per_phien={max_kw}")

    first_kw = KEYWORDS.splitlines()[0].strip()
    params = {
        "name": "Tomia.vn — traffic test",
        "keyword": first_kw,
        "target_website": "tomia.vn",
        "session_count": 1,
        "keywords": KEYWORDS,
        "search_engines": json.dumps(["google"], ensure_ascii=False),
    }
    create = requests.post(f"{BASE}/api/traffic/campaigns", params=params, timeout=30)
    create.raise_for_status()
    camp = create.json()
    campaign_id = camp["id"]
    print(f"Created campaign #{campaign_id}, keywords={len(camp.get('keywords', []))}")

    start = requests.post(
        f"{BASE}/api/traffic/sessions/start",
        params={"campaign_id": campaign_id, "use_proxy": "false"},
        timeout=30,
    )
    start.raise_for_status()
    start_data = start.json()
    print(f"Queue started: {json.dumps(start_data, ensure_ascii=False)}")

    phien_id = None
    for _ in range(30):
        time.sleep(2)
        q = requests.get(f"{BASE}/api/traffic/queue/status", timeout=10).json()
        phien_id = q.get("current_phien_id") or phien_id
        if q.get("running"):
            print(
                f"Queue running: phien={q.get('current_phien_id')}, "
                f"session={q.get('current_session_id')}, dev_mode={q.get('dev_mode')}"
            )
            if phien_id:
                break
        else:
            print("Queue not running yet, waiting...")
    if phien_id:
        detail = requests.get(f"{BASE}/api/traffic/phien/{phien_id}", timeout=10).json()
        print(
            f"Phiên #{phien_id}: {detail.get('completed_browsers')}/{detail.get('total_browsers')} browsers, "
            f"keywords={detail.get('keywords')}"
        )
    print(f"UI: {BASE}/traffic#phiens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

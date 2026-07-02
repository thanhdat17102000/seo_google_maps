# 03-QUICK-REFERENCE.md

> **Tier 1 - Core Context** | Quick reference for files, commands, status codes

---

## Common Commands

```bash
# Windows setup
cd seo_google_search
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy config.example.yaml config.yaml

# Start service
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload

# Run tests
cd backend
..\.venv\Scripts\python -m unittest tests.test_smoke -v
```

---

## Key File Locations

| Purpose | Path |
|---------|------|
| **FastAPI app** | `backend/app/main.py` |
| **Traffic API** | `backend/app/api/traffic.py` |
| **Traffic runner** | `backend/app/services/traffic_runner.py` |
| **Human behavior** | `backend/app/services/human_behavior.py` |
| **Google search** | `backend/app/services/google_search.py` |
| **Website browser** | `backend/app/services/website_browser.py` |
| **DB models** | `backend/app/db/models.py` |
| **Repository** | `backend/app/db/repository.py` |
| **VPSTTT manager** | `backend/app/proxy/vpsttt_manager.py` |
| **Config** | `config.yaml` |

---

## API Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/traffic/dashboard` | Traffic dashboard |
| POST | `/api/traffic/campaigns` | Create campaign |
| GET | `/api/traffic/campaigns` | List campaigns |
| POST | `/api/traffic/sessions/start` | Start traffic session |
| POST | `/api/traffic/sessions/stop` | Stop session |
| GET | `/api/traffic/sessions` | List sessions |
| GET | `/api/traffic/sessions/{id}` | Session detail |
| GET | `/api/traffic/actions` | List actions |

---

## Database Tables

### traffic_campaigns

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| name | TEXT | Campaign name |
| keyword | TEXT | Google search keyword |
| target_website | TEXT | Target domain |
| status | TEXT | active/paused/completed |
| created_at | DATETIME | Creation timestamp |

### traffic_sessions

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| campaign_id | INTEGER | FK to campaigns |
| proxy_ip | TEXT | Proxy IP used |
| status | TEXT | pending/running/completed/failed |
| page_found | BOOLEAN | Target found in Google |
| started_at | DATETIME | Session start |
| ended_at | DATETIME | Session end |
| duration_seconds | INTEGER | Total duration |
| actions_count | INTEGER | Number of actions |
| error_message | TEXT | Error if failed |

### traffic_actions

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| session_id | INTEGER | FK to sessions |
| action_type | TEXT | scroll/click/hover/navigate |
| target_element | TEXT | Element selector |
| x | INTEGER | Mouse X |
| y | INTEGER | Mouse Y |
| timestamp | DATETIME | Action timestamp |

---

## Session Status Flow

```
pending → running → completed
                  ↘ failed
```

---

## Config (config.yaml)

```yaml
traffic_bot:
  enabled: true
  session_duration_min: 3  # minutes
  session_duration_max: 4  # minutes
  scroll_interval_min: 3   # seconds
  scroll_interval_max: 8   # seconds
  max_pages_search: 10    # max Google pages to search
  idle_interval_min: 30   # seconds
  idle_interval_max: 45   # seconds
  inter_session_delay_min: 30
  inter_session_delay_max: 120

vpsttt:
  enabled: true
  api_token: "your-token-here"
  proxy_id: 1
```

---

## CloakBrowser Quick Reference

```python
from cloakbrowser import launch, launch_persistent_context

# Basic launch
browser = launch(humanize=True)

# With proxy + geoip
browser = launch(
    proxy="http://user:pass@proxy:8080",
    geoip=True,
    humanize=True
)

# Persistent profile
ctx = launch_persistent_context("./profile", humanize=True)
page = ctx.new_page()
page.goto("https://example.com")

# Get page content
html = page.content()
title = page.title()

# Click element
page.click("selector")

# Type in input
page.fill("input#search", "search query")
page.press("input#search", "Enter")

# Scroll
page.evaluate("window.scrollBy(0, 500)")
```
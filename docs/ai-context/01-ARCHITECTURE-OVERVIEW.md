# 01-ARCHITECTURE-OVERVIEW.md

> **Tier 1 - Core Context** | System architecture

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           TRAFFIC BOT ARCHITECTURE                      │
└─────────────────────────────────────────────────────────────────────────┘

                              ┌─────────────────┐
                              │   FastAPI App   │
                              │   (Port 8765)   │
                              └────────┬────────┘
                                       │
          ┌────────────────────────────┼────────────────────────────┐
          │                            │                            │
          ▼                            ▼                            ▼
   ┌──────────────┐            ┌──────────────┐            ┌──────────────┐
   │  API Layer   │            │   Services   │            │    DB Layer  │
   │              │            │              │            │              │
   │ traffic.py   │───────────▶│traffic_runner│            │  models.py   │
   │ campaigns.py │            │human_behavior│            │ repository.py│
   │ sessions.py  │            │google_search │            │              │
   │              │            │website_browse│            │              │
   └──────────────┘            └──────────────┘            └──────────────┘
                                       │
                                       ▼
                              ┌─────────────────┐
                              │  Proxy Layer    │
                              │                 │
                              │ vpsttt_manager  │
                              │ proxy_rotator   │
                              └────────┬────────┘
                                       │
                                       ▼
                              ┌─────────────────┐
                              │  CloakBrowser   │
                              │                 │
                              │ launch()        │
                              │ humanize=True   │
                              └─────────────────┘
```

---

## Module Responsibilities

### API Layer (`api/`)

| File | Purpose |
|------|---------|
| `traffic.py` | Traffic bot endpoints (campaigns, sessions, actions) |
| `campaigns.py` | Campaign management |
| `sessions.py` | Session tracking and status |

### Services Layer (`services/`)

| File | Purpose |
|------|---------|
| `traffic_runner.py` | Core orchestrator - manages complete traffic flow |
| `human_behavior.py` | Human-like action engine (scroll, click, hover, etc.) |
| `google_search.py` | Google search + website detection |
| `website_browser.py` | Target website browsing logic |
| `job_queue.py` | Background job queue |
| `serp_parser.py` | Parse Google search results |

### Proxy Layer (`proxy/`)

| File | Purpose |
|------|---------|
| `vpsttt_manager.py` | VPSTTT API integration |
| `proxy_rotator.py` | Proxy rotation logic |

### DB Layer (`db/`)

| File | Purpose |
|------|---------|
| `models.py` | SQLModel definitions |
| `repository.py` | Data access patterns |

---

## Data Flow

```
User Input (keyword, target_website)
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. Campaign Created                                         │
│    → Save to traffic_campaigns table                        │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. Session Started                                          │
│    → Create traffic_session record                         │
│    → Get proxy from VPSTTT                                 │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. Google Search Phase                                      │
│    → Launch CloakBrowser with proxy                        │
│    → Navigate to google.com/search?q={keyword}             │
│    → Scroll and search for target_website                  │
│    → Click on found link                                   │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. Website Browsing Phase (3-4 minutes)                     │
│    → Wait for page load                                    │
│    → Execute human-like behaviors:                        │
│      - Scroll (200-500px increments)                       │
│      - Hover on elements                                   │
│      - Click internal links                                │
│      - Highlight text                                      │
│      - Random pauses (reading simulation)                  │
│    → Log all actions to traffic_actions                   │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. Session Completed                                        │
│    → Update session status = 'completed'                  │
│    → Calculate duration                                     │
│    → Release proxy                                          │
│    → Close browser                                          │
└─────────────────────────────────────────────────────────────┘
```

---

## Configuration

| Config Section | Purpose |
|---------------|---------|
| `traffic_bot` | Session duration, scroll intervals, action counts |
| `vpsttt` | VPSTTT API token, proxy settings |
| `browser` | Headless mode, window size |

See `config.yaml` for full configuration.
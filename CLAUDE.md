# SEO Traffic Bot - AI Context

**Auto-loaded on every session initialization**

---

## MASTER CONTEXT (Load This First)

**ONE FILE TO RULE THEM ALL**

**Load**: `docs/ai-context/MASTER-CONTEXT.md` (~5000 tokens)

---

## Loading Strategy by Task Type

| Task Type | Load Order |
|-----------|-----------|
| **Bug Fix (browser)** | MASTER-CONTEXT → layers/BROWSER-LAYER.md → domain/TRAFFIC-FLOW.md |
| **Bug Fix (API)** | MASTER-CONTEXT → layers/API-LAYER.md → 03-QUICK-REFERENCE.md |
| **Bug Fix (data)** | MASTER-CONTEXT → layers/DATA-ACCESS.md → domain/TRAFFIC-FLOW.md |
| **New Feature** | MASTER-CONTEXT → 01-ARCHITECTURE → layer docs by module |
| **Human Behavior** | MASTER-CONTEXT → domain/HUMAN-BEHAVIOR.md |
| **Proxy/TMProxy** | MASTER-CONTEXT → layers/PROXY-LAYER.md → domain/PROXY-FLOW.md |
| **Database** | MASTER-CONTEXT → layers/DATA-ACCESS.md → 03-QUICK-REFERENCE.md |

---

## Documentation Tiers

| Tier | Name | Files | When to Load |
|------|------|-------|-------------|
| **1** | Core Context | `00-PROJECT-IDENTITY.md`, `01-ARCHITECTURE-OVERVIEW.md`, `02-CODING-RULES.md`, `03-QUICK-REFERENCE.md` | Always load after MASTER-CONTEXT |
| **2** | Layer Patterns | `layers/BROWSER-LAYER.md`, `layers/API-LAYER.md`, `layers/DATA-ACCESS.md`, `layers/PROXY-LAYER.md`, `layers/PIPELINE-LAYER.md`, `layers/UI-LAYER.md` | Load by layer being modified |
| **3** | Domain Knowledge | `domain/TRAFFIC-FLOW.md`, `domain/HUMAN-BEHAVIOR.md`, `domain/PROXY-FLOW.md` | Load by business flow |
| **4** | Conventions | `docs/ai-context/02-CODING-RULES.md`, `docs/ai-context/GIT-WORKFLOW.md` | Refactoring, review |
| **5** | Domain | `docs/ai-context/domain/` | Business flow deep dives |

---

## Critical Rules (MUST FOLLOW)

1. `from __future__ import annotations` at the top of every `.py` file
2. Type hints for all function params and returns
3. Repository pattern for SQLite: logic in `repositories/`, lock in `state_store.py`
4. **Browser: CloakBrowser only** (NOT Playwright, NOT Selenium)
   - `from cloakbrowser import launch`
   - `humanize=True` for all human-like behavior
5. Log via Python's `logging` module
6. Config via `config.yaml` + `config/settings.yaml`
7. Thread-safe: `threading.Lock()` for writes, WAL mode for reads
8. Keyword-only args (`*`) in repository methods

---

## Project Structure

```
seo_google_search/
├── CLAUDE.md                          ← This file (entry point)
├── config.yaml                        ← Main config
├── backend/
│   └── app/
│       ├── api/
│       │   └── traffic.py             ← Traffic API endpoints
│       ├── db/
│       │   ├── models.py              ← SQLModel models
│       │   └── repository.py          ← Repository pattern
│       ├── services/
│       │   ├── traffic_runner.py      ← Core traffic logic
│       │   ├── human_behavior.py      ← Human-like actions
│       │   ├── google_search.py       ← Google search + find website
│       │   └── website_browser.py     ← Website browsing
│       ├── proxy/
│       │   ├── vpsttt_manager.py      ← VPSTTT proxy management
│       │   └── proxy_rotator.py      ← Proxy rotation logic
│       ├── templates/
│       │   ├── dashboard.html         ← Main dashboard
│       │   └── traffic/               ← Traffic-specific templates
│       └── main.py                    ← FastAPI entry point
├── docs/
│   └── ai-context/                    ← AI-optimized docs
├── run.ps1                            ← Windows bootstrap
└── requirements.txt
```

---

## Common Commands

```bash
# Windows
cd seo_google_search
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy config.example.yaml config.yaml

# Start service
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload

# Run smoke test
cd backend
..\.venv\Scripts\python -m unittest tests.test_smoke -v
```

---

## SQLite Database

- **Path**: `seo.db` (root project)
- **Mode**: WAL (Write-Ahead Logging)
- **Tables**: `traffic_campaigns`, `traffic_sessions`, `traffic_actions`

---

## Anti-Patterns (DO NOT DO)

1. ~~`requests.get/post` directly~~ → use `ApiClient`
2. ~~`print()` instead of `log`~~ → use `logging.info/error/debug`
3. Skip type hints → must have
4. File > 500 lines → split
5. ~~Selenium code~~ → use CloakBrowser
6. ~~Playwright~~ → use CloakBrowser (drop-in replacement)
7. Hardcode config → use YAML/JSON config
8. Share SQLite connection between threads
9. Bare `except:` → catch specific exceptions
10. Duplicate proxy logic

---

## Browser Engine: CloakBrowser

CloakBrowser is the **ONLY** browser engine allowed. It's a stealth Chromium that passes every bot detection test.

### Basic Usage

```python
from cloakbrowser import launch

# Basic — headless, default stealth config
browser = launch()
page = browser.new_page()
page.goto("https://example.com")
browser.close()

# With proxy and humanize
browser = launch(
    proxy="http://user:pass@proxy:8080",
    humanize=True,
    headless=False
)
```

### Key Features

| Feature | Usage | Description |
|---------|-------|-------------|
| `humanize=True` | All mouse, keyboard, scroll | Human-like Bézier curves, realistic timing |
| `geoip=True` | Auto-detect timezone from proxy | Requires `pip install cloakbrowser[geoip]` |
| `--fingerprint=seed` | Fixed identity | Same seed = same fingerprint |
| Persistent context | `launch_persistent_context()` | Cookies/localStorage survive restarts |

---

## Available Skills

See `.claude/SKILLS_GUIDE.md` or `docs/ai-context/README.md`
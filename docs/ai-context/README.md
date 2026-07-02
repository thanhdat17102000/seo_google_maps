# SEO Traffic Bot - AI Context Documentation

## Overview

This documentation provides context for AI assistants working on the SEO Traffic Bot project. The tool buffs website traffic by simulating real user behavior through Google search and human-like browsing.

## Quick Start

1. Load `CLAUDE.md` for project overview
2. Load `docs/ai-context/00-PROJECT-IDENTITY.md` for project identity
3. Load `docs/ai-context/01-ARCHITECTURE-OVERVIEW.md` for architecture
4. Load `docs/ai-context/domain/TRAFFIC-FLOW.md` for the main traffic flow

## Documentation Structure

```
docs/ai-context/
├── 00-PROJECT-IDENTITY.md      # Project overview
├── 01-ARCHITECTURE-OVERVIEW.md # System architecture
├── 02-CODING-RULES.md          # Coding standards
├── 03-QUICK-REFERENCE.md       # Quick reference
├── layers/
│   ├── BROWSER-LAYER.md        # CloakBrowser usage
│   ├── API-LAYER.md            # API patterns
│   ├── DATA-ACCESS.md          # Database patterns
│   └── PROXY-LAYER.md          # Proxy integration
└── domain/
    ├── TRAFFIC-FLOW.md         # Main traffic flow
    ├── HUMAN-BEHAVIOR.md       # Human-like actions
    └── PROXY-FLOW.md           # Proxy usage flow
```

## Loading Strategy by Task

| Task Type | Load Order |
|-----------|-----------|
| Bug Fix (browser) | CLAUDE.md → layers/BROWSER-LAYER.md → domain/TRAFFIC-FLOW.md |
| Bug Fix (API) | CLAUDE.md → layers/API-LAYER.md → 03-QUICK-REFERENCE.md |
| New Feature | CLAUDE.md → 01-ARCHITECTURE → layer docs by module |
| Human Behavior | CLAUDE.md → domain/HUMAN-BEHAVIOR.md |
| Proxy/TMProxy | CLAUDE.md → layers/PROXY-LAYER.md → domain/PROXY-FLOW.md |

## Key Files

| Purpose | Path |
|---------|------|
| Main entry | `backend/app/main.py` |
| Traffic API | `backend/app/api/traffic.py` |
| Traffic runner | `backend/app/services/traffic_runner.py` |
| Human behavior | `backend/app/services/human_behavior.py` |
| Google search | `backend/app/services/google_search.py` |
| Website browser | `backend/app/services/website_browser.py` |
| DB models | `backend/app/db/models.py` |
| Repository | `backend/app/db/repository.py` |
| Config | `config.yaml` |

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Start service
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload

# Access dashboard
# http://127.0.0.1:8765
```

## Browser Engine

**CloakBrowser** is the only browser engine allowed. It's a stealth Chromium with:
- Source-level fingerprint patches
- Human-like mouse/keyboard/scroll with `humanize=True`
- Proxy support with geoip auto-detection
- Drop-in replacement for Playwright

```python
from cloakbrowser import launch

browser = launch(
    proxy="http://user:pass@proxy:8080",
    geoip=True,
    humanize=True
)
```
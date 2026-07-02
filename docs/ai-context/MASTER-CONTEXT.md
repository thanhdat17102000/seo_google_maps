# MASTER CONTEXT — SEO Google Search Tool

## Stack
- **Backend**: FastAPI + SQLite (WAL) + SQLModel
- **Browser**: CloakBrowser only (`from cloakbrowser import launch`, `humanize=True`)
- **Human behavior**: Traffic → `CloakHumanSession` (`cloak_human.py`); SEO → `HumanActionEngine` (`human_actions.py`); shared profile → `human_profile.py` — see `domain/HUMAN-BEHAVIOR.md`
- **Traffic orchestration**: `TrafficQueue` singleton (`traffic_queue.py`)
- **SEO orchestration**: `JobQueue` (`job_queue.py`)
- **Proxy**: `VpstttProxyManager` for rotation; pre-flight via `test_proxy_public_ip`

## Key flows
1. **Traffic**: Campaign → queue N sessions → Google home → type keyword → SERP click → browse
2. **SEO**: Campaign → job → keywords loop → CDP Chrome rank check

## API
- Traffic: `/api/traffic/*` — campaigns, sessions, queue, SSE `/events`, stats, export CSV
- Health: `GET /health`
- Settings: `/api/settings/traffic`

## Config
- `config.yaml` + env (`VPSTTT_API_TOKEN`, `APP_API_KEY`)
- Port default: **8767**

## Rules
- Repository pattern for DB; thread-local `get_session()` per thread
- Type hints + `from __future__ import annotations` on all `.py` files

# API-LAYER.md

> **Tier 2 - Layer Pattern** | Load when modifying API endpoints

---

## Traffic API Structure

```
backend/app/api/
├── __init__.py
├── traffic.py          # Main traffic bot API
├── campaigns.py        # Campaign CRUD
├── sessions.py         # Session management
├── actions.py          # Action logging
└── proxy.py            # Proxy management
```

---

## API Endpoints

### Traffic Campaign

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/traffic/campaigns` | Create campaign |
| GET | `/api/traffic/campaigns` | List all campaigns |
| GET | `/api/traffic/campaigns/{id}` | Get campaign detail |
| PUT | `/api/traffic/campaigns/{id}` | Update campaign |
| DELETE | `/api/traffic/campaigns/{id}` | Delete campaign |

### Traffic Session

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/traffic/sessions/start` | Start new session |
| POST | `/api/traffic/sessions/stop` | Stop running session |
| GET | `/api/traffic/sessions` | List sessions |
| GET | `/api/traffic/sessions/{id}` | Get session detail |
| GET | `/api/traffic/sessions/{id}/actions` | Get session actions |

### Dashboard

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/traffic/dashboard` | Dashboard stats |
| GET | `/api/traffic/stats` | Traffic statistics |

---

## Request/Response Patterns

### Create Campaign

```python
# Request
POST /api/traffic/campaigns
{
    "name": "Campaign 1",
    "keyword": "dịch vụ SEO",
    "target_website": "example.com",
    "session_count": 10
}

# Response
{
    "id": 1,
    "name": "Campaign 1",
    "keyword": "dịch vụ SEO",
    "target_website": "example.com",
    "status": "pending",
    "created_at": "2026-06-09T12:00:00Z"
}
```

### Start Session

```python
# Request
POST /api/traffic/sessions/start
{
    "campaign_id": 1
}

# Response
{
    "id": 1,
    "campaign_id": 1,
    "status": "running",
    "proxy_ip": "192.168.1.1",
    "started_at": "2026-06-09T12:00:00Z"
}
```

### Session Response

```python
{
    "id": 1,
    "campaign_id": 1,
    "keyword": "dịch vụ SEO",
    "target_website": "example.com",
    "status": "completed",
    "page_found": true,
    "proxy_ip": "192.168.1.1",
    "started_at": "2026-06-09T12:00:00Z",
    "ended_at": "2026-06-09T12:04:30Z",
    "duration_seconds": 270,
    "actions_count": 25,
    "error_message": null
}
```

---

## API Implementation Pattern

```python
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/traffic", tags=["traffic"])

class CampaignCreate(BaseModel):
    name: str
    keyword: str
    target_website: str
    session_count: int = 1

@router.post("/campaigns")
async def create_campaign(data: CampaignCreate):
    """Create new traffic campaign."""
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.create_campaign(
            name=data.name,
            keyword=data.keyword,
            target_website=data.target_website
        )
        return campaign

@router.post("/sessions/start")
async def start_session(campaign_id: int):
    """Start a new traffic session."""
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.get_campaign(campaign_id)
        if not campaign:
            raise HTTPException(status_code=404, message="Campaign not found")
        
        session = repo.create_session(campaign_id)
        # Start background job
        JobQueue.get().start_traffic_session(session.id)
        
        return session
```

---

## Error Handling

```python
@router.get("/campaigns/{campaign_id}")
async def get_campaign(campaign_id: int):
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.get_campaign(campaign_id)
        if not campaign:
            raise HTTPException(
                status_code=404,
                detail=f"Campaign {campaign_id} not found"
            )
        return campaign
```

---

## Cross-references

- `services/traffic_runner.py` — Core traffic logic
- `services/job_queue.py` — Background job handling
- `db/repository.py` — Data access
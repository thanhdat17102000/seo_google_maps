# DATA-ACCESS.md

> **Tier 2 - Layer Pattern** | Load when modifying database operations

---

## Database Overview

- **Path**: `seo.db` (project root)
- **Mode**: WAL (Write-Ahead Logging)
- **ORM**: SQLModel
- **Access**: Repository pattern

---

## Tables

### traffic_campaigns

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | INTEGER | PK, AUTOINCREMENT | Primary key |
| name | TEXT | NOT NULL | Campaign name |
| keyword | TEXT | NOT NULL | Google search keyword |
| target_website | TEXT | NOT NULL | Target domain |
| session_count | INTEGER | DEFAULT 1 | Number of sessions to run |
| status | TEXT | DEFAULT 'pending' | pending/active/paused/completed |
| created_at | DATETIME | DEFAULT NOW | Creation timestamp |
| updated_at | DATETIME | AUTO | Last update |

### traffic_sessions

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | INTEGER | PK, AUTOINCREMENT | Primary key |
| campaign_id | INTEGER | FK | Reference to campaign |
| proxy_ip | TEXT | NULLABLE | Proxy IP used |
| status | TEXT | DEFAULT 'pending' | pending/running/completed/failed |
| page_found | BOOLEAN | DEFAULT FALSE | Target found in Google |
| started_at | DATETIME | NULLABLE | Session start time |
| ended_at | DATETIME | NULLABLE | Session end time |
| duration_seconds | INTEGER | NULLABLE | Total duration |
| actions_count | INTEGER | DEFAULT 0 | Human actions performed |
| error_message | TEXT | NULLABLE | Error if failed |
| created_at | DATETIME | DEFAULT NOW | Creation timestamp |

### traffic_actions

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | INTEGER | PK, AUTOINCREMENT | Primary key |
| session_id | INTEGER | FK, NOT NULL | Reference to session |
| action_type | TEXT | NOT NULL | scroll/click/hover/navigate/pause |
| target_element | TEXT | NULLABLE | Element selector |
| x | INTEGER | NULLABLE | Mouse X coordinate |
| y | INTEGER | NULLABLE | Mouse Y coordinate |
| metadata | TEXT | NULLABLE | JSON additional data |
| timestamp | DATETIME | DEFAULT NOW | Action timestamp |

---

## Repository Pattern

All database operations go through `Repository`:

```python
from app.db.repository import Repository, get_session

with get_session() as session:
    repo = Repository(session)
    
    # Create
    campaign = repo.create_campaign(
        name="Campaign 1",
        keyword="SEO service",
        target_website="example.com"
    )
    
    # Read
    campaign = repo.get_campaign(1)
    campaigns = repo.list_campaigns(status="active")
    
    # Update
    repo.update_campaign(1, status="completed")
    
    # Delete
    repo.delete_campaign(1)
```

---

## Repository Methods

### Campaigns

```python
class Repository:
    def create_campaign(self, *, name: str, keyword: str, target_website: str) -> TrafficCampaign:
        """Create new campaign."""
        
    def get_campaign(self, campaign_id: int) -> Optional[TrafficCampaign]:
        """Get campaign by ID."""
        
    def list_campaigns(self, *, status: Optional[str] = None, limit: int = 100) -> List[TrafficCampaign]:
        """List campaigns with optional filter."""
        
    def update_campaign(self, campaign_id: int, **kwargs) -> Optional[TrafficCampaign]:
        """Update campaign fields."""
        
    def delete_campaign(self, campaign_id: int) -> bool:
        """Delete campaign."""
```

### Sessions

```python
class Repository:
    def create_session(self, *, campaign_id: int) -> TrafficSession:
        """Create new session."""
        
    def get_session(self, session_id: int) -> Optional[TrafficSession]:
        """Get session by ID."""
        
    def list_sessions(self, *, campaign_id: Optional[int] = None, status: Optional[str] = None, limit: int = 100) -> List[TrafficSession]:
        """List sessions with filters."""
        
    def update_session(self, session_id: int, **kwargs) -> Optional[TrafficSession]:
        """Update session fields."""
        
    def mark_session_running(self, session_id: int, proxy_ip: str) -> None:
        """Mark session as running with proxy."""
        
    def mark_session_completed(self, session_id: int, *, actions_count: int) -> None:
        """Mark session as completed."""
        
    def mark_session_failed(self, session_id: int, *, error: str) -> None:
        """Mark session as failed."""
```

### Actions

```python
class Repository:
    def log_action(self, *, session_id: int, action_type: str, target_element: Optional[str] = None, x: Optional[int] = None, y: Optional[int] = None, metadata: Optional[str] = None) -> TrafficAction:
        """Log an action for a session."""
        
    def list_actions(self, *, session_id: int, limit: int = 500) -> List[TrafficAction]:
        """List actions for a session."""
```

---

## Thread Safety

- Each thread gets its own connection via `get_session()`
- Use `threading.Lock()` for write operations
- WAL mode enables concurrent reads

```python
from threading import Lock

_write_lock = Lock()

def safe_write(data):
    with _write_lock:
        session.execute(write_query)
```

---

## Query Examples

```sql
-- Active campaigns
SELECT * FROM traffic_campaigns WHERE status = 'active';

-- Running sessions
SELECT * FROM traffic_sessions WHERE status = 'running';

-- Session with actions
SELECT s.*, COUNT(a.id) as action_count 
FROM traffic_sessions s 
LEFT JOIN traffic_actions a ON s.id = a.session_id 
GROUP BY s.id;

-- Recent failed sessions
SELECT * FROM traffic_sessions 
WHERE status = 'failed' 
ORDER BY created_at DESC 
LIMIT 10;
```
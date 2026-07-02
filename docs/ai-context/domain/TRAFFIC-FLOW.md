# TRAFFIC-FLOW.md

> **Tier 3 - Domain Knowledge** | Load when debugging traffic flow issues

---

## Traffic Bot Flow Overview

The traffic bot simulates real user behavior to drive traffic to a target website:

1. User provides `keyword` + `target_website`
2. Bot searches Google for the keyword
3. Bot scrolls through results and clicks on the target website
4. Bot browses the target website for 3-4 minutes with human-like actions

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           TRAFFIC BOT FLOW                              │
└─────────────────────────────────────────────────────────────────────────┘

INPUT: keyword="dịch vụ SEO", target_website="example.com"

     │
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  PHASE 1: GOOGLE SEARCH                                                │
│                                                                         │
│  1.1 Launch CloakBrowser with proxy (VPSTTT)                           │
│  1.2 Navigate to google.com/search?q={keyword}                          │
│  1.3 Wait for results to load                                          │
│  1.4 Random delay 2-5s before scrolling                                 │
│                                                                         │
│  1.5 SCROLL & FIND WEBSITE:                                             │
│      ├─ Scroll down ~400px                                             │
│      ├─ Wait 2-4s for content to load                                  │
│      ├─ Check for links containing target_website                      │
│      ├─ If FOUND → click link → Phase 2                                │
│      └─ If NOT FOUND → go to next page → repeat                       │
│                                                                         │
│  1.6 If not found after max_pages:                                     │
│      → Log "target_not_found"                                         │
│      → Mark session failed                                             │
└─────────────────────────────────────────────────────────────────────────┘
     │
     │ [Click on target website]
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  PHASE 2: BROWSER TARGET WEBSITE (3-4 minutes)                         │
│                                                                         │
│  2.1 Wait for page load (networkidle or 10s timeout)                    │
│  2.2 Random delay 3-5s before starting interactions                     │
│                                                                         │
│  2.3 HUMAN-LIKE ACTIONS (loop for 3-4 minutes):                       │
│      │                                                                  │
│      ├─ Scroll 200-500px                                               │
│      ├─ Wait 3-8s (random)                                             │
│      ├─ Hover on random element (1-3s hold)                           │
│      ├─ Maybe click internal link (30% chance)                         │
│      ├─ Scroll back up slightly (10% chance)                          │
│      ├─ Highlight random text (10% chance)                             │
│      └─ Every 30-45s: simulate "reading pause" (10-30s)                │
│                                                                         │
│  2.4 Log all actions to traffic_actions table                          │
└─────────────────────────────────────────────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  PHASE 3: SESSION COMPLETION                                            │
│                                                                         │
│  3.1 Mark session status = 'completed'                                 │
│  3.2 Record duration, actions_count                                     │
│  3.3 Close browser gracefully                                           │
│  3.4 Release proxy back to pool                                        │
│  3.5 Wait 30-120s before next session (anti-bot)                       │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## State Transitions

```
traffic_sessions.status:
    pending → running → completed
                     ↘ failed
```

---

## Key Code Locations

| Step | File | Function |
|------|------|----------|
| Campaign create | `api/traffic.py` | `create_campaign()` |
| Session start | `api/traffic.py` | `start_session()` |
| Traffic runner | `services/traffic_runner.py` | `TrafficRunner.run()` |
| Google search | `services/google_search.py` | `search_and_find_target()` |
| Website browse | `services/website_browser.py` | `browse_website()` |
| Human actions | `services/human_behavior.py` | `HumanBehaviorEngine` |
| Proxy get | `proxy/vpsttt_manager.py` | `VpstttManager.get_proxy()` |

---

## Edge Cases

| Scenario | Handling |
|----------|----------|
| **Target not found** | Log error, mark session failed after max_pages |
| **Google block/CAPTCHA** | Log captcha_blocked, pause session, try different proxy |
| **Proxy fail** | Get new proxy, retry |
| **Browser crash** | Log error, mark session failed, cleanup |
| **Network timeout** | Retry once, then mark failed |
| **Page load timeout** | Continue with human actions, log warning |

---

## Session Tracking

Each session records:
- `started_at`: Session start timestamp
- `ended_at`: Session end timestamp
- `duration_seconds`: Total duration
- `page_found`: Whether target was found in Google
- `actions_count`: Number of human-like actions performed
- `proxy_ip`: Proxy IP used for this session

---

## Debugging

```bash
# View recent sessions
sqlite3 seo.db "SELECT id, keyword, status, duration_seconds, actions_count 
FROM traffic_sessions ORDER BY created_at DESC LIMIT 20"

# View session actions
sqlite3 seo.db "SELECT * FROM traffic_actions WHERE session_id = ?"

# Check active sessions
sqlite3 seo.db "SELECT * FROM traffic_sessions WHERE status = 'running'"
```
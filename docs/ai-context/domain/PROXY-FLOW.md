# PROXY-FLOW.md

> **Tier 3 - Domain Knowledge** | Load when debugging proxy issues

---

## Proxy Integration

Traffic Bot uses VPSTTT proxy service to rotate IP addresses for each session.

## Proxy Flow

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           PROXY FLOW                                    │
└─────────────────────────────────────────────────────────────────────────┘

Session Start
     │
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 1. GET PROXY FROM VPSTTT                                                │
│    vpsttt_manager.get_proxy()                                          │
│    → Returns: {"server": "http://ip:port", "username": "xxx", ...}      │
└─────────────────────────────────────────────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 2. LAUNCH BROWSER WITH PROXY                                            │
│                                                                         │
│    from cloakbrowser import launch                                      │
│                                                                         │
│    browser = launch(                                                    │
│        proxy=f"http://{username}:{password}@{server}",                  │
│        geoip=True,              # Match timezone to proxy IP            │
│        humanize=True                                                    │
│    )                                                                    │
└─────────────────────────────────────────────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 3. USE PROXY FOR SESSION                                                │
│    → All browser traffic routes through proxy                          │
│    → Google sees proxy IP, not real IP                                 │
│    → Geo-location matches proxy location                              │
└─────────────────────────────────────────────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 4. RELEASE PROXY (session end)                                          │
│    vpsttt_manager.release_proxy(proxy_id)                               │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## VPSTTT Manager

```python
from app.proxy.vpsttt_manager import VpstttManager

manager = VpstttManager(api_token="your-token")

# Get a proxy for session
proxy = manager.get_proxy(proxy_id=1)
# Returns: {"server": "...", "username": "...", "password": "..."}

# Release when done
manager.release_proxy(proxy_id=1)
```

## Proxy Configuration

In `config.yaml`:

```yaml
vpsttt:
  enabled: true
  api_token: "your-api-token-here"
  proxy_id: 1  # Default proxy to use

# Or multiple proxies
vpsttt:
  enabled: true
  api_token: "your-api-token-here"
  proxies:
    - id: 1
      name: "US Proxy"
    - id: 2
      name: "VN Proxy"
```

---

## GeoIP Auto-Detection

CloakBrowser can auto-detect timezone/locale from proxy IP:

```python
browser = launch(
    proxy="http://user:pass@proxy:8080",
    geoip=True,  # Requires: pip install cloakbrowser[geoip]
)
```

This automatically:
- Sets browser timezone to match proxy location
- Sets locale appropriately
- Spoofs WebRTC IP to prevent leaks

---

## Proxy Failover

If a proxy fails:

1. Log error with proxy details
2. Attempt to get new proxy
3. Retry session with new proxy
4. If all proxies fail, mark session as failed

```python
async def run_with_proxy_fallback(self):
    proxies = self.manager.get_available_proxies()
    
    for proxy in proxies:
        try:
            browser = launch(proxy=proxy["server"], geoip=True)
            await self.run_session(browser)
            return True
        except Exception as e:
            logger.warning(f"Proxy failed: {proxy['id']} - {e}")
            continue
    
    logger.error("All proxies exhausted")
    return False
```

---

## Key Code Locations

| Component | File | Function |
|-----------|------|----------|
| VPSTTT Manager | `proxy/vpsttt_manager.py` | `VpstttManager` |
| Proxy Rotation | `proxy/proxy_rotator.py` | `ProxyRotator` |
| Browser Launch | `services/traffic_runner.py` | `_launch_browser()` |

---

## Testing Proxy

```bash
# Check VPSTTT API
curl -H "Authorization: Bearer YOUR_TOKEN" \
  https://api.vpsttt.vn/proxies

# Test proxy connection
python -c "
from cloakbrowser import launch
browser = launch(proxy='http://user:pass@proxy:port')
page = browser.new_page()
page.goto('https://api.ipify.org')
print(page.content())
browser.close()
"
```
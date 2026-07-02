# PROXY-LAYER.md

> **Tier 2 - Layer Pattern** | Load when modifying proxy integration

---

## Proxy Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        PROXY LAYER                                     │
└─────────────────────────────────────────────────────────────────────────┘

┌─────────────────┐         ┌─────────────────┐         ┌─────────────────┐
│  Traffic Runner │ ───────▶│  Proxy Rotator  │ ───────▶│   VPSTTT API    │
│                 │         │                 │         │                 │
│  Uses proxy for │         │  Manages proxy  │         │  Gets real IP   │
│  browser launch │         │  rotation       │         │  proxies        │
└─────────────────┘         └─────────────────┘         └─────────────────┘
         │                           │                           │
         │                           │                           │
         ▼                           ▼                           ▼
┌─────────────────┐         ┌─────────────────┐         ┌─────────────────┐
│   CloakBrowser  │         │  Proxy Pool     │         │  Proxy Server   │
│                 │         │                 │         │                 │
│  Routes traffic │         │  Tracks proxy   │         │  Residential IP │
│  through proxy  │         │  availability   │         │  (VPSTTT)       │
└─────────────────┘         └─────────────────┘         └─────────────────┘
```

---

## VPSTTT Manager

```python
from app.proxy.vpsttt_manager import VpstttManager

# Initialize
manager = VpstttManager(
    api_token="your-api-token",
    base_url="https://api.vpsttt.vn"
)

# Get proxy
proxy = manager.get_proxy(proxy_id=1)
# Returns: {
#     "id": 1,
#     "server": "103.123.456.789",
#     "port": 8080,
#     "username": "user123",
#     "password": "pass456"
# }

# Build proxy URL
proxy_url = manager.build_proxy_url(proxy)
# Returns: "http://user123:pass456@103.123.456.789:8080"

# Release proxy
manager.release_proxy(proxy_id=1)
```

---

## Proxy Rotator

```python
from app.proxy.proxy_rotator import ProxyRotator

rotator = ProxyRotator(manager)

# Get next proxy (round-robin or random)
proxy = rotator.get_next_proxy()

# Check proxy health
is_healthy = rotator.is_proxy_healthy(proxy)

# Mark proxy as bad
rotator.mark_proxy_bad(proxy_id)
```

---

## Integration with CloakBrowser

```python
from cloakbrowser import launch
from app.proxy.vpsttt_manager import VpstttManager

manager = VpstttManager(api_token="token")

def launch_browser_with_proxy():
    proxy = manager.get_proxy(proxy_id=1)
    
    proxy_url = f"http://{proxy['username']}:{proxy['password']}@{proxy['server']}:{proxy['port']}"
    
    browser = launch(
        proxy=proxy_url,
        geoip=True,  # Match timezone to proxy location
        humanize=True
    )
    
    return browser, proxy

def close_browser(browser, proxy):
    browser.close()
    manager.release_proxy(proxy["id"])
```

---

## Configuration

```yaml
# config.yaml
vpsttt:
  enabled: true
  api_token: "your-api-token"
  base_url: "https://api.vpsttt.vn"
  proxies:
    - id: 1
      name: "Default"
      country: "VN"
    - id: 2
      name: "US Proxy"
      country: "US"
```

---

## Error Handling

```python
class ProxyError(Exception):
    """Base proxy error."""
    pass

class ProxyExhaustedError(ProxyError):
    """All proxies unavailable."""
    pass

class ProxyAuthError(ProxyError):
    """Proxy authentication failed."""
    pass

async def get_proxy_with_fallback():
    proxies = [1, 2, 3]  # Proxy IDs
    
    for proxy_id in proxies:
        try:
            proxy = manager.get_proxy(proxy_id)
            # Test proxy
            if await test_proxy(proxy):
                return proxy
            else:
                manager.mark_bad(proxy_id)
        except ProxyAuthError:
            logger.error(f"Auth failed for proxy {proxy_id}")
            continue
    
    raise ProxyExhaustedError("All proxies failed")
```

---

## Health Check

```python
async def test_proxy(proxy):
    """Test if proxy is working."""
    try:
        browser = launch(
            proxy=build_proxy_url(proxy),
            headless=True
        )
        page = browser.new_page()
        page.goto("https://api.ipify.org", timeout=10000)
        ip = page.inner_text("body")
        browser.close()
        return True
    except Exception as e:
        logger.warning(f"Proxy test failed: {e}")
        return False
```

---

## Cross-references

- `services/traffic_runner.py` — Uses proxy for browser launch
- `services/google_search.py` — Browser with proxy for search
- `domain/PROXY-FLOW.md` — Full proxy flow documentation
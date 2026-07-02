# BROWSER-LAYER.md

> **Tier 2 - Layer Pattern** | Load when modifying browser automation

---

## Browser Engine: CloakBrowser

**CloakBrowser** is the **ONLY** browser engine allowed. It's a stealth Chromium with source-level fingerprint patches.

### Why CloakBrowser?

| Feature | Playwright | CloakBrowser |
|---------|------------|--------------|
| reCAPTCHA v3 score | 0.1 (bot) | **0.9** (human) |
| Cloudflare Turnstile | Fail | **Pass** |
| Patch level | None | **C++ source** |
| Survives Chrome updates | Breaks often | **Yes** |

---

## Basic Usage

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

---

## Launch Options

```python
# All options
browser = launch(
    # Browser visibility
    headless=True,           # Show browser window? Default: True
    
    # Proxy
    proxy="http://user:pass@proxy:8080",  # HTTP proxy with auth
    proxy="socks5://user:pass@proxy:1080",  # SOCKS5 proxy
    
    # GeoIP
    geoip=True,              # Auto-detect timezone from proxy IP
    timezone="America/New_York",  # Explicit timezone
    locale="en-US",          # Browser locale
    
    # Human-like behavior
    humanize=True,           # Human-like mouse, keyboard, scroll
    human_preset="default", # or "careful" (slower)
    
    # Fingerprint
    args=["--fingerprint=12345"],  # Fixed seed for consistent fingerprint
    
    # Stealth
    stealth_args=True,       # Apply default stealth args (default: True)
    args=["--disable-gpu"],  # Extra Chrome args
    
    # Extensions
    extension_paths=["./my-extension"],  # Load Chrome extensions
)
```

---

## Page Operations

```python
page = browser.new_page()

# Navigation
page.goto("https://example.com")  # Navigate to URL
page.go_back()                    # Go back
page.go_forward()                 # Go forward
page.reload()                     # Reload page

# Content
html = page.content()            # Get full HTML
title = page.title()             # Get page title
url = page.url                   # Current URL

# Interaction
page.click("selector")          # Click element
page.fill("input#search", "text")  # Fill input
page.type("input#search", "text")  # Type with delays
page.hover("selector")          # Hover over element
page.focus("selector")          # Focus element

# Keyboard
page.press("body", "Enter")      # Press key
page.keyboard.type("hello")     # Type text

# Mouse
page.mouse.move(x, y)           # Move mouse
page.mouse.click(x, y)          # Click at position
page.mouse.wheel(0, 500)       # Scroll

# JavaScript
page.evaluate("window.scrollBy(0, 500)")  # Execute JS

# Waiting
page.wait_for_selector("selector")       # Wait for element
page.wait_for_load_state("networkidle") # Wait for network idle
```

---

## Persistent Context

Use persistent context for cookies/localStorage persistence:

```python
from cloakbrowser import launch_persistent_context

# First run — creates profile
ctx = launch_persistent_context("./my-profile", humanize=True)
page = ctx.new_page()
page.goto("https://example.com")
ctx.close()  # Profile saved

# Next run — cookies restored automatically
ctx = launch_persistent_context("./my-profile", humanize=True)
```

---

## Error Handling

```python
try:
    page.goto("https://example.com", timeout=30000)
except Exception as e:
    logger.error(f"Navigation failed: {e}")
    # Handle error - retry or mark failed
```

---

## Anti-Patterns

1. **Don't use Playwright directly** — use CloakBrowser
2. **Don't use Selenium** — removed
3. **Don't skip `humanize=True`** — always enable for human-like behavior
4. **Don't forget cleanup** — always call `browser.close()`
5. **Don't hardcode proxy** — use config/VpstttManager

---

## Cross-references

- `services/traffic_runner.py` — Main browser usage
- `services/google_search.py` — Google search navigation
- `services/website_browser.py` — Target website browsing
- `proxy/vpsttt_manager.py` — Proxy management
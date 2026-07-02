# 00-PROJECT-IDENTITY.md

> **Tier 1 - Core Context** | Project identity and overview

---

## Project Name

**SEO Traffic Bot** - Traffic automation tool for website promotion

## Purpose

Buff lượt truy cập website bằng cách giả lập người thật:
1. Search Google với keyword
2. Tìm và click vào website target
3. Duyệt website trong 3-4 phút với hành vi human-like

## Core Features

| Feature | Description |
|---------|-------------|
| **Google Search** | Tự động search và scroll để tìm website target |
| **Website Detection** | Tìm link chứa target domain trong kết quả Google |
| **Human-like Browsing** | Scroll, click, hover, highlight với timing tự nhiên |
| **Proxy Rotation** | Xoay IP qua VPSTTT cho mỗi session |
| **Session Tracking** | Ghi log chi tiết các actions trong session |

## Technology Stack

| Component | Technology |
|-----------|------------|
| Browser | CloakBrowser (stealth Chromium) |
| Backend | FastAPI + Uvicorn |
| Database | SQLModel + SQLite (WAL mode) |
| Proxy | VPSTTT API |
| UI | Jinja2 templates |

## Browser Engine

**CloakBrowser** - Stealth Chromium with source-level fingerprint patches

```python
from cloakbrowser import launch

# Basic usage
browser = launch(humanize=True, headless=False)
page = browser.new_page()
page.goto("https://example.com")
browser.close()
```

Key features:
- `humanize=True` - Human-like mouse curves, keyboard timing, scroll patterns
- `geoip=True` - Auto-detect timezone from proxy IP
- `--fingerprint=seed` - Fixed identity for consistent fingerprint
# 02-CODING-RULES.md

> **Tier 1 - Core Context** | Coding standards and patterns

---

## Python Standards

### Required Imports

Every `.py` file must have:

```python
from __future__ import annotations

import logging
from typing import Optional
```

### Type Hints

**MANDATORY** for all function parameters and returns:

```python
# Good
def search_google(keyword: str, proxy: str) -> Optional[str]:
    ...

# Bad
def search_google(keyword, proxy):
    ...
```

### Keyword-Only Arguments

Use `*` for keyword-only arguments in repository methods:

```python
def get_session(self, session_id: int, *, include_actions: bool = False) -> Optional[Session]:
    ...
```

---

## Logging

Use Python's `logging` module - **NEVER** `print()`:

```python
import logging

logger = logging.getLogger(__name__)

def my_function():
    logger.info("Starting operation")
    logger.debug("Debug info: %s", value)
    logger.warning("Warning: %s", warning)
    logger.error("Error: %s", error)
```

---

## Error Handling

**NEVER** use bare `except:`:

```python
# Good
try:
    result = risky_operation()
except ValueError as e:
    logger.error("Invalid value: %s", e)
    raise
except Exception as e:
    logger.exception("Unexpected error: %s", e)

# Bad
try:
    result = risky_operation()
except:
    pass
```

---

## Browser Usage (CloakBrowser ONLY)

**DO NOT use Playwright or Selenium** - use CloakBrowser exclusively:

```python
from cloakbrowser import launch

# Basic launch
browser = launch(humanize=True)

# With proxy
browser = launch(
    proxy="http://user:pass@proxy:8080",
    geoip=True,
    humanize=True,
    headless=False
)

# Persistent context
ctx = launch_persistent_context("./profile-dir", humanize=True)
page = ctx.new_page()
```

---

## File Organization

| Rule | Description |
|------|-------------|
| **Max 500 lines** | Split files larger than 500 lines |
| **One class per file** | Service classes in separate files |
| **Repository pattern** | All DB operations via repository |

---

## Thread Safety

- Use `threading.Lock()` for write operations
- SQLite in WAL mode for concurrent reads
- Never share SQLite connection between threads

---

## Configuration

Load config from YAML - **NEVER** hardcode:

```python
from app.config import settings

# Good
browser = launch(headless=settings.browser.headless)

# Bad
browser = launch(headless=False)
```

---

## Anti-Patterns Summary

| DON'T | DO |
|-------|-----|
| `requests.get()` | Use `ApiClient` |
| `print()` | Use `logging` |
| Skip type hints | Always add types |
| Selenium code | Use CloakBrowser |
| Hardcode config | Use `config.yaml` |
| Share SQLite conn | Use `get_session()` |
| Bare `except:` | Catch specific exceptions |
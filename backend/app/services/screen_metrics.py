"""Detect screen / work area so browser window fits the display."""

from __future__ import annotations

import logging
import sys

logger = logging.getLogger(__name__)

# Approximate outer chrome: title bar + tabs + address bar (Windows Chromium).
BROWSER_CHROME_HEIGHT = 96


def get_work_area() -> tuple[int, int]:
    """Return usable desktop size (width, height), excluding taskbar when possible."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [
                    ("left", wintypes.LONG),
                    ("top", wintypes.LONG),
                    ("right", wintypes.LONG),
                    ("bottom", wintypes.LONG),
                ]

            rect = RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                width = int(rect.right - rect.left)
                height = int(rect.bottom - rect.top)
                if width > 0 and height > 0:
                    return width, height
            width = int(ctypes.windll.user32.GetSystemMetrics(0))
            height = int(ctypes.windll.user32.GetSystemMetrics(1))
            if width > 0 and height > 0:
                return width, height
        except Exception as exc:
            logger.debug("Windows work area detection failed: %s", exc)

    return 1920, 1080


def pick_viewport_size(
    *,
    preferred_widths: list[int],
    preferred_heights: list[int],
    margin: int = 12,
) -> dict[str, int]:
    """Pick a viewport that fits on screen; outer window height = viewport + chrome."""
    work_w, work_h = get_work_area()
    max_outer_w = max(800, work_w - margin)
    max_outer_h = max(600, work_h - margin)
    max_viewport_h = max(480, max_outer_h - BROWSER_CHROME_HEIGHT)
    max_viewport_w = max(800, max_outer_w)

    widths = [w for w in preferred_widths if w <= max_viewport_w]
    heights = [h for h in preferred_heights if h <= max_viewport_h]
    if not widths:
        fallback_w = min(preferred_widths or [1280])
        widths = [min(fallback_w, max_viewport_w)]
    if not heights:
        fallback_h = min(preferred_heights or [720])
        heights = [min(fallback_h, max_viewport_h)]

    import random

    return {
        "width": random.choice(widths),
        "height": random.choice(heights),
    }


def outer_window_size(viewport: dict[str, int]) -> tuple[int, int]:
    """Map content viewport to --window-size (includes browser chrome)."""
    return viewport["width"], viewport["height"] + BROWSER_CHROME_HEIGHT

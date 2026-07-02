"""Sync human-like actions for CloakBrowser page (Playwright-compatible API)."""

from __future__ import annotations

import logging
import random
import time
from typing import Any, Callable, Optional

from app.config import settings
from app.services.content_filters import is_skipped_listicle
from app.services.human_profile import HumanizationProfile

logger = logging.getLogger(__name__)

LogFn = Callable[..., None]


def human_pause(min_s: float = 0.4, max_s: float = 1.2) -> None:
    time.sleep(random.uniform(min_s, max_s))



def human_click_element(page: Any, element: Any, *, fast: bool = True) -> bool:
    """Move mouse to element with slight offset, then click."""
    try:
        box = element.bounding_box()
        if not box or box.get("width", 0) <= 0:
            element.click()
            return True
        x = box["x"] + box["width"] * random.uniform(0.2, 0.8)
        y = box["y"] + box["height"] * random.uniform(0.25, 0.75)
        if fast:
            _move_mouse_fast(page, int(x), int(y))
            human_pause(0.03, 0.1)
        else:
            _move_mouse_steps(page, int(x), int(y))
            human_pause(0.12, 0.55)
        page.mouse.click(int(x), int(y))
        return True
    except Exception:
        try:
            element.click()
            return True
        except Exception:
            return False


def human_click_selector(page: Any, selector: str) -> bool:
    element = page.query_selector(selector)
    if not element:
        return False
    return human_click_element(page, element)


def _move_mouse_steps(page: Any, target_x: int, target_y: int) -> None:
    """Move mouse in uneven steps (pseudo-Bézier) toward target."""
    viewport = page.viewport_size or {"width": 1920, "height": 1080}
    start_x = random.randint(int(viewport["width"] * 0.3), int(viewport["width"] * 0.7))
    start_y = random.randint(int(viewport["height"] * 0.2), int(viewport["height"] * 0.5))
    steps = random.randint(6, 18)
    for i in range(1, steps + 1):
        t = i / steps
        curve = t * t * (3 - 2 * t)
        jitter_x = random.uniform(-8, 8)
        jitter_y = random.uniform(-6, 6)
        x = int(start_x + (target_x - start_x) * curve + jitter_x)
        y = int(start_y + (target_y - start_y) * curve + jitter_y)
        page.mouse.move(x, y)
        time.sleep(random.uniform(0.012, 0.055))


def _move_mouse_fast(page: Any, target_x: int, target_y: int) -> None:
    """Short path to target — for text selection / reading scans."""
    try:
        page.mouse.move(target_x, target_y)
    except Exception:
        _move_mouse_steps(page, target_x, target_y)
        return
    time.sleep(random.uniform(0.015, 0.045))


def _drag_select_fast(page: Any, sx: int, sy: int, ex: int, ey: int) -> None:
    """Quick horizontal drag-select (skimming a line of text)."""
    _move_mouse_fast(page, sx, sy)
    time.sleep(random.uniform(0.02, 0.05))
    page.mouse.down()
    steps = random.randint(2, 5)
    for i in range(1, steps + 1):
        t = i / steps
        mx = int(sx + (ex - sx) * t + random.uniform(-1, 1))
        my = int(sy + (ey - sy) * t + random.uniform(-1, 1))
        page.mouse.move(mx, my)
        time.sleep(random.uniform(0.004, 0.012))
    page.mouse.up()


def human_type_text(page: Any, text: str) -> None:
    """Type keyword quickly with light human variance (no long thinking pauses)."""
    for i, char in enumerate(text):
        if char.isalpha() and random.random() < 0.012:
            wrong = random.choice("abcdefghijklmnopqrstuvwxyz")
            page.keyboard.type(wrong, delay=random.randint(20, 45))
            time.sleep(random.uniform(0.03, 0.08))
            page.keyboard.press("Backspace")
            time.sleep(random.uniform(0.02, 0.06))

        if char == " ":
            page.keyboard.press("Space")
            time.sleep(random.uniform(0.03, 0.09))
        elif char == "\n":
            page.keyboard.press("Enter")
            time.sleep(random.uniform(0.04, 0.1))
        else:
            delay = random.randint(18, 55)
            if random.random() < 0.08:
                delay = random.randint(55, 95)
            page.keyboard.type(char, delay=delay)
            time.sleep(random.uniform(0.008, 0.035))

        if i > 0 and i % random.randint(5, 9) == 0 and random.random() < 0.12:
            time.sleep(random.uniform(0.06, 0.18))


def human_scroll_exploration(page: Any, rounds: int = 2) -> None:
    engine = CloakHumanSession(page)
    engine.explore_page(intensity="medium", max_actions=max(rounds * 2, 3))


def get_search_box(page: Any) -> Optional[Any]:
    return page.query_selector('textarea[name="q"], input[name="q"]')


class CloakHumanSession:
    """Weighted-random human browsing on a sync CloakBrowser page."""

    _CLICKABLE_SELECTORS = (
        "a[href]:not([href^='javascript'])",
        "button:not([disabled])",
        "[role='button']",
        "input[type='submit']",
        ".btn",
        "nav a",
        "article a",
    )
    _TEXT_SELECTORS = ("p", "span", "h1", "h2", "h3", "h4", "li", "td", "blockquote")

    def __init__(
        self,
        page: Any,
        *,
        log_action: Optional[LogFn] = None,
        profile: Optional[HumanizationProfile] = None,
    ) -> None:
        self.page = page
        self.log_action = log_action
        self.profile = profile
        self.action_count = 0
        self._last_idle = time.time()
        self._nav_depth = 0

    def _page_visible(self) -> bool:
        try:
            return bool(self.page.evaluate("() => !document.hidden"))
        except Exception:
            return True

    def _log(self, action_type: str, **metadata: Any) -> None:
        self.action_count += 1
        if self.log_action:
            self.log_action(action_type=action_type, metadata=metadata)

    def _maybe(self, probability: float) -> bool:
        return random.random() < probability

    def _viewport(self) -> dict[str, int]:
        return self.page.viewport_size or {"width": 1920, "height": 1080}

    def _scroll_metrics(self) -> dict[str, float]:
        try:
            return self.page.evaluate(
                """() => ({
                    scrollY: window.scrollY || 0,
                    scrollHeight: document.documentElement.scrollHeight || 0,
                    clientHeight: window.innerHeight || 0
                })"""
            ) or {"scrollY": 0, "scrollHeight": 0, "clientHeight": 800}
        except Exception:
            return {"scrollY": 0, "scrollHeight": 2000, "clientHeight": 800}

    def _is_fast_mode(self) -> bool:
        return settings.traffic_bot.human_speed != "careful"

    def scroll_chunk(self, *, direction: Optional[str] = None) -> None:
        if not self._page_visible():
            return
        fast = self._is_fast_mode()
        metrics = self._scroll_metrics()
        max_down = max(0, metrics["scrollHeight"] - metrics["clientHeight"] - metrics["scrollY"])
        max_up = metrics["scrollY"]
        if direction is None:
            if max_up > 120 and self._maybe(0.08 if fast else 0.2):
                direction = "up"
            else:
                direction = "down"

        prof = self.profile
        if fast:
            dist_min = prof.scroll_distance_min if prof else 120
            dist_max = prof.scroll_distance_max if prof else 320
        else:
            dist_min = prof.scroll_distance_min if prof else 80
            dist_max = prof.scroll_distance_max if prof else 520

        if direction == "up" and max_up > 0:
            distance = -random.randint(dist_min, min(dist_max, int(max_up)))
        elif direction == "down" and max_down > 0:
            distance = random.randint(dist_min, min(dist_max, int(max_down) + 1))
        else:
            distance = random.randint(dist_min, dist_max) * (1 if direction != "up" else -1)

        bursts = 1 if fast else random.randint(1, 3)
        step = int(distance / bursts)
        for _ in range(bursts):
            behavior = "auto" if fast else ("smooth" if self._maybe(0.72) else "auto")
            self.page.evaluate(
                f"window.scrollBy({{ top: {step}, behavior: '{behavior}' }})"
            )
            time.sleep(random.uniform(0.01, 0.04) if fast else random.uniform(0.08, 0.22))
        self._log("scroll", distance=distance, direction=direction, bursts=bursts)
        if fast:
            time.sleep(random.uniform(0.02, 0.07))
        else:
            pause_min = prof.scroll_pause_min if prof else 0.6
            pause_max = prof.scroll_pause_max if prof else 3.2
            human_pause(pause_min, pause_max)

    def scroll_to_bottom(self) -> None:
        """Scroll down in uneven chunks like a reader scanning the page."""
        metrics = self._scroll_metrics()
        remaining = metrics["scrollHeight"] - metrics["clientHeight"] - metrics["scrollY"]
        if remaining <= 40:
            if self._maybe(0.4):
                self.scroll_chunk(direction="up")
            return

        chunks = random.randint(3, 9)
        for _ in range(chunks):
            metrics = self._scroll_metrics()
            remaining = metrics["scrollHeight"] - metrics["clientHeight"] - metrics["scrollY"]
            if remaining <= 20:
                break
            if self._maybe(random.uniform(0.08, 0.2)):
                self.idle_reading(short=True)
            if self._maybe(random.uniform(0.15, 0.35)):
                self.move_mouse_randomly()
            self.scroll_chunk(direction="down")
            if self._maybe(random.uniform(0.1, 0.22)):
                self._do_highlight_action()

        self._log("scroll_to_bottom", chunks=chunks)

    def explore_serp_page(self) -> None:
        """Fast SERP scan: nudge mouse then steady scroll to expose results + pagination."""
        vp = self._viewport()
        x = random.randint(int(vp["width"] * 0.28), int(vp["width"] * 0.72))
        y = random.randint(int(vp["height"] * 0.22), int(vp["height"] * 0.42))
        _move_mouse_fast(self.page, x, y)
        time.sleep(random.uniform(0.04, 0.1))
        self._log("serp_mouse_nudge", x=x, y=y)

        chunk_px = random.randint(200, 280)
        step_pause = random.uniform(0.07, 0.13)
        scroll_count = random.randint(5, 7)

        for _ in range(scroll_count):
            self.page.evaluate(f"window.scrollBy({{ top: {chunk_px}, behavior: 'auto' }})")
            time.sleep(step_pause)

        self._log("serp_steady_scroll", scrolls=scroll_count, chunk_px=chunk_px, step_pause=round(step_pause, 3))

    def browse_target_site(self, *, target_domain: str, dwell_seconds: float) -> int:
        """Dwell on landing page: scroll/read, then click one random internal link."""
        start_count = self.action_count
        end_time = time.time() + dwell_seconds
        click_at = end_time - random.uniform(6.0, 12.0)
        clicked = False

        human_pause(0.35, 0.75)
        self._log("target_site_dwell_start", seconds=round(dwell_seconds, 1), domain=target_domain)

        while time.time() < end_time:
            if not clicked and time.time() >= click_at:
                if self.click_random_link(same_domain=target_domain, navigate=True, max_depth=1):
                    clicked = True
                    human_pause(0.8, 1.6)
                    continue
                click_at = end_time - 2.0

            remaining = end_time - time.time()
            if remaining < 0.15:
                break

            roll = random.random()
            if roll < 0.42:
                self.scroll_chunk()
            elif roll < 0.72:
                self._do_highlight_action()
            elif roll < 0.88:
                self.move_mouse_randomly()
            else:
                self.idle_reading(short=True)

            time.sleep(min(remaining, random.uniform(0.22, 0.52)))

        self._log("target_site_dwell_done", seconds=round(dwell_seconds, 1), clicked_link=clicked)
        return self.action_count - start_count

    def move_mouse_randomly(self) -> None:
        vp = self._viewport()
        x = random.randint(60, max(80, vp["width"] - 60))
        y = random.randint(80, max(100, vp["height"] - 80))
        _move_mouse_steps(self.page, x, y)
        if self._maybe(0.35):
            human_pause(0.2, 1.2)
        self._log("mouse_move", x=x, y=y)

    def click_random_viewport(self) -> None:
        """Click a random visible point — simulates mis-click or idle tap."""
        vp = self._viewport()
        x = random.randint(80, max(100, vp["width"] - 80))
        y = random.randint(100, max(120, vp["height"] - 100))
        _move_mouse_steps(self.page, x, y)
        human_pause(0.1, 0.45)
        self.page.mouse.click(x, y)
        self._log("click_viewport", x=x, y=y)
        human_pause(0.3, 0.9)

    def _pick_text_element(self) -> tuple[Any, dict[str, float]] | None:
        elements: list[Any] = []
        for sel in self._TEXT_SELECTORS:
            elements.extend(self.page.query_selector_all(sel) or [])
        visible = [el for el in elements if el.bounding_box()]
        if not visible:
            return None
        pool = [el for el in visible if (el.bounding_box() or {}).get("width", 0) >= 40]
        el = random.choice(pool or visible)
        box = el.bounding_box()
        if not box or box.get("width", 0) < 20:
            return None
        return el, box

    def _clear_text_selection(self) -> None:
        if self._maybe(0.45):
            try:
                self.page.keyboard.press("Escape")
            except Exception:
                pass
        time.sleep(random.uniform(0.04, 0.12))

    def highlight_random_text(self) -> bool:
        """Single quick drag-select on one text block."""
        try:
            picked = self._pick_text_element()
            if not picked:
                return False
            _, box = picked

            start_frac = random.uniform(0.05, 0.45)
            end_frac = min(start_frac + random.uniform(0.12, 0.45), 0.95)
            sx = int(box["x"] + box["width"] * start_frac)
            sy = int(box["y"] + box["height"] * random.uniform(0.35, 0.65))
            ex = int(box["x"] + box["width"] * end_frac)
            ey = sy

            _drag_select_fast(self.page, sx, sy, ex, ey)
            self._log("highlight", start_x=sx, end_x=ex, mode="single")
            time.sleep(random.uniform(0.06, 0.2))
            if self._maybe(0.12):
                try:
                    self.page.keyboard.press("Control+C")
                    self._log("copy_text", copied=True)
                except Exception:
                    pass
            self._clear_text_selection()
            return True
        except Exception as exc:
            logger.debug("highlight failed: %s", exc)
            return False

    def highlight_read_scan(self) -> bool:
        """Kéo bôi đen 2–4 dòng liên tiếp — giống lướt đọc nhanh."""
        try:
            picked = self._pick_text_element()
            if not picked:
                return False
            _, box = picked
            line_h = max(18.0, min(28.0, box["height"] / 4))
            line_count = random.randint(2, min(4, max(2, int(box["height"] / line_h))))
            start_y_frac = random.uniform(0.1, max(0.1, 0.55 - line_count * 0.12))

            for i in range(line_count):
                y_frac = start_y_frac + i * (line_h / max(box["height"], 1))
                if y_frac > 0.88:
                    break
                sx = int(box["x"] + box["width"] * random.uniform(0.02, 0.12))
                sy = int(box["y"] + box["height"] * y_frac)
                ex = int(box["x"] + box["width"] * random.uniform(0.55, 0.95))
                ey = sy
                _drag_select_fast(self.page, sx, sy, ex, ey)
                if i < line_count - 1:
                    time.sleep(random.uniform(0.04, 0.11))

            self._log("highlight_read_scan", lines=line_count, element_h=round(box["height"], 1))
            time.sleep(random.uniform(0.05, 0.15))
            self._clear_text_selection()
            return True
        except Exception as exc:
            logger.debug("highlight_read_scan failed: %s", exc)
            return False

    def _do_highlight_action(self) -> bool:
        """Prefer multi-line read scan (~75%); fallback single fast highlight."""
        if self._maybe(0.75):
            if self.highlight_read_scan():
                return True
        return self.highlight_random_text()

    def hover_random_element(self) -> bool:
        pool: list[Any] = []
        for sel in self._CLICKABLE_SELECTORS:
            try:
                pool.extend(self.page.query_selector_all(sel) or [])
            except Exception:
                continue
        pool = [el for el in pool if el.bounding_box()]
        if not pool:
            return False
        el = random.choice(pool)
        box = el.bounding_box()
        if not box:
            return False
        x = int(box["x"] + box["width"] * random.uniform(0.2, 0.8))
        y = int(box["y"] + box["height"] * random.uniform(0.25, 0.75))
        _move_mouse_steps(self.page, x, y)
        human_pause(random.uniform(0.5, 1.8), random.uniform(2.0, 4.5))
        href = ""
        try:
            href = el.get_attribute("href") or ""
        except Exception:
            pass
        self._log("hover", href=href[:120])
        return True

    _BLOCKED_HREF_PARTS = ("logout", "signout", "sign-out", "/cart", "/checkout", "facebook.com", "twitter.com")

    def click_random_link(
        self,
        *,
        same_domain: Optional[str] = None,
        navigate: bool = True,
        max_depth: int = 3,
    ) -> bool:
        if self._nav_depth >= max_depth:
            return False
        links = []
        for el in self.page.query_selector_all("a[href]") or []:
            href = (el.get_attribute("href") or "").strip()
            if not href or href.startswith("#") or href.startswith("javascript:"):
                continue
            href_lower = href.lower()
            if any(part in href_lower for part in self._BLOCKED_HREF_PARTS):
                continue
            if same_domain and same_domain not in href_lower:
                continue
            target = (el.get_attribute("target") or "").lower()
            if target == "_blank":
                continue
            link_text = ""
            try:
                link_text = (el.inner_text() or "").strip()
            except Exception:
                pass
            if is_skipped_listicle(title=link_text, url=href):
                continue
            if el.bounding_box():
                links.append((el, href))
        if not links:
            return False
        el, href = random.choice(links)
        if not human_click_element(self.page, el):
            return False
        self._log("click_link", href=href[:200], navigate=navigate)
        if navigate:
            self._nav_depth += 1
            human_pause(1.5, random.uniform(2.5, 5.0))
            try:
                self.page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass
        return True

    def idle_reading(self, *, short: bool = False) -> None:
        if short:
            duration = random.uniform(1.5, 5.0)
        else:
            duration = random.uniform(
                settings.traffic_bot.idle_interval_min * 0.25,
                settings.traffic_bot.idle_interval_max * 0.65,
            )
        if self._maybe(0.45):
            self.move_mouse_randomly()
        time.sleep(duration)
        self._last_idle = time.time()
        self._log("idle_reading", seconds=round(duration, 1))

    def explore_page(
        self,
        *,
        intensity: str = "medium",
        max_actions: Optional[int] = None,
        safe: bool = False,
    ) -> None:
        """Run a random mix of human micro-actions on the current page."""
        action_pool = {
            "light": (1, 3),
            "medium": (2, 6),
            "heavy": (4, 10),
        }
        lo, hi = action_pool.get(intensity, (2, 6))
        count = max_actions if max_actions is not None else random.randint(lo, hi)

        if self._maybe(random.uniform(0.05, 0.15)):
            self._log("explore_skip", reason="user_hesitation")
            human_pause(0.8, 2.5)
            return

        if safe:
            weights = {
                "scroll": random.uniform(0.45, 0.7),
                "scroll_bottom": random.uniform(0.08, 0.18),
                "hover": random.uniform(0.1, 0.22),
                "highlight": random.uniform(0.05, 0.12),
                "mouse": random.uniform(0.08, 0.18),
                "idle": random.uniform(0.04, 0.1),
                "nothing": random.uniform(0.08, 0.2),
            }
        else:
            weights = {
                "scroll": random.uniform(0.35, 0.65),
                "scroll_bottom": random.uniform(0.05, 0.2),
                "hover": random.uniform(0.08, 0.22),
                "highlight": random.uniform(0.04, 0.14),
                "mouse": random.uniform(0.05, 0.15),
                "click_viewport": random.uniform(0.02, 0.08),
                "click_link": random.uniform(0.03, 0.12),
                "idle": random.uniform(0.04, 0.12),
                "nothing": random.uniform(0.05, 0.18),
            }

        for _ in range(count):
            if not self._page_visible():
                human_pause(0.5, 1.5)
                continue
            action = random.choices(
                list(weights.keys()),
                weights=list(weights.values()),
                k=1,
            )[0]
            weights = {k: random.uniform(0.02, v + 0.1) for k, v in weights.items()}

            if action == "scroll":
                self.scroll_chunk()
            elif action == "scroll_bottom" and self._maybe(0.7):
                self.scroll_to_bottom()
            elif action == "hover":
                self.hover_random_element()
            elif action == "highlight":
                self._do_highlight_action()
            elif action == "mouse":
                self.move_mouse_randomly()
            elif action == "click_viewport" and self._maybe(0.85):
                self.click_random_viewport()
            elif action == "click_link":
                self.click_random_link(navigate=self._maybe(0.35))
            elif action == "idle":
                self.idle_reading(short=self._maybe(0.6))
            else:
                human_pause(0.5, random.uniform(1.0, 2.8))

            human_pause(
                settings.traffic_bot.scroll_interval_min * random.uniform(0.5, 0.9),
                settings.traffic_bot.scroll_interval_max * random.uniform(0.8, 1.1),
            )

    def execute_browse_session(
        self,
        max_seconds: float,
        *,
        target_domain: Optional[str] = None,
        max_depth: int = 0,
    ) -> int:
        """Browse current page with human actions for at most max_seconds."""
        end_time = time.time() + max_seconds
        start_count = self.action_count
        self._nav_depth = 0
        fast_page = max_seconds <= 10.0

        if fast_page:
            human_pause(0.05, 0.15)
        else:
            human_pause(1.5, random.uniform(2.5, 4.5))
            if self._maybe(0.75):
                self.scroll_to_bottom()
            if self._maybe(0.5):
                self.explore_page(intensity="light", max_actions=random.randint(1, 3))

        while time.time() < end_time:
            remaining = end_time - time.time()
            if remaining < 0.2:
                break

            if not self._page_visible():
                time.sleep(min(remaining, random.uniform(0.3, 0.8)))
                continue

            if not fast_page and time.time() - self._last_idle > random.uniform(
                settings.traffic_bot.idle_interval_min,
                settings.traffic_bot.idle_interval_max,
            ):
                self.idle_reading()

            if fast_page:
                roll = random.random()
                if roll < 0.38:
                    self.scroll_chunk()
                elif roll < 0.68:
                    self._do_highlight_action()
                elif roll < 0.85:
                    self.move_mouse_randomly()
                else:
                    self.scroll_chunk()
                pause = min(
                    remaining - 0.03,
                    random.uniform(
                        settings.traffic_bot.scroll_interval_min,
                        settings.traffic_bot.scroll_interval_max,
                    ),
                )
            else:
                roll = random.random()
                if roll < 0.42:
                    self.scroll_chunk()
                elif roll < 0.58:
                    self.scroll_to_bottom()
                elif roll < 0.7:
                    self.hover_random_element()
                elif roll < 0.8:
                    self._do_highlight_action()
                elif roll < 0.88:
                    self.move_mouse_randomly()
                elif roll < 0.93:
                    self.click_random_viewport()
                elif roll < 0.97 and target_domain and max_depth > 0:
                    self.click_random_link(
                        same_domain=target_domain,
                        navigate=self._maybe(0.55),
                        max_depth=max_depth,
                    )
                else:
                    human_pause(0.8, random.uniform(1.5, 3.5))
                pause = min(
                    remaining - 0.05,
                    random.uniform(
                        settings.traffic_bot.scroll_interval_min * 0.5,
                        settings.traffic_bot.scroll_interval_max * 1.0,
                    ),
                )

            if self.action_count >= settings.traffic_bot.max_actions_per_session:
                break

            if pause > 0.05:
                time.sleep(pause)

        self._log("page_dwell_done", seconds=round(max_seconds, 1), fast=fast_page)
        return self.action_count - start_count

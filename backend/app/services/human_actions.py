"""Human-like browser actions via CDP with action logging."""

from __future__ import annotations

import asyncio
import random
from typing import Any, Callable, Optional

from app.services.cdp_client import CdpClient
from app.services.human_profile import HumanizationProfile


def _bezier_point(t: float, p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> tuple[float, float]:
    u = 1 - t
    x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
    y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
    return x, y


class HumanActionEngine:
    def __init__(
        self,
        cdp: CdpClient,
        profile: HumanizationProfile,
        log_callback: Optional[Callable[[str, dict[str, Any]], None]] = None,
    ) -> None:
        self.cdp = cdp
        self.profile = profile
        self.rng = random.Random(profile.seed)
        self._log = log_callback or (lambda _t, _p: None)
        self._mouse_x = 200.0
        self._mouse_y = 200.0

    def _pause(self, minimum: float, maximum: float) -> float:
        return self.rng.uniform(minimum, maximum)

    async def maybe_micro_pause(self) -> None:
        if self.rng.random() < self.profile.micro_pause_probability:
            duration = self._pause(self.profile.micro_pause_min, self.profile.micro_pause_max)
            self._log("micro_pause", {"duration_ms": int(duration * 1000)})
            await asyncio.sleep(duration)

    async def action_pause(self) -> None:
        duration = self._pause(self.profile.action_pause_min, self.profile.action_pause_max)
        await asyncio.sleep(duration)

    async def mouse_move_bezier(self, target_x: float, target_y: float) -> None:
        start = (self._mouse_x, self._mouse_y)
        end = (target_x, target_y)
        cp1 = (
            start[0] + self.rng.uniform(-80, 80),
            start[1] + self.rng.uniform(-60, 60),
        )
        cp2 = (
            end[0] + self.rng.uniform(-80, 80),
            end[1] + self.rng.uniform(-60, 60),
        )
        steps = self.rng.randint(12, 28)
        for i in range(1, steps + 1):
            t = i / steps
            x, y = _bezier_point(t, start, cp1, cp2, end)
            await self.cdp.dispatch_mouse("mouseMoved", x, y)
            await asyncio.sleep(self.rng.uniform(0.008, 0.025))
        self._mouse_x, self._mouse_y = end[0], end[1]
        self._log("mouse_move", {"from": list(start), "to": list(end), "steps": steps})

    async def scroll_wheel(self, distance: Optional[int] = None, reverse: bool = False) -> None:
        metrics = await self.cdp.get_layout_metrics()
        cx = metrics["width"] // 2 + self.rng.randint(-120, 120)
        cy = metrics["height"] // 2 + self.rng.randint(-80, 80)
        if distance is None:
            distance = self.rng.randint(self.profile.scroll_distance_min, self.profile.scroll_distance_max)
        if reverse:
            distance = -abs(distance)
        await self.cdp.scroll_by(distance, cx, cy)
        action = "scroll_reverse" if reverse else "scroll_wheel"
        self._log(action, {"distance": distance, "x": cx, "y": cy})
        pause = self._pause(self.profile.scroll_pause_min, self.profile.scroll_pause_max)
        await asyncio.sleep(pause)

    async def scroll_exploration(self, rounds: int = 4) -> None:
        for _ in range(rounds):
            await self.scroll_wheel()
            await self.maybe_micro_pause()
            if self.rng.random() < 0.25:
                await self.scroll_wheel(reverse=True)

    async def hover_at(self, x: float, y: float, duration_ms: Optional[int] = None) -> None:
        await self.mouse_move_bezier(x, y)
        dwell = duration_ms or self.rng.randint(300, 1200)
        self._log("hover", {"x": x, "y": y, "duration_ms": dwell})
        await asyncio.sleep(dwell / 1000.0)

    async def click_at(self, x: float, y: float, width: float = 40, height: float = 20) -> None:
        offset_x = width * self.rng.uniform(-self.profile.click_offset_ratio, self.profile.click_offset_ratio)
        offset_y = height * self.rng.uniform(-self.profile.click_offset_ratio, self.profile.click_offset_ratio)
        tx, ty = x + offset_x, y + offset_y
        await self.mouse_move_bezier(tx, ty)
        await asyncio.sleep(self._pause(self.profile.click_pause_min, self.profile.click_pause_max))
        await self.cdp.click_at(tx, ty)
        self._log("click", {"x": tx, "y": ty, "offset": [offset_x, offset_y]})

    async def type_text(self, text: str) -> None:
        for char in text:
            if char == " ":
                await self.cdp.dispatch_key("keyDown", " ", " ", "Space")
                await self.cdp.dispatch_key("keyUp", " ", " ", "Space")
                await asyncio.sleep(self._pause(self.profile.space_pause_min, self.profile.space_pause_max))
            else:
                await self.cdp.dispatch_key("keyDown", char, char)
                await self.cdp.dispatch_key("char", char, char)
                await self.cdp.dispatch_key("keyUp", char, char)
                await asyncio.sleep(self._pause(self.profile.key_delay_min, self.profile.key_delay_max))
            self._log("type_char", {"char": char})
            await self.maybe_micro_pause()

    async def press_enter(self) -> None:
        await self.cdp.dispatch_key("keyDown", "Enter", "\r", "Enter")
        await self.cdp.dispatch_key("keyUp", "Enter", "\r", "Enter")
        self._log("type_char", {"char": "Enter"})

    async def _drag_select_fast(self, x1: float, y1: float, x2: float, y2: float) -> None:
        await self.cdp.dispatch_mouse("mouseMoved", x1, y1)
        await asyncio.sleep(self.rng.uniform(0.02, 0.05))
        await self.cdp.dispatch_mouse("mousePressed", x1, y1, button="left", click_count=1)
        steps = self.rng.randint(2, 5)
        for i in range(1, steps + 1):
            t = i / steps
            mx = x1 + (x2 - x1) * t
            my = y1 + (y2 - y1) * t
            await self.cdp.dispatch_mouse("mouseMoved", mx, my)
            await asyncio.sleep(self.rng.uniform(0.004, 0.012))
        await self.cdp.dispatch_mouse("mouseReleased", x2, y2, button="left", click_count=1)

    async def select_text_on_page(self) -> bool:
        """Drag-select a random text block if available."""
        script = """
        (() => {
          const candidates = Array.from(document.querySelectorAll('p, span, li, h1, h2, h3, div'))
            .filter(el => (el.innerText || '').trim().length > 40);
          if (!candidates.length) return null;
          const el = candidates[Math.floor(Math.random() * candidates.length)];
          const rect = el.getBoundingClientRect();
          return {
            x1: rect.left + 10,
            y1: rect.top + rect.height / 2,
            x2: rect.left + Math.min(rect.width - 10, 180),
            y2: rect.top + rect.height / 2 + 4,
            text: (el.innerText || '').slice(0, 80),
            height: rect.height,
            top: rect.top,
            left: rect.left,
            width: rect.width
          };
        })()
        """
        box = await self.cdp.evaluate(script)
        if not box:
            return False
        x1, y1, x2, y2 = box["x1"], box["y1"], box["x2"], box["y2"]
        await self._drag_select_fast(x1, y1, x2, y2)
        self._log("select_text", {"from": [x1, y1], "to": [x2, y2], "preview": box.get("text", "")[:60]})
        await asyncio.sleep(self.rng.uniform(0.06, 0.18))
        return True

    async def select_text_read_scan(self) -> bool:
        """Kéo bôi đen 2–4 dòng liên tiếp — lướt đọc nhanh."""
        script = """
        (() => {
          const candidates = Array.from(document.querySelectorAll('p, li, h1, h2, h3, blockquote'))
            .filter(el => {
              const t = (el.innerText || '').trim();
              const r = el.getBoundingClientRect();
              return t.length > 50 && r.width > 80 && r.height > 24;
            });
          if (!candidates.length) return null;
          const el = candidates[Math.floor(Math.random() * candidates.length)];
          const rect = el.getBoundingClientRect();
          return {
            left: rect.left,
            top: rect.top,
            width: rect.width,
            height: rect.height,
            text: (el.innerText || '').slice(0, 80)
          };
        })()
        """
        box = await self.cdp.evaluate(script)
        if not box:
            return await self.select_text_on_page()

        line_h = max(18.0, min(28.0, box["height"] / 4))
        line_count = self.rng.randint(2, min(4, max(2, int(box["height"] / line_h))))
        start_frac = self.rng.uniform(0.1, max(0.1, 0.55 - line_count * 0.12))

        for i in range(line_count):
            y_frac = start_frac + i * (line_h / max(box["height"], 1))
            if y_frac > 0.88:
                break
            sx = box["left"] + box["width"] * self.rng.uniform(0.02, 0.12)
            sy = box["top"] + box["height"] * y_frac
            ex = box["left"] + box["width"] * self.rng.uniform(0.55, 0.95)
            await self._drag_select_fast(sx, sy, ex, sy)
            if i < line_count - 1:
                await asyncio.sleep(self.rng.uniform(0.04, 0.11))

        self._log(
            "select_text_read_scan",
            {"lines": line_count, "preview": box.get("text", "")[:60]},
        )
        await asyncio.sleep(self.rng.uniform(0.05, 0.15))
        return True

    async def read_dwell(self) -> None:
        duration = self.rng.uniform(self.profile.dwell_seconds_min, self.profile.dwell_seconds_max)
        self._log("read_dwell", {"duration_seconds": round(duration, 2)})
        elapsed = 0.0
        while elapsed < duration:
            chunk = min(self.rng.uniform(2.0, 6.0), duration - elapsed)
            await asyncio.sleep(chunk)
            elapsed += chunk
            if self.rng.random() < self.profile.scroll_probability:
                await self.scroll_wheel()
            if self.rng.random() < 0.15:
                jitter_x = self._mouse_x + self.rng.randint(-15, 15)
                jitter_y = self._mouse_y + self.rng.randint(-10, 10)
                await self.cdp.dispatch_mouse("mouseMoved", jitter_x, jitter_y)
                self._mouse_x, self._mouse_y = jitter_x, jitter_y

    async def focus_page(self) -> None:
        await self.cdp.send("Page.bringToFront", session_id=self.cdp._session_id)
        self._log("focus_blur", {"action": "bringToFront"})

"""Chrome DevTools Protocol client over WebSocket."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable, Optional

import websockets
from websockets.client import WebSocketClientProtocol

log = logging.getLogger(__name__)


class CdpClient:
    def __init__(self, ws_url: str) -> None:
        self.ws_url = ws_url
        self._ws: Optional[WebSocketClientProtocol] = None
        self._msg_id = 0
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._recv_task: Optional[asyncio.Task[Any]] = None
        self._session_id: Optional[str] = None

    async def connect(self) -> None:
        self._ws = await websockets.connect(self.ws_url, max_size=10 * 1024 * 1024)
        self._recv_task = asyncio.create_task(self._recv_loop())
        await self.send("Target.setDiscoverTargets", {"discover": True})
        targets = await self.send("Target.getTargets")
        page_target = None
        for target in targets.get("targetInfos", []):
            if target.get("type") == "page":
                page_target = target
                break
        if not page_target:
            created = await self.send("Target.createTarget", {"url": "about:blank"})
            target_id = created["targetId"]
        else:
            target_id = page_target["targetId"]

        attached = await self.send("Target.attachToTarget", {"targetId": target_id, "flatten": True})
        self._session_id = attached["sessionId"]
        await self.send("Page.enable", session_id=self._session_id)
        await self.send("Runtime.enable", session_id=self._session_id)
        await self.send("DOM.enable", session_id=self._session_id)
        await self.send("Input.setIgnoreInputEvents", {"ignore": False}, session_id=self._session_id)

    async def close(self) -> None:
        if self._recv_task:
            self._recv_task.cancel()
            try:
                await self._recv_task
            except asyncio.CancelledError:
                pass
        if self._ws:
            await self._ws.close()

    async def _recv_loop(self) -> None:
        assert self._ws is not None
        try:
            async for raw in self._ws:
                data = json.loads(raw)
                msg_id = data.get("id")
                if msg_id and msg_id in self._pending:
                    fut = self._pending.pop(msg_id)
                    if "error" in data:
                        fut.set_exception(RuntimeError(data["error"]))
                    else:
                        fut.set_result(data.get("result", {}))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.debug("CDP recv loop ended: %s", exc)
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(exc)

    async def send(
        self,
        method: str,
        params: Optional[dict[str, Any]] = None,
        *,
        session_id: Optional[str] = None,
        timeout: float = 30.0,
    ) -> Any:
        assert self._ws is not None
        self._msg_id += 1
        msg_id = self._msg_id
        payload: dict[str, Any] = {"id": msg_id, "method": method, "params": params or {}}
        sid = session_id or self._session_id
        if sid:
            payload["sessionId"] = sid
        fut: asyncio.Future[Any] = asyncio.get_event_loop().create_future()
        self._pending[msg_id] = fut
        await self._ws.send(json.dumps(payload))
        return await asyncio.wait_for(fut, timeout=timeout)

    async def navigate(self, url: str, wait_seconds: float = 3.0) -> None:
        await self.send("Page.navigate", {"url": url}, session_id=self._session_id)
        await asyncio.sleep(wait_seconds)

    async def evaluate(self, expression: str) -> Any:
        result = await self.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            session_id=self._session_id,
        )
        if result.get("exceptionDetails"):
            raise RuntimeError(str(result["exceptionDetails"]))
        return result.get("result", {}).get("value")

    async def get_layout_metrics(self) -> dict[str, int]:
        metrics = await self.send("Page.getLayoutMetrics", session_id=self._session_id)
        viewport = metrics.get("layoutViewport", {})
        return {
            "width": int(viewport.get("clientWidth", 1280)),
            "height": int(viewport.get("clientHeight", 800)),
            "scroll_x": int(viewport.get("pageX", 0)),
            "scroll_y": int(viewport.get("pageY", 0)),
        }

    async def scroll_by(self, delta_y: int, x: int = 400, y: int = 400) -> None:
        await self.send(
            "Input.synthesizeScrollGesture",
            {
                "x": x,
                "y": y,
                "xDistance": 0,
                "yDistance": -delta_y,
                "repeatCount": 1,
                "preventFling": False,
                "speed": random_speed(),
            },
            session_id=self._session_id,
        )

    async def dispatch_mouse(self, event_type: str, x: float, y: float, button: str = "none", click_count: int = 0) -> None:
        await self.send(
            "Input.dispatchMouseEvent",
            {
                "type": event_type,
                "x": x,
                "y": y,
                "button": button,
                "clickCount": click_count,
            },
            session_id=self._session_id,
        )

    async def dispatch_key(self, event_type: str, key: str, text: str = "", code: str = "") -> None:
        await self.send(
            "Input.dispatchKeyEvent",
            {
                "type": event_type,
                "key": key,
                "text": text,
                "unmodifiedText": text,
                "code": code or f"Key{key.upper()}" if len(key) == 1 else key,
                "windowsVirtualKeyCode": ord(key.upper()) if len(key) == 1 else 0,
                "nativeVirtualKeyCode": ord(key.upper()) if len(key) == 1 else 0,
            },
            session_id=self._session_id,
        )

    async def click_at(self, x: float, y: float) -> None:
        await self.dispatch_mouse("mouseMoved", x, y)
        await asyncio.sleep(0.05)
        await self.dispatch_mouse("mousePressed", x, y, button="left", click_count=1)
        await asyncio.sleep(0.05)
        await self.dispatch_mouse("mouseReleased", x, y, button="left", click_count=1)

    async def get_current_url(self) -> str:
        url = await self.evaluate("window.location.href")
        return str(url or "")

    async def wait_for_selector(self, selector: str, timeout: float = 10.0) -> bool:
        deadline = asyncio.get_event_loop().time() + timeout
        js = f"!!document.querySelector({json.dumps(selector)})"
        while asyncio.get_event_loop().time() < deadline:
            if await self.evaluate(js):
                return True
            await asyncio.sleep(0.3)
        return False


def random_speed() -> int:
    import random

    return random.randint(600, 1200)

"""VPSTTT proxy rotation manager."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Any

from app.proxy.vpsttt_api import rotate_vpsttt_ip

log = logging.getLogger(__name__)


class VpstttProxyManager:
    def __init__(
        self,
        api_token: str,
        proxy_id: int,
        api_url: str | None = None,
        api_port: int | None = None,
        rotate_after_sessions: int = 20,
        rotation_wait_seconds: int = 60,
    ) -> None:
        self.api_token = api_token
        self.proxy_id = proxy_id
        self.api_url = api_url
        self.api_port = api_port
        self.rotate_after_sessions = rotate_after_sessions
        self.rotation_wait_seconds = rotation_wait_seconds
        self._lock = threading.Lock()
        self._completed_session_count = 0
        self._last_rotation: datetime | None = None
        self._current_proxy: dict[str, Any] | None = None
        self._current_public_ip: str | None = None
        self._is_rotating = False

    def increment_completed_session_count(self) -> int:
        with self._lock:
            self._completed_session_count += 1
            return self._completed_session_count

    def should_rotate(self, active_browsers: int = 0) -> bool:
        with self._lock:
            if self._is_rotating or active_browsers > 0:
                return False
            return self._completed_session_count >= self.rotate_after_sessions

    def rotate_proxy(self, force: bool = False) -> dict[str, Any]:
        with self._lock:
            if self._is_rotating and not force:
                return {"success": False, "error": "Rotation already in progress"}
            self._is_rotating = True
        try:
            log.info(
                "VPSTTT: rotating proxy sessions=%s proxy_id=%s",
                self._completed_session_count,
                self.proxy_id,
            )
            result = rotate_vpsttt_ip(
                self.api_token,
                self.proxy_id,
                base_url=self.api_url,
                api_port=self.api_port,
            )
            if result.get("success"):
                with self._lock:
                    self._completed_session_count = 0
                    self._last_rotation = datetime.utcnow()
                log.info("VPSTTT: waiting %ss for rotation", self.rotation_wait_seconds)
                time.sleep(self.rotation_wait_seconds)
            else:
                log.error("VPSTTT rotation failed: %s", result.get("error"))
            return result
        finally:
            with self._lock:
                self._is_rotating = False

    def update_proxy_info(self, proxy_data: dict[str, Any]) -> None:
        with self._lock:
            self._current_proxy = proxy_data

    def update_public_ip(self, ip: str) -> None:
        with self._lock:
            self._current_public_ip = ip

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "completed_session_count": self._completed_session_count,
                "rotate_threshold": self.rotate_after_sessions,
                "last_rotation": self._last_rotation.isoformat() if self._last_rotation else None,
                "is_rotating": self._is_rotating,
                "current_public_ip": self._current_public_ip,
                "proxy_id": self.proxy_id,
                "current_proxy": self._current_proxy,
            }

"""Assign and rotate VPSTTT proxy per phiên."""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.config import settings
from app.proxy.vpsttt_api import build_proxy_url, select_proxy, test_proxy_public_ip
from app.proxy.vpsttt_manager import VpstttProxyManager

logger = logging.getLogger(__name__)


def assign_phien_proxy(*, use_proxy: bool, proxy_manager: Optional[VpstttProxyManager]) -> Optional[dict[str, Any]]:
    """Fetch proxy once for a phiên. Returns {proxy, url, public_ip} or direct."""
    if not use_proxy:
        return {"proxy": None, "url": None, "public_ip": "direct"}

    if not settings.vpsttt.api_token:
        if settings.traffic_bot.fallback_direct_on_proxy_fail:
            return {"proxy": None, "url": None, "public_ip": "direct"}
        return None

    try:
        proxy = select_proxy(
            api_token=settings.vpsttt.api_token,
            base_url=settings.vpsttt.api_url,
            api_port=settings.vpsttt.api_port,
            proxy_id=settings.vpsttt.proxy_id,
        )
        if not proxy:
            if settings.traffic_bot.fallback_direct_on_proxy_fail:
                return {"proxy": None, "url": None, "public_ip": "direct"}
            return None
        proxy_url = build_proxy_url(proxy)
        ip_check = test_proxy_public_ip(proxy)
        if not ip_check.get("success"):
            if settings.traffic_bot.fallback_direct_on_proxy_fail:
                return {"proxy": None, "url": None, "public_ip": "direct"}
            return None
        public_ip = str(ip_check.get("ip") or proxy.get("host", ""))
        return {"proxy": proxy, "url": proxy_url, "public_ip": public_ip}
    except Exception as exc:
        logger.error("Phien proxy assign failed: %s", exc)
        if settings.traffic_bot.fallback_direct_on_proxy_fail:
            return {"proxy": None, "url": None, "public_ip": "direct"}
        return None


def maybe_rotate_after_phien(*, use_proxy: bool, proxy_manager: Optional[VpstttProxyManager]) -> None:
    if not use_proxy or not proxy_manager:
        return
    if settings.app.dev_mode:
        return
    proxy_manager.rotate_proxy(force=True)

"""Manual smoke: Chrome CDP + optional VPSTTT."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.proxy.vpsttt_api import select_proxy, test_proxy_public_ip, test_vpsttt_connection
from app.services.chrome_launcher import ChromeLauncher
from app.services.cdp_client import CdpClient


async def test_chrome_cdp() -> None:
    proxy_host = None
    proxy_port = None
    if settings.vpsttt.enabled and settings.vpsttt.api_token:
        conn = test_vpsttt_connection(
            settings.vpsttt.api_token,
            base_url=settings.vpsttt.api_url,
            api_port=settings.vpsttt.api_port,
        )
        print("VPSTTT:", conn.get("success"), conn.get("proxies_count", 0))
        proxy = select_proxy(
            settings.vpsttt.api_token,
            base_url=settings.vpsttt.api_url,
            api_port=settings.vpsttt.api_port,
            proxy_id=settings.vpsttt.proxy_id,
        )
        if proxy:
            proxy_host = proxy["host"]
            proxy_port = int(proxy["port"])
            ip = test_proxy_public_ip(proxy)
            print("Proxy IP:", ip)

    launcher = ChromeLauncher()
    chrome = launcher.launch(proxy_host=proxy_host, proxy_port=proxy_port)
    try:
        ws = chrome.get_ws_url()
        cdp = CdpClient(ws)
        await cdp.connect()
        await cdp.navigate("https://www.google.com", wait_seconds=4)
        url = await cdp.get_current_url()
        title = await cdp.evaluate("document.title")
        print("URL:", url)
        print("Title:", title)
        await cdp.close()
    finally:
        chrome.close()
    print("Chrome CDP smoke OK")


if __name__ == "__main__":
    asyncio.run(test_chrome_cdp())

"""Orchestrate one SEO keyword session."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any, Callable, Optional
from urllib.parse import quote_plus

from app.config import settings
from app.db.models import SessionStatus
from app.db.repository import Repository
from app.proxy.vpsttt_api import select_proxy, test_proxy_public_ip
from app.proxy.vpsttt_manager import VpstttProxyManager
from app.services.chrome_launcher import ChromeLauncher
from app.services.cdp_client import CdpClient
from app.services.content_filters import is_skipped_listicle
from app.services.human_actions import HumanActionEngine
from app.services.human_profile import build_humanization_profile
from app.services.serp_parser import SerpParser, find_target_rank_in_pages

log = logging.getLogger(__name__)


class SeoRunner:
    def __init__(
        self,
        repo: Repository,
        proxy_manager: Optional[VpstttProxyManager] = None,
    ) -> None:
        self.repo = repo
        self.proxy_manager = proxy_manager
        self.launcher = ChromeLauncher()

    def _log_action(self, session_id: int) -> Callable[[str, dict[str, Any]], None]:
        def callback(action_type: str, params: dict[str, Any]) -> None:
            self.repo.log_action(session_id, action_type, params)

        return callback

    async def run_keyword_session(
        self,
        session_id: int,
        keyword: str,
        website: str,
        campaign_id: int,
        *,
        use_proxy: bool = False,
    ) -> None:
        start_time = time.time()
        self.repo.update_seo_session(session_id, status=SessionStatus.running)
        chrome = None
        cdp: Optional[CdpClient] = None
        proxy_host: Optional[str] = None
        proxy_port: Optional[int] = None
        proxy_ip: Optional[str] = None
        proxy_endpoint: Optional[str] = None

        try:
            vpsttt = settings.vpsttt
            if use_proxy and vpsttt.api_token:
                proxy_obj = select_proxy(
                    vpsttt.api_token,
                    base_url=vpsttt.api_url,
                    api_port=vpsttt.api_port,
                    proxy_id=vpsttt.proxy_id,
                )
                if not proxy_obj:
                    raise RuntimeError("Không lấy được proxy VPSTTT")
                proxy_host = proxy_obj["host"]
                proxy_port = int(proxy_obj["port"])
                proxy_endpoint = f"{proxy_host}:{proxy_port}"
                ip_result = test_proxy_public_ip(proxy_obj)
                proxy_ip = ip_result.get("ip") if ip_result.get("success") else proxy_obj.get("current_ip")
                if self.proxy_manager:
                    self.proxy_manager.update_proxy_info(proxy_obj)
                    if proxy_ip:
                        self.proxy_manager.update_public_ip(str(proxy_ip))

            chrome = self.launcher.launch(proxy_host=proxy_host, proxy_port=proxy_port)
            ws_url = chrome.get_ws_url()
            cdp = CdpClient(ws_url)
            await cdp.connect()

            profile = build_humanization_profile(
                dwell_seconds_min=float(settings.seo.dwell_seconds_min),
                dwell_seconds_max=float(settings.seo.dwell_seconds_max),
            )
            human = HumanActionEngine(cdp, profile, log_callback=self._log_action(session_id))
            parser = SerpParser(cdp)

            await human.focus_page()
            await cdp.navigate(settings.seo.google_url, wait_seconds=2.5)
            await human.action_pause()

            if await parser.is_captcha_page():
                raise CaptchaBlockedError("CAPTCHA on Google homepage")

            consent = await parser.get_consent_button()
            if consent:
                await human.click_at(consent["x"], consent["y"], consent.get("w", 40), consent.get("h", 20))
                await asyncio.sleep(2.0)
                self.repo.log_action(session_id, "click", {"target": "consent_button"})

            search_box = await parser.get_search_box()
            if not search_box:
                raise RuntimeError("Không tìm thấy ô search Google")
            await human.click_at(search_box["x"], search_box["y"], search_box.get("w", 200), search_box.get("h", 30))
            await human.type_text(keyword)
            await human.press_enter()
            await asyncio.sleep(3.0)

            if await parser.is_captcha_page():
                raise CaptchaBlockedError("CAPTCHA after search")

            scanned_pages: list[list[dict[str, Any]]] = []
            rank_result = None
            target_link = None
            found_page: Optional[int] = None
            result_url: Optional[str] = None
            max_pages = settings.seo.max_serp_pages
            page_num = 0

            for page_num in range(1, max_pages + 1):
                if await parser.is_captcha_page():
                    raise CaptchaBlockedError(f"CAPTCHA on SERP page {page_num}")

                page_results = await parser.parse_organic_results()
                scanned_pages.append(page_results)
                await human.scroll_exploration(rounds=2)

                rank_result, found_page, result_url, target_link = find_target_rank_in_pages(
                    pages=scanned_pages,
                    target_website=website,
                )
                cumulative_rank = sum(len(page) for page in scanned_pages)

                self.repo.log_action(
                    session_id,
                    "serp_page_scanned",
                    {"page": page_num, "results_count": len(page_results), "cumulative_rank": cumulative_rank},
                )

                if rank_result is not None:
                    break

                if page_num < max_pages:
                    next_btn = await parser.get_next_page_button()
                    if not next_btn:
                        break
                    await human.scroll_wheel(distance=400)
                    await human.click_at(next_btn["x"], next_btn["y"], next_btn.get("w", 60), next_btn.get("h", 20))
                    await asyncio.sleep(3.0)

            self.repo.log_action(
                session_id,
                "rank_detected",
                {
                    "rank": rank_result,
                    "serp_page": found_page if rank_result else None,
                    "website": website,
                    "keyword": keyword,
                },
            )

            clicked = False
            if rank_result is not None and rank_result <= settings.seo.click_if_rank_within and target_link:
                tx, ty = target_link.get("x", 400), target_link.get("y", 400)
                tw, th = target_link.get("width", 40), target_link.get("height", 20)

                decoy_count = min(2, len(page_results) - 1)
                for decoy in page_results[:decoy_count]:
                    if decoy is target_link:
                        continue
                    if is_skipped_listicle(
                        title=str(decoy.get("title", "")),
                        url=str(decoy.get("url", "")),
                    ):
                        continue
                    await human.hover_at(decoy.get("x", 300), decoy.get("y", 300))

                scroll_needed = ty - 200
                if scroll_needed > 0:
                    await human.scroll_wheel(distance=int(scroll_needed))
                await human.hover_at(tx, ty)
                await human.click_at(tx, ty, tw, th)
                clicked = True
                await asyncio.sleep(4.0)

                if await parser.is_captcha_page():
                    raise CaptchaBlockedError("CAPTCHA after click")

                await human.read_dwell()
                await human.scroll_exploration(rounds=3)
                if random.random() < 0.75:
                    await human.select_text_read_scan()
                else:
                    await human.select_text_on_page()
            else:
                await human.scroll_exploration(rounds=3)
                await human.read_dwell()

            duration = time.time() - start_time
            self.repo.save_rank_snapshot(
                session_id=session_id,
                campaign_id=campaign_id,
                keyword=keyword,
                website=website,
                rank=rank_result,
                serp_page=found_page if rank_result else None,
                result_url=result_url,
                proxy_ip=proxy_ip,
            )
            self.repo.update_seo_session(
                session_id,
                status=SessionStatus.completed,
                rank=rank_result,
                serp_page=found_page if rank_result else None,
                result_url=result_url,
                clicked=clicked,
                proxy_ip=proxy_ip,
                proxy_endpoint=proxy_endpoint,
                duration_seconds=round(duration, 2),
            )

        except CaptchaBlockedError as exc:
            duration = time.time() - start_time
            self.repo.update_seo_session(
                session_id,
                status=SessionStatus.captcha_blocked,
                proxy_ip=proxy_ip,
                proxy_endpoint=proxy_endpoint,
                duration_seconds=round(duration, 2),
                error_message=str(exc),
            )
            self.repo.log_action(session_id, "captcha_blocked", {"message": str(exc)})
        except Exception as exc:
            duration = time.time() - start_time
            log.exception("Session %s failed: %s", session_id, exc)
            self.repo.update_seo_session(
                session_id,
                status=SessionStatus.failed,
                proxy_ip=proxy_ip,
                proxy_endpoint=proxy_endpoint,
                duration_seconds=round(duration, 2),
                error_message=str(exc)[:500],
            )
            self.repo.log_action(session_id, "error", {"message": str(exc)[:500]})
        finally:
            if cdp:
                await cdp.close()
            if chrome:
                chrome.close()
            if self.proxy_manager:
                self.proxy_manager.increment_completed_session_count()


class CaptchaBlockedError(Exception):
    pass

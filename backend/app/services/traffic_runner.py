"""Traffic runner - orchestrates the complete traffic generation flow (sync version)."""

from __future__ import annotations

import logging
import random
import threading
import time
from pathlib import Path
from typing import Any, Optional

from cloakbrowser import launch

from app.config import ROOT_DIR, settings
from app.db.repository import Repository, get_session
from app.proxy.vpsttt_api import build_proxy_url, select_proxy, test_proxy_public_ip
from app.proxy.vpsttt_manager import VpstttProxyManager
from app.services.cloak_human import (
    CloakHumanSession,
    get_search_box,
    human_click_element,
    human_click_selector,
    human_pause,
    human_type_text,
)
from app.services.content_filters import is_skipped_listicle
from app.services.debug_session import SerpDebugCapture
from app.services.screen_metrics import outer_window_size, pick_viewport_size
from app.services.human_profile import build_humanization_profile
from app.services.phien_utils import build_fallback_keyword
from app.services.search_engines.base import SearchEngineContext
from app.services.search_engines.factory import get_search_engine
from app.services.serp_parser import (
    domain_matches,
    find_target_rank_in_pages,
    href_matches_target,
    normalize_domain,
)

logger = logging.getLogger(__name__)


class TrafficRunner:
    """Orchestrates complete traffic generation flow."""

    def __init__(
        self,
        session_id: int,
        *,
        use_proxy: bool | None = None,
        proxy_manager: Optional[VpstttProxyManager] = None,
        cancel_event: Optional[threading.Event] = None,
        keyword_override: Optional[str] = None,
        search_engine: Optional[str] = None,
        fixed_proxy: Optional[dict[str, Any]] = None,
    ):
        self.session_id = session_id
        self.use_proxy = False if use_proxy is None else use_proxy
        self.proxy_manager = proxy_manager
        self._keyword_override = keyword_override
        self._search_engine_name = (search_engine or "google").strip().lower()
        self._search_engine = get_search_engine(self._search_engine_name)
        self._fixed_proxy = fixed_proxy
        self._cancel_event = cancel_event or threading.Event()
        self.browser = None
        self.page = None
        self.proxy = None
        self._public_ip: Optional[str] = None
        self._human: Optional[CloakHumanSession] = None
        self._human_profile = build_humanization_profile(
            seed=self.session_id,
            dwell_seconds_min=float(settings.traffic_bot.page_dwell_seconds_min),
            dwell_seconds_max=float(settings.traffic_bot.page_dwell_seconds_max),
            speed_mode={
                "fast": "natural_fast",
                "balanced": "natural_balanced",
                "careful": "natural_careful",
            }.get(settings.traffic_bot.human_speed, "natural_fast"),
        )
        self.action_count = 0
        self._last_error: Optional[str] = None
        self._found_serp_page: Optional[int] = None
        self._found_rank: Optional[int] = None
        self._found_result_url: Optional[str] = None
        self._search_keyword_used: Optional[str] = None
        self._proxy_ip: Optional[str] = None
        self._debug_capture = SerpDebugCapture(
            session_id,
            enabled=settings.traffic_bot.debug_serp_capture,
        )
        self._last_trace_at: float = time.time()

    def request_cancel(self) -> None:
        self._cancel_event.set()

    def _is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def _trace(self, step: str, **metadata: Any) -> None:
        now = time.time()
        elapsed_ms = int((now - self._last_trace_at) * 1000)
        self._last_trace_at = now
        logger.info("[traffic:%s] %s | %s", self.session_id, step, metadata)
        try:
            with get_session() as session:
                repo = Repository(session)
                repo.log_traffic_action(
                    session_id=self.session_id,
                    action_type="trace",
                    metadata={"step": step, "elapsed_ms": elapsed_ms, **metadata},
                )
        except Exception as exc:
            logger.warning("Trace log failed: %s", exc)
        self._debug_capture.record_trace(step, elapsed_ms=elapsed_ms, **metadata)

    def _finalize_debug(self, *, status: str, error: str | None = None) -> None:
        path = self._debug_capture.finalize(status=status, error=error)
        if path:
            self._trace("debug_bundle_finalized", path=str(path))

    @staticmethod
    def _short_error(exc: Exception) -> str:
        msg = str(exc).split("\n")[0].strip()
        if "ERR_TUNNEL_CONNECTION_FAILED" in msg:
            return "Proxy lỗi (ERR_TUNNEL_CONNECTION_FAILED) — tắt proxy hoặc kiểm tra VPSTTT/whitelist IP"
        if "ERR_PROXY" in msg or "ERR_CONNECTION" in msg:
            return f"Kết nối mạng/proxy lỗi: {msg[:200]}"
        return msg[:500]

    def _get_session_data(self) -> tuple[Optional[int], Optional[str], Optional[str]]:
        with get_session() as session:
            repo = Repository(session)
            traffic_session = repo.get_traffic_session(self.session_id)
            if not traffic_session:
                return None, None, None
            campaign = repo.get_traffic_campaign(traffic_session.campaign_id)
            if not campaign:
                return None, None, None
            target = campaign.target_website
            if traffic_session.phien_id:
                phien = repo.get_traffic_phien(traffic_session.phien_id)
                if phien:
                    target = phien.target_website
            keyword = (
                self._keyword_override
                or traffic_session.keyword
                or campaign.keyword
            )
            if traffic_session.search_engine:
                self._search_engine_name = traffic_session.search_engine
                self._search_engine = get_search_engine(self._search_engine_name)
            return campaign.id, keyword, target

    def _search_ctx(self) -> SearchEngineContext:
        return SearchEngineContext(
            page=self.page,
            trace=self._trace,
            log_action=self._log_action,
            human=self._human,
            is_cancelled=self._is_cancelled,
            short_error=self._short_error,
        )

    def _setup_proxy(self) -> Optional[dict]:
        if self._fixed_proxy is not None:
            self._trace("proxy_fixed_phien", public_ip=self._fixed_proxy.get("public_ip"))
            if self._fixed_proxy.get("url"):
                self._public_ip = str(self._fixed_proxy.get("public_ip") or "")
            return self._fixed_proxy
        if not self.use_proxy:
            self._trace("proxy_skip", reason="use_proxy=false")
            return {"proxy": None, "url": None, "public_ip": None}

        if not settings.vpsttt.api_token:
            self._last_error = "Proxy bật nhưng chưa cấu hình vpsttt.api_token"
            if settings.traffic_bot.fallback_direct_on_proxy_fail:
                self._trace("proxy_fallback_direct", reason="no_token")
                self.use_proxy = False
                return {"proxy": None, "url": None, "public_ip": None}
            return None

        try:
            proxy = select_proxy(
                api_token=settings.vpsttt.api_token,
                base_url=settings.vpsttt.api_url,
                api_port=settings.vpsttt.api_port,
                proxy_id=settings.vpsttt.proxy_id,
            )
            if not proxy:
                self._last_error = "Không lấy được proxy từ VPSTTT"
                if settings.traffic_bot.fallback_direct_on_proxy_fail:
                    self._trace("proxy_fallback_direct", reason="select_failed")
                    self.use_proxy = False
                    return {"proxy": None, "url": None, "public_ip": None}
                return None
            proxy_url = build_proxy_url(proxy)
            ip_check = test_proxy_public_ip(proxy)
            if not ip_check.get("success"):
                err = ip_check.get("error") or "Proxy tunnel test failed"
                self._last_error = f"Proxy không kết nối được trước khi mở browser: {err}"
                self._trace("proxy_test_failed", error=err)
                if settings.traffic_bot.fallback_direct_on_proxy_fail:
                    self._trace("proxy_fallback_direct", reason="preflight_failed")
                    self.use_proxy = False
                    return {"proxy": None, "url": None, "public_ip": None}
                return None
            public_ip = str(ip_check.get("ip") or "")
            self._public_ip = public_ip
            self._trace(
                "proxy_ready",
                host=proxy.get("host"),
                port=proxy.get("port"),
                public_ip=public_ip,
            )
            return {"proxy": proxy, "url": proxy_url, "public_ip": public_ip}
        except Exception as exc:
            self._last_error = self._short_error(exc)
            logger.error("Failed to get proxy: %s", exc)
            if settings.traffic_bot.fallback_direct_on_proxy_fail:
                self._trace("proxy_fallback_direct", reason="exception")
                self.use_proxy = False
                return {"proxy": None, "url": None, "public_ip": None}
            return None

    def _release_proxy(self) -> None:
        if self.proxy:
            logger.info("Proxy session ended: %s", self.proxy.get("host"))

    def _mark_session_running(self, proxy_ip: str, proxy_endpoint: str) -> None:
        with get_session() as session:
            repo = Repository(session)
            repo.mark_traffic_session_running(self.session_id, proxy_ip, proxy_endpoint)

    def _mark_session_completed(self) -> None:
        with get_session() as session:
            repo = Repository(session)
            repo.mark_traffic_session_completed(self.session_id, actions_count=self.action_count)

    def _mark_session_failed(
        self,
        error: str,
        *,
        rank: Optional[int] = None,
        serp_page: Optional[int] = None,
        result_url: Optional[str] = None,
    ) -> None:
        with get_session() as session:
            repo = Repository(session)
            repo.mark_traffic_session_failed(
                self.session_id,
                error=error,
                rank=rank,
                serp_page=serp_page,
                result_url=result_url,
            )

    def _mark_session_captcha_blocked(self, error: str) -> None:
        with get_session() as session:
            repo = Repository(session)
            repo.mark_traffic_session_captcha_blocked(self.session_id, error=error)

    def _mark_session_cancelled(self) -> None:
        with get_session() as session:
            repo = Repository(session)
            repo.mark_traffic_session_cancelled(self.session_id)

    def _log_action(
        self,
        action_type: str,
        target_element: Optional[str] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        try:
            with get_session() as session:
                repo = Repository(session)
                repo.log_traffic_action(
                    session_id=self.session_id,
                    action_type=action_type,
                    target_element=target_element,
                    x=x,
                    y=y,
                    metadata=metadata,
                )
                self.action_count += 1
        except Exception as exc:
            logger.warning("Failed to log action: %s", exc)

    def _is_captcha_page(self) -> bool:
        if not self.page:
            return False
        return self._search_engine.is_captcha_page(self._search_ctx())

    def _dismiss_google_interstitials(self) -> None:
        self._search_engine.dismiss_interstitials(self._search_ctx())

    def _init_human_engine(self) -> None:
        self._human = CloakHumanSession(
            self.page,
            log_action=self._log_action,
            profile=self._human_profile,
        )

    def _pick_viewport(self) -> dict[str, int]:
        return pick_viewport_size(
            preferred_widths=settings.traffic_bot.viewport_widths or [1280],
            preferred_heights=settings.traffic_bot.viewport_heights or [720],
        )

    def _google_home_url(self) -> str:
        google_url = settings.seo.google_url.rstrip("/")
        if not google_url.endswith("google.com"):
            google_url = "https://www.google.com"
        hl = settings.traffic_bot.geo_hl
        gl = settings.traffic_bot.geo_gl
        return f"{google_url}/?hl={hl}&gl={gl}"

    def _save_failure_screenshot(self) -> None:
        if not settings.traffic_bot.screenshot_on_failure or not self.page:
            return
        try:
            shots_dir = ROOT_DIR / "logs" / "screenshots"
            shots_dir.mkdir(parents=True, exist_ok=True)
            path = shots_dir / f"session_{self.session_id}.png"
            self.page.screenshot(path=str(path))
            self._trace("failure_screenshot", path=str(path))
        except Exception as exc:
            logger.warning("Screenshot failed: %s", exc)

    def _open_search_home(self) -> tuple[bool, Optional[str]]:
        return self._search_engine.open_home(self._search_ctx())

    def _perform_human_search(self, keyword: str) -> tuple[bool, Optional[str]]:
        return self._search_engine.perform_search(self._search_ctx(), keyword=keyword)

    def _parse_organic_results(self) -> list[dict[str, Any]]:
        parse_js = self._search_engine.parse_organic_js()
        for attempt in range(3):
            if self._is_cancelled():
                return []
            try:
                raw = self.page.evaluate(parse_js)
                results = raw if isinstance(raw, list) else []
                if results:
                    return results
                if attempt < 2:
                    human_pause(1.0, 1.8)
            except Exception as exc:
                self._trace("serp_parse_error", error=str(exc)[:200], attempt=attempt + 1, engine=self._search_engine_name)
                if attempt < 2:
                    human_pause(1.0, 1.8)
        return []

    def _is_on_target_site(self, target_website: str) -> bool:
        try:
            url = self.page.url or ""
        except Exception:
            return False
        if not url or "google." in url.lower():
            return False
        return domain_matches(url, target_website)

    def _find_target_serp_link(self, *, result_url: str, target_website: str) -> Any:
        """Re-query visible SERP link at click time (coordinates from parse go stale)."""
        best: Any = None
        best_score = -1
        for link in self.page.query_selector_all('a[href^="http"]') or []:
            try:
                href = str(link.get_attribute("href") or link.evaluate("el => el.href") or "")
            except Exception:
                continue
            if not href_matches_target(href, target_website, result_url=result_url):
                continue
            if is_skipped_listicle(title="", url=href):
                continue
            try:
                box = link.bounding_box()
            except Exception:
                box = None
            if not box or box.get("width", 0) <= 0 or box.get("height", 0) <= 0:
                continue
            score = 2 if result_url and result_url in href else 1
            if score > best_score:
                best_score = score
                best = link
        return best

    def _wait_for_target_navigation(self, target_website: str, *, timeout_s: float = 18.0) -> bool:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self._is_on_target_site(target_website):
                return True
            human_pause(0.35, 0.55)
        return self._is_on_target_site(target_website)

    def _goto_target_fallback(self, result_url: str, target_website: str) -> bool:
        if not result_url:
            return False
        self._trace("target_goto_fallback", url=result_url[:200])
        try:
            self.page.goto(result_url, timeout=45000, wait_until="domcontentloaded")
            human_pause(0.8, 1.4)
            return self._is_on_target_site(target_website)
        except Exception as exc:
            self._trace("target_goto_fallback_failed", error=str(exc)[:200])
            return False

    def _click_organic_result(self, item: dict[str, Any], page_num: int, target_website: str, all_results: list[dict[str, Any]]) -> bool:
        result_url = str(item.get("url") or "")
        try:
            link = self._find_target_serp_link(result_url=result_url, target_website=target_website)
            if link is not None:
                try:
                    link.evaluate("el => el.scrollIntoView({block: 'center', behavior: 'instant'})")
                except Exception:
                    pass
                human_pause(0.15, 0.35)
                if human_click_element(self.page, link):
                    self._trace("target_click_dom", url=result_url[:200], page=page_num)
                    if self._wait_for_target_navigation(target_website):
                        self._log_action(
                            action_type="target_click",
                            metadata={
                                "target": target_website,
                                "page": page_num,
                                "url": result_url,
                                "method": "dom",
                                "landed": self.page.url,
                            },
                        )
                        return True

            x = float(item.get("x", 0))
            y = float(item.get("y", 0))
            if x <= 0 or y <= 0:
                return self._goto_target_fallback(result_url, target_website)

            decoys = [
                r
                for r in all_results
                if r is not item
                and not is_skipped_listicle(title=str(r.get("title", "")), url=str(r.get("url", "")))
            ]
            random.shuffle(decoys)
            for decoy in decoys[: random.randint(0, min(2, len(decoys)))]:
                dx, dy = float(decoy.get("x", 0)), float(decoy.get("y", 0))
                if dx > 0 and dy > 0:
                    self.page.mouse.move(int(dx + random.uniform(-4, 4)), int(dy + random.uniform(-3, 3)))
                    human_pause(0.12, 0.35)
                    self._log_action(action_type="hover", metadata={"decoy": decoy.get("url", "")})

            scroll_needed = y - random.randint(140, 260)
            if scroll_needed > 0:
                self.page.evaluate(f"window.scrollBy(0, {int(scroll_needed)})")
                human_pause(0.1, 0.25)

            tx, ty = int(x + random.uniform(-3, 3)), int(y + random.uniform(-2, 2))
            self.page.mouse.move(tx, ty)
            human_pause(0.1, 0.28)
            self.page.mouse.click(tx, ty)
            human_pause(0.8, 1.4)
            self._trace("target_click_coords", x=tx, y=ty, page=page_num)

            if self._wait_for_target_navigation(target_website):
                self._log_action(
                    action_type="target_click",
                    metadata={
                        "target": target_website,
                        "page": page_num,
                        "url": result_url,
                        "method": "coords",
                        "landed": self.page.url,
                    },
                )
                return True

            if self._goto_target_fallback(result_url, target_website):
                self._log_action(
                    action_type="target_click",
                    metadata={
                        "target": target_website,
                        "page": page_num,
                        "url": result_url,
                        "method": "goto_fallback",
                        "landed": self.page.url,
                    },
                )
                return True

            self._trace("target_click_no_navigation", serp_url=self.page.url, expected=target_website)
            return False
        except Exception as exc:
            self._trace("target_click_failed", error=str(exc)[:200])
            if self._goto_target_fallback(result_url, target_website):
                return True
            return False

    def _save_rank_tracking(
        self,
        *,
        campaign_id: int,
        keyword: str,
        target_website: str,
        rank: Optional[int],
        serp_page: Optional[int],
        result_url: Optional[str],
        search_keyword: Optional[str] = None,
        fallback_used: bool = False,
    ) -> None:
        query_kw = search_keyword or keyword
        if rank is not None:
            self._search_keyword_used = query_kw
        with get_session() as session:
            repo = Repository(session)
            repo.save_traffic_rank_snapshot(
                session_id=self.session_id,
                campaign_id=campaign_id,
                keyword=keyword,
                website=target_website,
                rank=rank,
                serp_page=serp_page,
                result_url=result_url,
                proxy_ip=self._proxy_ip,
            )
            repo.log_traffic_action(
                session_id=self.session_id,
                action_type="rank_detected",
                metadata={
                    "rank": rank,
                    "serp_page": serp_page,
                    "website": target_website,
                    "keyword": keyword,
                    "search_keyword": query_kw,
                    "fallback_used": fallback_used,
                    "result_url": result_url,
                },
            )
            if rank is not None and serp_page is not None:
                repo.mark_traffic_session_page_found(
                    self.session_id,
                    serp_page=serp_page,
                    rank=rank,
                    result_url=result_url,
                )
            else:
                repo.update_traffic_session(
                    self.session_id,
                    rank=rank,
                    serp_page=serp_page,
                    result_url=result_url,
                )

    def _go_next_serp_page(self) -> bool:
        return self._search_engine.go_next_serp_page(self._search_ctx())

    def _scan_serp_for_target(
        self,
        *,
        campaign_keyword: str,
        search_keyword: str,
        target_website: str,
        campaign_id: int,
        max_pages: int,
        fallback_used: bool = False,
    ) -> tuple[bool, Optional[str]]:
        """Scan up to max_pages SERP. Returns (clicked_ok, error). error set if found but click failed."""
        normalized = normalize_domain(target_website)
        scanned_pages: list[list[dict[str, Any]]] = []

        for page_num in range(1, max_pages + 1):
            self._trace("step7_scan_serp", page=page_num, search_keyword=search_keyword, fallback=fallback_used)
            self._dismiss_google_interstitials()
            explore_duration_ms: int | None = None
            if self._human:
                self._trace("explore_page_start", page=page_num, search_keyword=search_keyword)
                explore_start = time.time()
                self._human.explore_serp_page()
                explore_duration_ms = int((time.time() - explore_start) * 1000)
                self._trace("explore_page_done", page=page_num, duration_ms=explore_duration_ms)
            else:
                human_pause(1.0, 2.0)

            results = self._parse_organic_results()
            scanned_pages.append(results)
            sample_urls = [r.get("url", "") for r in results[:8]]
            rank_result, found_page, result_url, target_link = find_target_rank_in_pages(
                pages=scanned_pages,
                target_website=target_website,
            )
            cumulative_rank = sum(len(page) for page in scanned_pages)
            self._trace(
                "serp_scanned",
                page=page_num,
                organic_count=len(results),
                sample_urls=sample_urls,
                looking_for=normalized,
                cumulative_rank=cumulative_rank,
                rank=rank_result,
                search_keyword=search_keyword,
            )

            debug_path = self._debug_capture.capture_serp_page(
                self.page,
                page_num,
                results,
                keyword=search_keyword,
                target=target_website,
                rank_found=rank_result,
                cumulative_rank=cumulative_rank,
                explore_duration_ms=explore_duration_ms,
            )
            if debug_path:
                self._trace("serp_debug_captured", page=page_num, path=str(debug_path))

            if rank_result is not None and found_page is not None and target_link is not None:
                self._trace(
                    "step8_target_found",
                    page=found_page,
                    url=result_url,
                    rank=rank_result,
                    search_keyword=search_keyword,
                    fallback=fallback_used,
                )
                self._found_serp_page = found_page
                self._found_rank = rank_result
                self._found_result_url = result_url
                self._save_rank_tracking(
                    campaign_id=campaign_id,
                    keyword=campaign_keyword,
                    target_website=target_website,
                    rank=rank_result,
                    serp_page=found_page,
                    result_url=result_url,
                    search_keyword=search_keyword,
                    fallback_used=fallback_used,
                )
                if self._click_organic_result(target_link, found_page, target_website, results):
                    return True, None
                return False, f"Tìm thấy {normalized} nhưng click thất bại"

            if page_num < max_pages and self._go_next_serp_page():
                self._trace("serp_pagination_ok", from_page=page_num)
                self._trace("serp_next_page", from_page=page_num)
                human_pause(0.3, 0.55)
                continue

            if page_num < max_pages:
                pagination_diag = self._debug_capture.diagnose_pagination(self.page)
                self._trace("serp_pagination_failed", from_page=page_num, **pagination_diag)
            break

        return False, None

    def _phase1_google_search(
        self,
        keyword: str,
        target_website: str,
        *,
        campaign_id: int,
    ) -> tuple[bool, Optional[str]]:
        """Search home → primary keyword (N pages) → optional fallback keyword+brand (N pages) → click target."""
        self._trace("phase1_start", keyword=keyword, target=target_website, engine=self._search_engine_name)
        normalized = normalize_domain(target_website)
        max_pages = settings.traffic_bot.max_pages_search

        try:
            ok, err = self._open_search_home()
            if not ok:
                self._log_action(action_type="error", metadata={"phase": "google_home", "error": err})
                return False, err

            ok, err = self._perform_human_search(keyword)
            if not ok:
                if err and "CAPTCHA" in err:
                    self._log_action(action_type="captcha_blocked", metadata={"message": err})
                return False, err

            if self._is_captcha_page():
                msg = "CAPTCHA trên trang kết quả"
                self._log_action(action_type="captcha_blocked", metadata={"url": self.page.url})
                return False, msg

            clicked, scan_err = self._scan_serp_for_target(
                campaign_keyword=keyword,
                search_keyword=keyword,
                target_website=target_website,
                campaign_id=campaign_id,
                max_pages=max_pages,
                fallback_used=False,
            )
            if clicked:
                return True, None
            if scan_err:
                return False, scan_err

            fallback_kw: Optional[str] = None
            if settings.traffic_bot.keyword_fallback_enabled:
                fallback_kw = build_fallback_keyword(keyword, target_website)
                if fallback_kw:
                    self._trace("keyword_fallback_start", primary=keyword, fallback=fallback_kw)
                    ok, err = self._open_search_home()
                    if not ok:
                        return False, err
                    ok, err = self._perform_human_search(fallback_kw)
                    if not ok:
                        return False, err
                    if self._is_captcha_page():
                        return False, "CAPTCHA trên trang kết quả (fallback)"
                    self._trace("keyword_fallback_search", fallback=fallback_kw)
                    clicked, scan_err = self._scan_serp_for_target(
                        campaign_keyword=keyword,
                        search_keyword=fallback_kw,
                        target_website=target_website,
                        campaign_id=campaign_id,
                        max_pages=max_pages,
                        fallback_used=True,
                    )
                    if clicked:
                        return True, None
                    if scan_err:
                        return False, scan_err
                    self._trace("keyword_fallback_miss", fallback=fallback_kw, pages=max_pages)

            msg = f"Không tìm thấy '{normalized}' trong {max_pages} trang SERP (keyword: {keyword})"
            if fallback_kw:
                msg += f" + {max_pages} trang fallback ({fallback_kw})"
            self._save_rank_tracking(
                campaign_id=campaign_id,
                keyword=keyword,
                target_website=target_website,
                rank=None,
                serp_page=None,
                result_url=None,
                search_keyword=fallback_kw or keyword,
                fallback_used=bool(fallback_kw),
            )
            self._log_action(
                action_type="target_not_found",
                metadata={
                    "target": target_website,
                    "keyword": keyword,
                    "fallback_keyword": fallback_kw,
                    "pages_scanned": max_pages,
                    "pages_scanned_fallback": max_pages if fallback_kw else 0,
                },
            )
            return False, msg

        except Exception as exc:
            err = self._short_error(exc)
            self._last_error = err
            self._log_action(action_type="error", metadata={"phase": "google_search", "error": err})
            self._trace("phase1_exception", error=err)
            return False, err

    def _target_site_dwell_seconds(self) -> float:
        lo = float(settings.traffic_bot.target_site_dwell_seconds_min)
        hi = float(settings.traffic_bot.target_site_dwell_seconds_max)
        if hi < lo:
            hi = lo
        return random.uniform(lo, hi)

    def _page_dwell_seconds(self, target_website: str) -> float:
        profiles = settings.traffic_bot.dwell_profiles or {}
        host = normalize_domain(target_website)
        if any(k in host for k in ("shop", "store", "mart")):
            key = "shop"
        elif any(k in host for k in ("blog", "news", "post")):
            key = "blog"
        else:
            key = "default"
        bounds = profiles.get(key, profiles.get("default", [4, 7]))
        lo = min(float(bounds[0]), settings.traffic_bot.page_dwell_seconds_max)
        hi = min(float(bounds[1]), settings.traffic_bot.page_dwell_seconds_max)
        lo = max(lo, settings.traffic_bot.page_dwell_seconds_min)
        hi = max(hi, lo)
        return random.uniform(lo, hi)

    def _phase2_browse_website(self, target_website: str) -> int:
        logger.info("PHASE 2: Browse Website")
        self._trace("phase2_start", url=self.page.url)

        if self._is_cancelled():
            return 0

        try:
            if not self._is_on_target_site(target_website) and self._found_result_url:
                self._trace("phase2_not_on_target", url=self.page.url)
                if not self._goto_target_fallback(self._found_result_url, target_website):
                    self._log_action(
                        action_type="error",
                        metadata={"phase": "browse_website", "error": "Không vào được website đích sau phase1"},
                    )
                    return 0

            self._handle_site_consent()
            try:
                self.page.wait_for_load_state("domcontentloaded", timeout=8000)
            except Exception:
                logger.warning("DOM load timeout, continuing...")

            human_pause(0.3, 0.8)
            page_title = ""
            try:
                page_title = self.page.title() or ""
            except Exception:
                pass
            if is_skipped_listicle(title=page_title, url=self.page.url or ""):
                self._log_action(
                    action_type="skip_listicle",
                    metadata={"url": self.page.url, "title": page_title[:200]},
                )
                self._trace("phase2_skip_listicle", url=self.page.url, title=page_title[:120])
                return 0

            dwell_seconds = self._target_site_dwell_seconds()
            self._log_action(
                action_type="page_load",
                metadata={"url": self.page.url, "dwell_seconds": round(dwell_seconds, 1)},
            )

            normalized = normalize_domain(target_website)

            if not self._human:
                self._init_human_engine()
            start_count = self.action_count
            self._human.browse_target_site(
                target_domain=normalized,
                dwell_seconds=dwell_seconds,
            )
            action_count = self.action_count - start_count

            self._trace("phase2_done", actions=action_count, dwell_seconds=round(dwell_seconds, 1), clicked_internal=True)
            return action_count

        except Exception as exc:
            err = self._short_error(exc)
            self._log_action(action_type="error", metadata={"phase": "browse_website", "error": err})
            return 0

    def _handle_site_consent(self) -> bool:
        consent_selectors = [
            'button[id*="accept"]',
            'button[class*="accept"]',
            '[aria-label*="Accept"]',
            '[aria-label*="Đồng ý"]',
            '#onetrust-accept-btn-handler',
        ]
        for selector in consent_selectors:
            if human_click_selector(self.page, selector):
                human_pause(1.0, 2.0)
                self._log_action(action_type="click", metadata={"target": "site_consent", "selector": selector})
                return True
        return False

    def _hold_browser_on_failure(self) -> None:
        hold = settings.traffic_bot.failure_browser_hold_seconds
        if hold > 0 and self.browser:
            self._trace("failure_hold", seconds=hold, url=self.page.url if self.page else None)
            logger.info("Giữ browser mở %ss để debug...", hold)
            time.sleep(hold)

    def _cleanup(self, *, hold_on_failure: bool = False) -> None:
        if hold_on_failure:
            self._hold_browser_on_failure()
        if self.browser:
            try:
                self.browser.close()
                logger.info("Browser closed")
            except Exception as exc:
                logger.warning("Error closing browser: %s", exc)
        self._release_proxy()

    def run(self) -> bool:
        logger.info("Starting traffic session: %s", self.session_id)
        self._trace("session_start", use_proxy=self.use_proxy)

        try:
            if self._is_cancelled():
                self._mark_session_cancelled()
                self._finalize_debug(status="cancelled")
                return False

            campaign_id, keyword, target_website = self._get_session_data()
            if not all([campaign_id, keyword, target_website]):
                self._mark_session_failed("Session data not found")
                self._finalize_debug(status="failed", error="Session data not found")
                return False

            self._trace("campaign_loaded", campaign_id=campaign_id, keyword=keyword, target=target_website)
            self._debug_capture.set_session_meta(
                campaign_id=campaign_id,
                keyword=keyword,
                target_website=target_website,
            )

            proxy_data = self._setup_proxy()
            if proxy_data is None:
                err = self._last_error or "Failed to setup proxy"
                self._mark_session_failed(err)
                self._finalize_debug(status="failed", error=err)
                return False

            self.proxy = proxy_data["proxy"]
            proxy_url = proxy_data["url"]
            public_ip = proxy_data.get("public_ip")

            self._trace("browser_launch_start", headless=False, proxy=bool(proxy_url))
            try:
                viewport = self._pick_viewport()
                win_w, win_h = outer_window_size(viewport)
                launch_kwargs: dict[str, Any] = {"humanize": True, "headless": False}
                if proxy_url:
                    launch_kwargs["proxy"] = proxy_url
                    launch_kwargs["geoip"] = True
                launch_args = [
                    f"--window-size={win_w},{win_h}",
                    "--window-position=8,8",
                ]
                if settings.traffic_bot.fingerprint_seed:
                    launch_args.append(f"--fingerprint={settings.traffic_bot.fingerprint_seed}")
                launch_kwargs["args"] = launch_args
                self.browser = launch(**launch_kwargs)
                self.page = self.browser.new_page()
                self.page.set_viewport_size(viewport)
                self._init_human_engine()
                self._trace("browser_launched", ok=True, viewport=viewport, window=f"{win_w}x{win_h}")
            except Exception as exc:
                err = self._short_error(exc)
                self._mark_session_failed(f"Browser launch failed: {err}")
                self._finalize_debug(status="failed", error=f"Browser launch failed: {err}")
                return False

            if self.proxy:
                proxy_ip = public_ip or self.proxy.get("host", "") or self.proxy.get("ip", "")
                proxy_endpoint = proxy_url or ""
            else:
                proxy_ip = "direct"
                proxy_endpoint = "none"
            self._proxy_ip = str(proxy_ip)
            self._mark_session_running(str(proxy_ip), proxy_endpoint)
            self._debug_capture.set_session_meta(proxy_ip=str(proxy_ip))

            target_found, phase1_error = self._phase1_google_search(
                keyword,
                target_website,
                campaign_id=campaign_id,
            )
            if self._is_cancelled():
                self._mark_session_cancelled()
                self._finalize_debug(status="cancelled")
                self._cleanup()
                return False

            if not target_found:
                msg = phase1_error or "Phase 1 failed without specific error"
                if phase1_error and "CAPTCHA" in phase1_error.upper():
                    self._mark_session_captcha_blocked(msg)
                    self._finalize_debug(status="captcha_blocked", error=msg)
                else:
                    self._mark_session_failed(
                        msg,
                        rank=self._found_rank,
                        serp_page=self._found_serp_page,
                        result_url=self._found_result_url,
                    )
                    self._finalize_debug(status="failed", error=msg)
                self._save_failure_screenshot()
                self._cleanup(hold_on_failure=True)
                return False

            self._phase2_browse_website(target_website)
            if self._is_cancelled():
                self._mark_session_cancelled()
                self._finalize_debug(status="cancelled")
                self._cleanup()
                return False

            with get_session() as session:
                Repository(session).mark_traffic_session_completed(
                    self.session_id,
                    actions_count=self.action_count,
                    page_found=True,
                    rank=self._found_rank,
                    serp_page=self._found_serp_page,
                    result_url=self._found_result_url,
                )
            self._trace("session_completed", actions=self.action_count)
            self._finalize_debug(status="completed")
            self._cleanup()
            return True

        except Exception as exc:
            err = self._short_error(exc)
            logger.exception("Traffic session failed: %s", exc)
            self._mark_session_failed(err)
            self._save_failure_screenshot()
            self._finalize_debug(status="failed", error=err)
            self._cleanup(hold_on_failure=True)
            return False

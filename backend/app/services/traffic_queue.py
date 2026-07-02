"""Background worker for traffic phiên (1 IP, many browser runs)."""



from __future__ import annotations



import logging

import random

import threading

import time

from concurrent.futures import Future, ThreadPoolExecutor, as_completed

from typing import Any, Callable, Optional



import requests



from app.config import settings

from app.db.repository import Repository, get_session

from app.proxy.vpsttt_manager import VpstttProxyManager

from app.services.phien_proxy import assign_phien_proxy, maybe_rotate_after_phien

from app.services.phien_utils import (

    build_browser_tasks,

    campaign_engines_list,

    campaign_keywords_list,

    chunk_keywords_for_phien,

    parse_keywords,

    parse_search_engines,

    serialize_keywords,

    serialize_search_engines,

)

from app.services.traffic_runner import TrafficRunner



log = logging.getLogger(__name__)



_event_listeners: list[Callable[[dict[str, Any]], None]] = []





def subscribe_traffic_events(callback: Callable[[dict[str, Any]], None]) -> None:

    _event_listeners.append(callback)





def emit_traffic_event(event: dict[str, Any]) -> None:

    for cb in list(_event_listeners):

        try:

            cb(event)

        except Exception as exc:

            log.warning("Traffic event listener error: %s", exc)





def _effective_max_concurrent_browsers() -> int:

    return max(1, min(8, settings.traffic_bot.max_concurrent_browsers))





class TrafficQueue:

    _instance: Optional["TrafficQueue"] = None

    _lock = threading.Lock()



    def __init__(self) -> None:

        self._running = False

        self._cancel_requested = False

        self._current_campaign_id: Optional[int] = None

        self._current_phien_id: Optional[int] = None

        self._current_session_id: Optional[int] = None

        self._active_session_ids: set[int] = set()

        self._runners_lock = threading.Lock()

        self._active_runners: dict[int, TrafficRunner] = {}

        self._thread: Optional[threading.Thread] = None

        self._cancel_event = threading.Event()

        self._proxy_manager: Optional[VpstttProxyManager] = None

        if settings.vpsttt.enabled and settings.vpsttt.api_token:

            self._proxy_manager = VpstttProxyManager(

                api_token=settings.vpsttt.api_token,

                proxy_id=settings.vpsttt.proxy_id or 0,

                api_url=settings.vpsttt.api_url,

                api_port=settings.vpsttt.api_port,

                rotate_after_sessions=settings.vpsttt.rotate_after_sessions,

                rotation_wait_seconds=settings.vpsttt.rotation_wait_seconds,

            )



    @classmethod

    def get(cls) -> "TrafficQueue":

        with cls._lock:

            if cls._instance is None:

                cls._instance = TrafficQueue()

            return cls._instance



    @property

    def is_running(self) -> bool:

        return self._running



    @property

    def current_campaign_id(self) -> Optional[int]:

        return self._current_campaign_id



    @property

    def current_phien_id(self) -> Optional[int]:

        return self._current_phien_id



    @property

    def current_session_id(self) -> Optional[int]:

        return self._current_session_id



    def get_status(self) -> dict[str, Any]:

        with self._runners_lock:

            active_ids = sorted(self._active_session_ids)

        return {

            "running": self._running,

            "current_campaign_id": self._current_campaign_id,

            "current_phien_id": self._current_phien_id,

            "current_session_id": self._current_session_id,

            "active_session_ids": active_ids,

            "active_browser_count": len(active_ids),

            "max_concurrent_browsers": _effective_max_concurrent_browsers(),

            "cancel_requested": self._cancel_requested,

            "dev_mode": settings.app.dev_mode,

        }



    def get_proxy_stats(self) -> dict[str, Any]:

        if self._proxy_manager:

            return self._proxy_manager.get_stats()

        return {"enabled": False}



    def rotate_proxy(self, *, force: bool = True) -> dict[str, Any]:

        if not self._proxy_manager:

            return {"success": False, "error": "VPSTTT not configured"}

        if self._running and not force:

            return {"success": False, "error": "Cannot rotate while queue running"}

        proxy_id = settings.vpsttt.proxy_id

        if not proxy_id:

            return {"success": False, "error": "vpsttt.proxy_id not set in config"}

        return self._proxy_manager.rotate_proxy(force=force)



    def start_campaign(self, campaign_id: int, *, use_proxy: bool) -> dict[str, Any]:

        with self._lock:

            if self._running:

                return {"started": False, "error": "Traffic queue already running"}

            self._running = True

            self._cancel_requested = False

            self._cancel_event.clear()

            self._current_campaign_id = campaign_id

            self._current_phien_id = None

            self._current_session_id = None

            self._thread = threading.Thread(

                target=self._run_campaign,

                args=(campaign_id, use_proxy),

                daemon=True,

            )

            self._thread.start()

            return {"started": True, "campaign_id": campaign_id}



    def start_phien(self, phien_id: int, *, use_proxy: bool) -> dict[str, Any]:

        with self._lock:

            if self._running:

                return {"started": False, "error": "Traffic queue already running"}

            self._running = True

            self._cancel_requested = False

            self._cancel_event.clear()

            self._current_phien_id = phien_id

            self._thread = threading.Thread(

                target=self._run_phien,

                args=(phien_id, use_proxy),

                daemon=True,

            )

            self._thread.start()

            return {"started": True, "phien_id": phien_id}



    def cancel(self, *, session_id: Optional[int] = None) -> dict[str, Any]:

        self._cancel_requested = True

        self._cancel_event.set()

        with self._runners_lock:

            runners = list(self._active_runners.values())

        for runner in runners:

            runner.request_cancel()

        emit_traffic_event({

            "type": "cancel_requested",

            "session_id": session_id or self._current_session_id,

            "active_session_ids": sorted(self._active_session_ids),

        })

        return {"ok": True, "message": "Stop requested"}



    def _register_runner(self, session_id: int, runner: TrafficRunner) -> None:

        with self._runners_lock:

            self._active_runners[session_id] = runner

            self._active_session_ids.add(session_id)

            self._current_session_id = session_id



    def _unregister_runner(self, session_id: int) -> None:

        with self._runners_lock:

            self._active_runners.pop(session_id, None)

            self._active_session_ids.discard(session_id)

            if self._current_session_id == session_id:

                self._current_session_id = max(self._active_session_ids) if self._active_session_ids else None



    def _run_browser_task(

        self,

        *,

        phien_id: int,

        campaign_id: int,

        task_keyword: str,

        task_engine: str,

        idx: int,

        total: int,

        use_proxy: bool,

        proxy_data: dict[str, Any],

        proxy_ip: str,

    ) -> bool:

        if self._cancel_requested:

            return False



        db = get_session()

        try:

            repo = Repository(db)

            browser_run = repo.create_traffic_session(

                campaign_id=campaign_id,

                phien_id=phien_id,

                keyword=task_keyword,

                search_engine=task_engine,

            )

            session_id = browser_run.id

        finally:

            db.close()



        emit_traffic_event({

            "type": "browser_run_started",

            "session_id": session_id,

            "phien_id": phien_id,

            "campaign_id": campaign_id,

            "keyword": task_keyword,

            "search_engine": task_engine,

            "index": idx,

            "total": total,

            "proxy_ip": proxy_ip,

        })



        runner = TrafficRunner(

            session_id,

            use_proxy=use_proxy,

            proxy_manager=self._proxy_manager,

            cancel_event=self._cancel_event,

            keyword_override=task_keyword,

            search_engine=task_engine,

            fixed_proxy=proxy_data,

        )

        self._register_runner(session_id, runner)

        try:

            success = runner.run()

        finally:

            self._unregister_runner(session_id)



        db = get_session()

        try:

            repo = Repository(db)

            repo.increment_phien_browser_count(phien_id)

        finally:

            db.close()



        self._maybe_notify_webhook(session_id, success)

        emit_traffic_event({

            "type": "browser_run_finished",

            "session_id": session_id,

            "phien_id": phien_id,

            "success": success,

            "keyword": task_keyword,

            "search_engine": task_engine,

            "index": idx,

            "total": total,

        })

        return success



    def _run_browser_tasks(

        self,

        *,

        phien_id: int,

        campaign_id: int,

        tasks: list[tuple[str, str]],

        use_proxy: bool,

        proxy_data: dict[str, Any],

        proxy_ip: str,

    ) -> int:

        total = len(tasks)

        max_workers = _effective_max_concurrent_browsers()

        completed = 0



        if max_workers == 1:

            for idx, (task_keyword, task_engine) in enumerate(tasks, start=1):

                if self._cancel_requested:

                    break

                self._run_browser_task(

                    phien_id=phien_id,

                    campaign_id=campaign_id,

                    task_keyword=task_keyword,

                    task_engine=task_engine,

                    idx=idx,

                    total=total,

                    use_proxy=use_proxy,

                    proxy_data=proxy_data,

                    proxy_ip=proxy_ip,

                )

                completed += 1

                if idx < total and not self._cancel_requested:

                    delay = random.uniform(

                        settings.traffic_bot.inter_browser_delay_min,

                        settings.traffic_bot.inter_browser_delay_max,

                    )

                    time.sleep(delay)

            return completed



        log.info(

            "Phiên %s: running %s browser tasks with max_concurrent_browsers=%s",

            phien_id,

            total,

            max_workers,

        )

        futures: list[Future[bool]] = []

        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="traffic-browser") as pool:

            for idx, (task_keyword, task_engine) in enumerate(tasks, start=1):

                if self._cancel_requested:

                    break

                futures.append(

                    pool.submit(

                        self._run_browser_task,

                        phien_id=phien_id,

                        campaign_id=campaign_id,

                        task_keyword=task_keyword,

                        task_engine=task_engine,

                        idx=idx,

                        total=total,

                        use_proxy=use_proxy,

                        proxy_data=proxy_data,

                        proxy_ip=proxy_ip,

                    )

                )

                if idx < total and not self._cancel_requested:

                    stagger = random.uniform(

                        settings.traffic_bot.inter_browser_delay_min,

                        settings.traffic_bot.inter_browser_delay_max,

                    ) / max_workers

                    time.sleep(max(0.1, stagger))



            for future in as_completed(futures):

                if self._cancel_requested:

                    for pending in futures:

                        pending.cancel()

                    break

                try:

                    future.result()

                except Exception as exc:

                    log.exception("Browser task failed in worker pool: %s", exc)

                completed += 1



        return completed



    def _run_campaign(self, campaign_id: int, use_proxy: bool) -> None:

        db = get_session()

        repo = Repository(db)

        campaign = repo.get_traffic_campaign(campaign_id)

        if not campaign:

            db.close()

            self._finish()

            return



        phien_count = max(1, campaign.session_count)

        keywords = campaign_keywords_list(campaign)

        engines = campaign_engines_list(campaign)

        if not keywords:

            repo.update_traffic_campaign(campaign_id, status="paused")

            db.close()

            self._finish()

            return



        repo.update_traffic_campaign(campaign_id, status="active")

        emit_traffic_event({

            "type": "campaign_started",

            "campaign_id": campaign_id,

            "phien_count": phien_count,

            "keywords": keywords,

            "search_engines": engines,

            "max_concurrent_browsers": _effective_max_concurrent_browsers(),

        })



        completed_phiens = 0

        for index in range(phien_count):

            if self._cancel_requested:

                repo.update_traffic_campaign(campaign_id, status="paused")

                emit_traffic_event({"type": "campaign_paused", "campaign_id": campaign_id, "completed": completed_phiens})

                db.close()

                self._finish()

                return



            kw_chunk = chunk_keywords_for_phien(

                keywords,

                max_per_phien=settings.traffic_bot.max_keywords_per_phien,

                phien_index=index,

            )

            if not kw_chunk:

                log.info("Phiên %s/%s: no keywords left, skipping", index + 1, phien_count)

                continue

            tasks = build_browser_tasks(kw_chunk, engines)

            phien = repo.create_traffic_phien(

                campaign_id=campaign_id,

                name=f"{campaign.name} — phiên {index + 1}",

                target_website=campaign.target_website,

                keywords=serialize_keywords(kw_chunk),

                search_engines=serialize_search_engines(engines),

                total_browsers=len(tasks),

            )

            self._current_phien_id = phien.id

            self._run_phien_body(phien.id, use_proxy=use_proxy, repo=repo)

            completed_phiens += 1



            if index < phien_count - 1 and not self._cancel_requested:

                delay = random.uniform(

                    settings.traffic_bot.inter_session_delay_min,

                    settings.traffic_bot.inter_session_delay_max,

                )

                log.info("Inter-phien delay %.1fs before phiên %s/%s", delay, index + 2, phien_count)

                time.sleep(delay)



        repo.update_traffic_campaign(campaign_id, status="completed")

        emit_traffic_event({"type": "campaign_completed", "campaign_id": campaign_id, "completed": completed_phiens})

        db.close()

        self._finish()



    def _run_phien(self, phien_id: int, use_proxy: bool) -> None:

        db = get_session()

        repo = Repository(db)

        try:

            self._run_phien_body(phien_id, use_proxy=use_proxy, repo=repo)

        finally:

            db.close()

            self._finish()



    def _run_phien_body(self, phien_id: int, *, use_proxy: bool, repo: Repository) -> None:

        phien = repo.get_traffic_phien(phien_id)

        if not phien:

            return



        keywords = parse_keywords(phien.keywords)

        engines = parse_search_engines(phien.search_engines)

        tasks = build_browser_tasks(keywords, engines)

        if not tasks:

            repo.mark_traffic_phien_failed(phien_id, error="Không có keyword/engine")

            return



        proxy_data = assign_phien_proxy(use_proxy=use_proxy, proxy_manager=self._proxy_manager)

        if proxy_data is None:

            repo.mark_traffic_phien_failed(phien_id, error="Không gán được proxy cho phiên")

            return



        proxy_ip = str(proxy_data.get("public_ip") or "direct")

        proxy_endpoint = proxy_data.get("url") or "none"

        repo.mark_traffic_phien_running(phien_id, proxy_ip=proxy_ip, proxy_endpoint=str(proxy_endpoint))

        if phien.total_browsers != len(tasks):

            repo.update_traffic_phien(phien_id, total_browsers=len(tasks))



        emit_traffic_event({

            "type": "phien_started",

            "phien_id": phien_id,

            "campaign_id": phien.campaign_id,

            "proxy_ip": proxy_ip,

            "total_browsers": len(tasks),

            "keywords": keywords,

            "search_engines": engines,

            "max_concurrent_browsers": _effective_max_concurrent_browsers(),

        })



        completed = self._run_browser_tasks(

            phien_id=phien_id,

            campaign_id=phien.campaign_id,

            tasks=tasks,

            use_proxy=use_proxy,

            proxy_data=proxy_data,

            proxy_ip=proxy_ip,

        )



        if self._cancel_requested:

            emit_traffic_event({"type": "phien_paused", "phien_id": phien_id, "completed": completed})

            return



        repo.mark_traffic_phien_completed(phien_id)

        emit_traffic_event({"type": "phien_completed", "phien_id": phien_id, "completed": completed})

        maybe_rotate_after_phien(use_proxy=use_proxy, proxy_manager=self._proxy_manager)



    def _maybe_notify_webhook(self, session_id: int, success: bool) -> None:

        url = settings.traffic_bot.notify_webhook_url

        if not url:

            return

        try:

            requests.post(

                url,

                json={"session_id": session_id, "success": success, "source": "traffic_bot"},

                timeout=10,

            )

        except Exception as exc:

            log.warning("Webhook notify failed: %s", exc)



    def _finish(self) -> None:

        with self._lock:

            self._running = False

            self._current_campaign_id = None

            self._current_phien_id = None

            self._current_session_id = None

            with self._runners_lock:

                self._active_runners.clear()

                self._active_session_ids.clear()



"""Background job worker for SEO sessions."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Optional

from app.config import settings
from app.db.models import JobStatus
from app.db.repository import Repository, get_session
from app.proxy.vpsttt_manager import VpstttProxyManager
from app.services.seo_runner import SeoRunner

log = logging.getLogger(__name__)


class JobQueue:
    _instance: Optional["JobQueue"] = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._running = False
        self._current_job_id: Optional[int] = None
        self._cancel_requested = False
        self._thread: Optional[threading.Thread] = None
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
    def get(cls) -> "JobQueue":
        with cls._lock:
            if cls._instance is None:
                cls._instance = JobQueue()
            return cls._instance

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def current_job_id(self) -> Optional[int]:
        return self._current_job_id

    def get_proxy_stats(self) -> dict:
        if self._proxy_manager:
            return self._proxy_manager.get_stats()
        return {"enabled": False}

    def rotate_proxy(self, force: bool = True) -> dict:
        if not self._proxy_manager:
            return {"success": False, "error": "VPSTTT not configured"}
        if self._running and not force:
            return {"success": False, "error": "Cannot rotate while job running"}
        proxy_id = settings.vpsttt.proxy_id
        if not proxy_id:
            return {"success": False, "error": "vpsttt.proxy_id not set in config"}
        return self._proxy_manager.rotate_proxy(force=force)

    def start_job(self, job_id: int, *, use_proxy: bool = False) -> bool:
        with self._lock:
            if self._running:
                return False
            self._running = True
            self._current_job_id = job_id
            self._cancel_requested = False
            self._thread = threading.Thread(
                target=self._run_job,
                args=(job_id, use_proxy),
                daemon=True,
            )
            self._thread.start()
            return True

    def cancel(self) -> None:
        self._cancel_requested = True

    def _run_job(self, job_id: int, use_proxy: bool) -> None:
        db = get_session()
        repo = Repository(db)
        job = repo.get_job(job_id)
        if not job:
            self._finish()
            return

        campaign = repo.get_campaign(job.campaign_id)
        if not campaign:
            repo.update_job_status(job_id, JobStatus.failed, error_message="Campaign not found")
            self._finish()
            return

        keywords = [k.strip() for k in campaign.keywords.splitlines() if k.strip()]
        repo.update_job_status(job_id, JobStatus.running)

        runner = SeoRunner(repo, proxy_manager=self._proxy_manager)
        completed = 0

        for keyword in keywords:
            if self._cancel_requested:
                repo.update_job_status(job_id, JobStatus.cancelled, completed_keywords=completed)
                self._finish()
                return

            seo_session = repo.create_seo_session(job_id, campaign.id, keyword, campaign.website)
            asyncio.run(
                runner.run_keyword_session(
                    session_id=seo_session.id,
                    keyword=keyword,
                    website=campaign.website,
                    campaign_id=campaign.id,
                    use_proxy=use_proxy,
                )
            )
            completed += 1
            repo.update_job_status(job_id, JobStatus.running, completed_keywords=completed)

            if use_proxy and self._proxy_manager and self._proxy_manager.should_rotate(active_browsers=0):
                self._proxy_manager.rotate_proxy()

        repo.update_job_status(job_id, JobStatus.completed, completed_keywords=completed)
        self._finish()

    def _finish(self) -> None:
        with self._lock:
            self._running = False
            self._current_job_id = None

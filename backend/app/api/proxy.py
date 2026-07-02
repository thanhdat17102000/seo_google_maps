"""VPSTTT proxy API routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.proxy.vpsttt_api import test_vpsttt_connection
from app.services.job_queue import JobQueue

router = APIRouter(prefix="/proxy", tags=["proxy"])


@router.get("/status")
def proxy_status():
    queue = JobQueue.get()
    stats = queue.get_proxy_stats()
    return {
        "enabled": settings.vpsttt.enabled,
        "configured": bool(settings.vpsttt.api_token),
        "proxy_id": settings.vpsttt.proxy_id,
        **stats,
    }


@router.post("/rotate")
def rotate_proxy():
    queue = JobQueue.get()
    return queue.rotate_proxy(force=True)


@router.get("/test")
def test_connection():
    if not settings.vpsttt.api_token:
        return {"success": False, "error": "VPSTTT_API_TOKEN not configured"}
    return test_vpsttt_connection(
        settings.vpsttt.api_token,
        base_url=settings.vpsttt.api_url,
        api_port=settings.vpsttt.api_port,
    )

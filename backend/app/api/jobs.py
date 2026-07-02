"""Job API routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException

from app.db.repository import Repository, get_session
from app.services.job_queue import JobQueue

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/start/{campaign_id}")
def start_job(campaign_id: int, use_proxy: Optional[bool] = None):
    resolved_use_proxy = False if use_proxy is None else use_proxy
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.get_campaign(campaign_id)
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        keywords = [k.strip() for k in campaign.keywords.splitlines() if k.strip()]
        if not keywords:
            raise HTTPException(status_code=400, detail="No keywords in campaign")
        job = repo.create_job(campaign_id, len(keywords))

    queue = JobQueue.get()
    if not queue.start_job(job.id, use_proxy=resolved_use_proxy):
        raise HTTPException(status_code=409, detail="A job is already running")
    return {"job_id": job.id, "status": "started", "use_proxy": resolved_use_proxy}


@router.get("")
def list_jobs(limit: int = 50):
    with get_session() as session:
        repo = Repository(session)
        jobs = repo.list_jobs(limit=limit)
        return [
            {
                "id": j.id,
                "campaign_id": j.campaign_id,
                "status": j.status.value,
                "total_keywords": j.total_keywords,
                "completed_keywords": j.completed_keywords,
                "error_message": j.error_message,
                "created_at": j.created_at.isoformat(),
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in jobs
        ]


@router.get("/status")
def job_status():
    queue = JobQueue.get()
    return {
        "running": queue.is_running,
        "current_job_id": queue.current_job_id,
    }


@router.post("/cancel")
def cancel_job():
    queue = JobQueue.get()
    if not queue.is_running:
        return {"ok": False, "message": "No job running"}
    queue.cancel()
    return {"ok": True}

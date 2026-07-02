"""History and session detail API."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException

from app.api.pagination import clamp_page_size, page_to_offset, paginated
from app.db.repository import Repository, get_session

router = APIRouter(prefix="/history", tags=["history"])


@router.get("/sessions")
def list_sessions(
    page: int = 1,
    page_size: int = 20,
    job_id: int | None = None,
):
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_seo_sessions(job_id=job_id)
        sessions = repo.list_seo_sessions(limit=page_size, offset=offset, job_id=job_id)
        items = [
            {
                "id": s.id,
                "job_id": s.job_id,
                "campaign_id": s.campaign_id,
                "keyword": s.keyword,
                "website": s.website,
                "status": s.status.value,
                "rank": s.rank,
                "serp_page": s.serp_page,
                "result_url": s.result_url,
                "clicked": s.clicked,
                "proxy_ip": s.proxy_ip,
                "duration_seconds": s.duration_seconds,
                "error_message": s.error_message,
                "created_at": s.created_at.isoformat(),
                "finished_at": s.finished_at.isoformat() if s.finished_at else None,
            }
            for s in sessions
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/sessions/{session_id}/actions")
def list_seo_session_actions(
    session_id: int,
    page: int = 1,
    page_size: int = 20,
):
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        seo_session = repo.get_seo_session(session_id)
        if not seo_session:
            raise HTTPException(status_code=404, detail="Session not found")
        total = repo.count_action_logs(session_id)
        actions = repo.list_actions(session_id, limit=page_size, offset=offset)
        items = [
            {
                "id": a.id,
                "action_type": a.action_type,
                "params": json.loads(a.params_json),
                "created_at": a.created_at.isoformat(),
            }
            for a in actions
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/sessions/{session_id}")
def get_session_detail(session_id: int):
    with get_session() as session:
        repo = Repository(session)
        seo_session = repo.get_seo_session(session_id)
        if not seo_session:
            raise HTTPException(status_code=404, detail="Session not found")
        actions = repo.list_actions(session_id)
        return {
            "session": {
                "id": seo_session.id,
                "keyword": seo_session.keyword,
                "website": seo_session.website,
                "status": seo_session.status.value,
                "rank": seo_session.rank,
                "serp_page": seo_session.serp_page,
                "result_url": seo_session.result_url,
                "clicked": seo_session.clicked,
                "proxy_ip": seo_session.proxy_ip,
                "proxy_endpoint": seo_session.proxy_endpoint,
                "duration_seconds": seo_session.duration_seconds,
                "error_message": seo_session.error_message,
            },
            "actions": [
                {
                    "id": a.id,
                    "action_type": a.action_type,
                    "params": json.loads(a.params_json),
                    "created_at": a.created_at.isoformat(),
                }
                for a in actions
            ],
        }


@router.get("/ranks")
def list_ranks(
    campaign_id: int | None = None,
    keyword: str | None = None,
    website: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_rank_snapshots(
            campaign_id=campaign_id,
            keyword=keyword,
            website=website,
        )
        snapshots = repo.list_rank_snapshots(
            campaign_id=campaign_id,
            keyword=keyword,
            website=website,
            limit=page_size,
            offset=offset,
        )
        items = [
            {
                "id": r.id,
                "session_id": r.session_id,
                "campaign_id": r.campaign_id,
                "keyword": r.keyword,
                "website": r.website,
                "rank": r.rank,
                "serp_page": r.serp_page,
                "result_url": r.result_url,
                "proxy_ip": r.proxy_ip,
                "created_at": r.created_at.isoformat(),
            }
            for r in snapshots
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/ranks/latest")
def get_latest_rank(keyword: str, website: str):
    with get_session() as session:
        repo = Repository(session)
        latest = repo.get_latest_rank(keyword=keyword, website=website)
        if not latest:
            raise HTTPException(status_code=404, detail="No rank data found")
        return latest

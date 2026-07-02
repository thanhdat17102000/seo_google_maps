"""Traffic Bot API routes."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import zipfile
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.pagination import clamp_page_size, page_to_offset, paginated
from app.config import settings
from app.db.repository import Repository, get_session
from app.services.debug_session import debug_bundle_exists, debug_session_dir
from app.services.traffic_queue import TrafficQueue, subscribe_traffic_events

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/traffic", tags=["traffic"])

_start_rate: dict[str, list[float]] = {}


# =============================================================================
# Traffic Campaign Endpoints
# =============================================================================


@router.post("/campaigns")
def create_campaign(
    name: str,
    keyword: str,
    target_website: str,
    session_count: int = 1,
    keywords: Optional[str] = None,
    search_engines: Optional[str] = None,
):
    """Create a new traffic campaign (session_count = số phiên)."""
    from app.services.phien_utils import parse_keywords, serialize_keywords, serialize_search_engines, parse_search_engines

    kw_list = parse_keywords(keywords or keyword, fallback=keyword)
    engines_list = parse_search_engines(search_engines) if search_engines else ["google"]
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.create_traffic_campaign(
            name=name,
            keyword=keyword,
            target_website=target_website,
            session_count=session_count,
            keywords=serialize_keywords(kw_list),
            search_engines=serialize_search_engines(engines_list),
        )
        return {
            "id": campaign.id,
            "name": campaign.name,
            "keyword": campaign.keyword,
            "keywords": kw_list,
            "search_engines": engines_list,
            "target_website": campaign.target_website,
            "session_count": campaign.session_count,
            "phien_count": campaign.session_count,
            "status": campaign.status,
            "created_at": campaign.created_at.isoformat(),
        }


@router.get("/campaigns")
def list_campaigns(
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
):
    """List all traffic campaigns with pagination."""
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_traffic_campaigns(status=status)
        campaigns = repo.list_traffic_campaigns(
            status=status,
            limit=page_size,
            offset=offset,
        )
        items = [
            {
                "id": c.id,
                "name": c.name,
                "keyword": c.keyword,
                "keywords": c.keywords,
                "search_engines": c.search_engines,
                "target_website": c.target_website,
                "session_count": c.session_count,
                "phien_count": c.session_count,
                "status": c.status,
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
            for c in campaigns
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: int):
    """Get a traffic campaign by ID.

    Args:
        campaign_id: Campaign ID

    Returns:
        Campaign data
    """
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.get_traffic_campaign(campaign_id)
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")

        # Get stats
        stats = repo.get_traffic_stats(campaign_id=campaign_id)

        return {
            "id": campaign.id,
            "name": campaign.name,
            "keyword": campaign.keyword,
            "keywords": campaign.keywords,
            "search_engines": campaign.search_engines,
            "target_website": campaign.target_website,
            "session_count": campaign.session_count,
            "phien_count": campaign.session_count,
            "status": campaign.status,
            "created_at": campaign.created_at.isoformat(),
            "updated_at": campaign.updated_at.isoformat(),
            "stats": stats,
        }


@router.put("/campaigns/{campaign_id}")
def update_campaign(campaign_id: int, status: Optional[str] = None):
    """Update a traffic campaign.

    Args:
        campaign_id: Campaign ID
        status: New status

    Returns:
        Updated campaign data
    """
    with get_session() as session:
        repo = Repository(session)
        updates = {}
        if status:
            updates["status"] = status
        campaign = repo.update_traffic_campaign(campaign_id, **updates)
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        return {"id": campaign.id, "status": campaign.status}


@router.delete("/campaigns/all")
def purge_all_campaigns():
    """Delete all traffic campaigns, sessions, and actions."""
    with get_session() as session:
        repo = Repository(session)
        counts = repo.purge_all_traffic_data()
    return {"ok": True, "deleted": counts}


@router.delete("/campaigns/{campaign_id}")
def delete_campaign(campaign_id: int):
    """Delete a traffic campaign.

    Args:
        campaign_id: Campaign ID

    Returns:
        Success message
    """
    with get_session() as session:
        repo = Repository(session)
        if not repo.delete_traffic_campaign(campaign_id):
            raise HTTPException(status_code=404, detail="Campaign not found")
        return {"ok": True}


# =============================================================================
# Traffic Session Endpoints
# =============================================================================


@router.post("/sessions/start")
def start_session(
    campaign_id: int,
    use_proxy: Optional[bool] = None,
):
    """Start traffic sessions for a campaign (runs session_count queue)."""
    if not settings.traffic_bot.enabled:
        raise HTTPException(status_code=503, detail="Traffic bot is disabled")

    client_ip = "local"
    now = datetime.utcnow().timestamp()
    window = _start_rate.setdefault(client_ip, [])
    window[:] = [t for t in window if now - t < 60]
    if len(window) >= settings.app.rate_limit_start_per_minute:
        raise HTTPException(status_code=429, detail="Rate limit exceeded for session start")
    window.append(now)

    resolved_use_proxy = False if use_proxy is None else use_proxy

    with get_session() as session:
        repo = Repository(session)
        campaign = repo.get_traffic_campaign(campaign_id)
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        session_count = campaign.session_count

    queue = TrafficQueue.get()
    result = queue.start_campaign(campaign_id, use_proxy=resolved_use_proxy)
    if not result.get("started"):
        raise HTTPException(status_code=409, detail=result.get("error", "Queue busy"))

    return {
        "queue_started": True,
        "campaign_id": campaign_id,
        "phien_count": session_count,
        "session_count": session_count,
        "use_proxy": resolved_use_proxy,
        "dev_mode": settings.app.dev_mode,
        "message": f"Started queue of {session_count} phiên",
    }


# =============================================================================
# Traffic Phiên Endpoints
# =============================================================================


@router.post("/phien")
def create_phien(
    campaign_id: int,
    *,
    name: str = "",
    keywords: Optional[str] = None,
    search_engines: Optional[str] = None,
    target_website: Optional[str] = None,
):
    from app.services.phien_utils import (
        build_browser_tasks,
        campaign_engines_list,
        campaign_keywords_list,
        parse_keywords,
        parse_search_engines,
        serialize_keywords,
        serialize_search_engines,
    )

    with get_session() as session:
        repo = Repository(session)
        campaign = repo.get_traffic_campaign(campaign_id)
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        kw_list = parse_keywords(keywords) if keywords else campaign_keywords_list(campaign)
        eng_list = parse_search_engines(search_engines) if search_engines else campaign_engines_list(campaign)
        target = target_website or campaign.target_website
        tasks = build_browser_tasks(kw_list, eng_list)
        phien = repo.create_traffic_phien(
            campaign_id=campaign_id,
            name=name or f"Phiên {campaign.name}",
            target_website=target,
            keywords=serialize_keywords(kw_list),
            search_engines=serialize_search_engines(eng_list),
            total_browsers=len(tasks),
        )
        return {
            "id": phien.id,
            "campaign_id": phien.campaign_id,
            "name": phien.name,
            "keywords": kw_list,
            "search_engines": eng_list,
            "target_website": phien.target_website,
            "total_browsers": len(tasks),
            "status": phien.status.value if hasattr(phien.status, "value") else phien.status,
        }


@router.post("/phien/{phien_id}/start")
def start_phien(phien_id: int, use_proxy: Optional[bool] = None):
    if not settings.traffic_bot.enabled:
        raise HTTPException(status_code=503, detail="Traffic bot is disabled")
    resolved_use_proxy = False if use_proxy is None else use_proxy
    with get_session() as session:
        if not Repository(session).get_traffic_phien(phien_id):
            raise HTTPException(status_code=404, detail="Phiên not found")
    queue = TrafficQueue.get()
    result = queue.start_phien(phien_id, use_proxy=resolved_use_proxy)
    if not result.get("started"):
        raise HTTPException(status_code=409, detail=result.get("error", "Queue busy"))
    return {"queue_started": True, "phien_id": phien_id, "use_proxy": resolved_use_proxy}


@router.get("/phien")
def list_phiens(
    campaign_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 20,
):
    from app.services.phien_utils import parse_keywords, parse_search_engines

    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_traffic_phiens(campaign_id=campaign_id)
        phiens = repo.list_traffic_phiens(campaign_id=campaign_id, limit=page_size, offset=offset)
        items = [
            {
                "id": p.id,
                "campaign_id": p.campaign_id,
                "name": p.name,
                "target_website": p.target_website,
                "keywords": parse_keywords(p.keywords),
                "search_engines": parse_search_engines(p.search_engines),
                "proxy_ip": p.proxy_ip,
                "status": p.status.value if hasattr(p.status, "value") else p.status,
                "total_browsers": p.total_browsers,
                "completed_browsers": p.completed_browsers,
                "error_message": p.error_message,
                "started_at": p.started_at.isoformat() if p.started_at else None,
                "ended_at": p.ended_at.isoformat() if p.ended_at else None,
                "created_at": p.created_at.isoformat(),
            }
            for p in phiens
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/phien/{phien_id}")
def get_phien(phien_id: int):
    from app.services.phien_utils import parse_keywords, parse_search_engines

    with get_session() as session:
        repo = Repository(session)
        phien = repo.get_traffic_phien(phien_id)
        if not phien:
            raise HTTPException(status_code=404, detail="Phiên not found")
        browser_runs = repo.list_traffic_sessions(phien_id=phien_id, limit=500)
        return {
            "id": phien.id,
            "campaign_id": phien.campaign_id,
            "name": phien.name,
            "target_website": phien.target_website,
            "keywords": parse_keywords(phien.keywords),
            "search_engines": parse_search_engines(phien.search_engines),
            "proxy_ip": phien.proxy_ip,
            "proxy_endpoint": phien.proxy_endpoint,
            "status": phien.status.value if hasattr(phien.status, "value") else phien.status,
            "total_browsers": phien.total_browsers,
            "completed_browsers": phien.completed_browsers,
            "error_message": phien.error_message,
            "browser_runs": [
                {
                    "id": s.id,
                    "keyword": s.keyword,
                    "search_engine": s.search_engine,
                    "status": s.status.value if hasattr(s.status, "value") else s.status,
                    "rank": s.rank,
                    "serp_page": s.serp_page,
                    "error_message": s.error_message,
                }
                for s in browser_runs
            ],
        }


@router.get("/queue/status")
def queue_status():
    """Get traffic queue status."""
    return TrafficQueue.get().get_status()


@router.post("/sessions/stop")
def stop_session(session_id: Optional[int] = None):
    """Stop the currently running traffic queue/session."""
    return TrafficQueue.get().cancel(session_id=session_id)


@router.get("/proxy/stats")
def traffic_proxy_stats():
    """Get VPSTTT proxy stats for traffic queue."""
    return TrafficQueue.get().get_proxy_stats()


@router.post("/proxy/rotate")
def traffic_rotate_proxy():
    """Force rotate VPSTTT proxy for traffic."""
    return TrafficQueue.get().rotate_proxy(force=True)


@router.get("/events")
async def traffic_events(request: Request):
    """SSE stream for real-time traffic session updates."""
    queue: asyncio.Queue[str] = asyncio.Queue()

    def on_event(event: dict) -> None:
        try:
            queue.put_nowait(json.dumps(event, ensure_ascii=False))
        except Exception:
            pass

    subscribe_traffic_events(on_event)

    async def event_generator():
        yield f"data: {json.dumps({'type': 'connected'})}\n\n"
        while True:
            if await request.is_disconnected():
                break
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield f"data: {msg}\n\n"
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/sessions")
def list_sessions(
    campaign_id: Optional[int] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
):
    """List traffic sessions with pagination and filters."""
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    parsed_from = datetime.fromisoformat(date_from) if date_from else None
    parsed_to = datetime.fromisoformat(date_to) if date_to else None
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_traffic_sessions(
            campaign_id=campaign_id,
            status=status,
            date_from=parsed_from,
            date_to=parsed_to,
        )
        sessions = repo.list_traffic_sessions(
            campaign_id=campaign_id,
            status=status,
            date_from=parsed_from,
            date_to=parsed_to,
            limit=page_size,
            offset=offset,
        )
        items = [
            {
                "id": s.id,
                "campaign_id": s.campaign_id,
                "phien_id": s.phien_id,
                "keyword": s.keyword,
                "search_engine": s.search_engine,
                "status": s.status.value if hasattr(s.status, "value") else s.status,
                "page_found": s.page_found,
                "rank": s.rank,
                "serp_page": s.serp_page,
                "result_url": s.result_url,
                "proxy_ip": s.proxy_ip,
                "actions_count": s.actions_count,
                "duration_seconds": s.duration_seconds,
                "error_message": s.error_message,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                "created_at": s.created_at.isoformat(),
            }
            for s in sessions
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/sessions/{session_id}")
def get_traffic_session_detail(session_id: int):
    """Get a traffic session by ID.

    Args:
        session_id: Session ID

    Returns:
        Session data with actions
    """
    with get_session() as session:
        repo = Repository(session)
        traffic_session = repo.get_traffic_session(session_id)
        if not traffic_session:
            raise HTTPException(status_code=404, detail="Session not found")

        actions = repo.list_traffic_actions(session_id=session_id)

        return {
            "id": traffic_session.id,
            "campaign_id": traffic_session.campaign_id,
            "phien_id": traffic_session.phien_id,
            "keyword": traffic_session.keyword,
            "search_engine": traffic_session.search_engine,
            "status": traffic_session.status.value if hasattr(traffic_session.status, "value") else traffic_session.status,
            "page_found": traffic_session.page_found,
            "rank": traffic_session.rank,
            "serp_page": traffic_session.serp_page,
            "result_url": traffic_session.result_url,
            "proxy_ip": traffic_session.proxy_ip,
            "actions_count": traffic_session.actions_count,
            "duration_seconds": traffic_session.duration_seconds,
            "error_message": traffic_session.error_message,
            "started_at": traffic_session.started_at.isoformat() if traffic_session.started_at else None,
            "ended_at": traffic_session.ended_at.isoformat() if traffic_session.ended_at else None,
            "created_at": traffic_session.created_at.isoformat(),
            "actions": [
                {
                    "id": a.id,
                    "action_type": a.action_type,
                    "target_element": a.target_element,
                    "x": a.x,
                    "y": a.y,
                    "timestamp": a.timestamp.isoformat(),
                }
                for a in actions
            ],
        }


@router.get("/ranks")
def list_traffic_ranks(
    campaign_id: int | None = None,
    keyword: str | None = None,
    website: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    """List traffic rank snapshots for keyword/website tracking."""
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_traffic_rank_snapshots(
            campaign_id=campaign_id,
            keyword=keyword,
            website=website,
        )
        snapshots = repo.list_traffic_rank_snapshots(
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


@router.get("/sessions/{session_id}/actions")
def list_session_actions(
    session_id: int,
    page: int = 1,
    page_size: int = 20,
):
    """Get actions for a session with pagination."""
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        traffic_session = repo.get_traffic_session(session_id)
        if not traffic_session:
            raise HTTPException(status_code=404, detail="Session not found")
        total = repo.count_traffic_actions(session_id)
        actions = repo.list_traffic_actions(
            session_id=session_id,
            limit=page_size,
            offset=offset,
        )
        items = [
            {
                "id": a.id,
                "action_type": a.action_type,
                "target_element": a.target_element,
                "x": a.x,
                "y": a.y,
                "metadata": a.action_data,
                "timestamp": a.timestamp.isoformat(),
            }
            for a in actions
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.get("/sessions/{session_id}/debug-bundle")
def download_debug_bundle(session_id: int):
    """Download SERP debug artifacts as a zip archive."""
    with get_session() as session:
        repo = Repository(session)
        traffic_session = repo.get_traffic_session(session_id)
        if not traffic_session:
            raise HTTPException(status_code=404, detail="Session not found")

    if not debug_bundle_exists(session_id):
        raise HTTPException(status_code=404, detail="Debug bundle not found for this session")

    bundle_dir = debug_session_dir(session_id)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(bundle_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(bundle_dir).as_posix()
                zf.write(file_path, arcname=arcname)
    buffer.seek(0)

    filename = f"session_{session_id}_debug.zip"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# =============================================================================
# Dashboard & Stats
# =============================================================================


@router.get("/dashboard")
def dashboard():
    """Get traffic bot dashboard data."""
    with get_session() as session:
        repo = Repository(session)
        stats = repo.get_traffic_stats()
        campaigns = repo.list_traffic_campaigns(limit=10)
        sessions = repo.list_traffic_sessions(limit=20)
        active_campaigns = repo.count_traffic_campaigns_by_status("active")

        return {
            "campaigns": {
                "total": repo.count_traffic_campaigns(),
                "active": active_campaigns,
            },
            "sessions": {
                "total": stats["total_sessions"],
                "completed": stats["completed"],
                "failed": stats["failed"],
                "running": stats["running"],
                "captcha_blocked": stats.get("captcha_blocked", 0),
                "cancelled": stats.get("cancelled", 0),
            },
            "actions": stats["total_actions"],
            "total_duration_seconds": stats["total_duration_seconds"],
            "queue": TrafficQueue.get().get_status(),
            "recent_campaigns": [
                {
                    "id": c.id,
                    "name": c.name,
                    "keyword": c.keyword,
                    "target_website": c.target_website,
                    "status": c.status,
                    "session_count": c.session_count,
                    "created_at": c.created_at.isoformat(),
                }
                for c in campaigns
            ],
            "recent_sessions": [
                {
                    "id": s.id,
                    "campaign_id": s.campaign_id,
                    "status": s.status.value if hasattr(s.status, "value") else s.status,
                    "actions_count": s.actions_count,
                    "duration_seconds": s.duration_seconds,
                    "error_message": (s.error_message or "")[:80],
                    "created_at": s.created_at.isoformat(),
                }
                for s in sessions
            ],
        }


@router.get("/sessions/export")
def export_sessions_csv(
    campaign_id: Optional[int] = None,
    status: Optional[str] = None,
):
    """Export traffic sessions as CSV."""
    with get_session() as session:
        repo = Repository(session)
        sessions = repo.list_traffic_sessions(
            campaign_id=campaign_id,
            status=status,
            limit=10000,
        )
    lines = ["id,campaign_id,phien_id,keyword,search_engine,status,proxy_ip,actions_count,duration_seconds,error_message,created_at"]
    for s in sessions:
        status_val = s.status.value if hasattr(s.status, "value") else s.status
        err = (s.error_message or "").replace('"', "'")
        lines.append(
            f'{s.id},{s.campaign_id},{s.phien_id or ""},{s.keyword or ""},{s.search_engine or "google"},'
            f'{status_val},{s.proxy_ip or ""},{s.actions_count or 0},'
            f'{s.duration_seconds or ""},"{err}",{s.created_at.isoformat()}'
        )
    csv_body = "\n".join(lines)
    return StreamingResponse(
        iter([csv_body]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=traffic_sessions.csv"},
    )


@router.get("/stats")
def stats(campaign_id: Optional[int] = None):
    """Get traffic statistics.

    Args:
        campaign_id: Optional campaign ID to filter by

    Returns:
        Traffic statistics
    """
    with get_session() as session:
        repo = Repository(session)
        return repo.get_traffic_stats(campaign_id=campaign_id)


@router.get("/charts")
def traffic_charts(campaign_id: Optional[int] = None):
    """Chart data: success rate and error breakdown."""
    with get_session() as session:
        stats = Repository(session).get_traffic_stats(campaign_id=campaign_id)
    total = max(stats["total_sessions"], 1)
    return {
        "success_rate": round(stats["completed"] / total * 100, 1),
        "failure_rate": round(stats["failed"] / total * 100, 1),
        "captcha_rate": round(stats.get("captcha_blocked", 0) / total * 100, 1),
        "avg_duration_seconds": round(stats["total_duration_seconds"] / max(stats["completed"], 1), 1),
        "stats": stats,
    }
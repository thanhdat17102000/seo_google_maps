"""Campaign API routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api.pagination import clamp_page_size, page_to_offset, paginated
from app.db.repository import Repository, get_session

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("")
def list_campaigns_api(page: int = 1, page_size: int = 20):
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        total = repo.count_campaigns()
        campaigns = repo.list_campaigns(limit=page_size, offset=offset)
        items = [
            {
                "id": c.id,
                "name": c.name,
                "website": c.website,
                "keywords": c.keywords,
                "created_at": c.created_at.isoformat(),
            }
            for c in campaigns
        ]
        return paginated(items, total=total, page=max(1, page), page_size=page_size)


@router.post("")
def create_campaign(name: str = Form(...), website: str = Form(...), keywords: str = Form(...)):
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.create_campaign(name=name, website=website, keywords=keywords)
        return {"id": campaign.id, "name": campaign.name}


@router.post("/{campaign_id}/delete")
def delete_campaign(campaign_id: int):
    with get_session() as session:
        repo = Repository(session)
        if not repo.delete_campaign(campaign_id):
            raise HTTPException(status_code=404, detail="Campaign not found")
        return {"ok": True}

"""Database models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class JobStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class SessionStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    captcha_blocked = "captcha_blocked"
    cancelled = "cancelled"


class Campaign(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    website: str = Field(index=True)
    keywords: str  # newline-separated
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Job(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    campaign_id: int = Field(foreign_key="campaign.id", index=True)
    status: JobStatus = Field(default=JobStatus.pending, index=True)
    total_keywords: int = 0
    completed_keywords: int = 0
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class SeoSession(SQLModel, table=True):
    __tablename__ = "seo_session"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    campaign_id: int = Field(foreign_key="campaign.id", index=True)
    keyword: str = Field(index=True)
    website: str
    status: SessionStatus = Field(default=SessionStatus.pending, index=True)
    rank: Optional[int] = None
    serp_page: Optional[int] = None
    result_url: Optional[str] = None
    clicked: bool = False
    proxy_ip: Optional[str] = None
    proxy_endpoint: Optional[str] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class ActionLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="seo_session.id", index=True)
    action_type: str = Field(index=True)
    params_json: str = "{}"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RankSnapshot(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="seo_session.id", index=True)
    campaign_id: int = Field(foreign_key="campaign.id", index=True)
    keyword: str = Field(index=True)
    website: str
    rank: Optional[int] = None
    serp_page: Optional[int] = None
    result_url: Optional[str] = None
    proxy_ip: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Traffic Bot Models
# =============================================================================


class TrafficCampaign(SQLModel, table=True):
    """Traffic campaign — groups multiple phiên (sessions)."""

    __tablename__ = "traffic_campaign"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    keyword: str = Field(index=True)  # legacy single keyword
    keywords: str = Field(default="[]")  # JSON array of keywords
    search_engines: str = Field(default='["google"]')  # JSON array
    target_website: str = Field(index=True)
    session_count: int = Field(default=1)  # number of phiên to run (phien_count)
    status: str = Field(default="pending", index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TrafficPhien(SQLModel, table=True):
    """One phiên = one fixed IP, many browser runs (keyword × engine)."""

    __tablename__ = "traffic_phien"

    id: Optional[int] = Field(default=None, primary_key=True)
    campaign_id: int = Field(foreign_key="traffic_campaign.id", index=True)
    name: str = Field(default="")
    target_website: str = Field(index=True)
    keywords: str = Field(default="[]")
    search_engines: str = Field(default='["google"]')
    proxy_ip: Optional[str] = None
    proxy_endpoint: Optional[str] = None
    status: SessionStatus = Field(default=SessionStatus.pending, index=True)
    total_browsers: int = Field(default=0)
    completed_browsers: int = Field(default=0)
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class TrafficSession(SQLModel, table=True):
    """Browser run — one launch per keyword × search engine within a phiên."""

    __tablename__ = "traffic_session"

    id: Optional[int] = Field(default=None, primary_key=True)
    campaign_id: int = Field(foreign_key="traffic_campaign.id", index=True)
    phien_id: Optional[int] = Field(default=None, foreign_key="traffic_phien.id", index=True)
    keyword: Optional[str] = Field(default=None, index=True)
    search_engine: str = Field(default="google", index=True)
    proxy_ip: Optional[str] = None
    proxy_endpoint: Optional[str] = None
    status: SessionStatus = Field(default=SessionStatus.pending, index=True)
    page_found: bool = Field(default=False)  # Target found in Google results
    rank: Optional[int] = None
    serp_page: Optional[int] = None
    result_url: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    actions_count: int = Field(default=0)
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class TrafficRankSnapshot(SQLModel, table=True):
    """Historical rank snapshot for a traffic session keyword check."""

    __tablename__ = "traffic_rank_snapshot"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="traffic_session.id", index=True)
    campaign_id: int = Field(foreign_key="traffic_campaign.id", index=True)
    keyword: str = Field(index=True)
    website: str = Field(index=True)
    rank: Optional[int] = None
    serp_page: Optional[int] = None
    result_url: Optional[str] = None
    proxy_ip: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class TrafficAction(SQLModel, table=True):
    """Human-like action logged during a traffic session."""

    __tablename__ = "traffic_action"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="traffic_session.id", index=True)
    action_type: str = Field(index=True)  # scroll/click/hover/navigate/pause/highlight
    target_element: Optional[str] = None  # CSS selector or element reference
    x: Optional[int] = None  # Mouse X coordinate
    y: Optional[int] = None  # Mouse Y coordinate
    action_data: Optional[str] = None  # JSON additional data
    timestamp: datetime = Field(default_factory=datetime.utcnow)

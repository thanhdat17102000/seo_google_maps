"""Database session and repository helpers."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from sqlmodel import Session, SQLModel, create_engine, func, select

from app.config import settings
from app.db.models import (
    ActionLog,
    Campaign,
    Job,
    JobStatus,
    RankSnapshot,
    SeoSession,
    SessionStatus,
    TrafficAction,
    TrafficCampaign,
    TrafficPhien,
    TrafficRankSnapshot,
    TrafficSession,
)

engine = create_engine(f"sqlite:///{settings.db_path}", echo=False)


def _table_columns(conn, table: str) -> set[str]:
    rows = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def _migrate_db(conn) -> None:
    traffic_cols = _table_columns(conn, "traffic_session")
    for col, col_type in (
        ("rank", "INTEGER"),
        ("serp_page", "INTEGER"),
        ("result_url", "TEXT"),
        ("phien_id", "INTEGER"),
        ("keyword", "TEXT"),
        ("search_engine", "TEXT DEFAULT 'google'"),
    ):
        if col not in traffic_cols:
            conn.exec_driver_sql(f"ALTER TABLE traffic_session ADD COLUMN {col} {col_type}")

    campaign_cols = _table_columns(conn, "traffic_campaign") if _table_exists(conn, "traffic_campaign") else set()
    for col, col_type in (
        ("keywords", "TEXT DEFAULT '[]'"),
        ("search_engines", 'TEXT DEFAULT \'["google"]\''),
    ):
        if col not in campaign_cols:
            conn.exec_driver_sql(f"ALTER TABLE traffic_campaign ADD COLUMN {col} {col_type}")

    conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_rank_snapshot_keyword_website_created "
        "ON ranksnapshot (keyword, website, created_at)"
    )
    conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_traffic_rank_snapshot_keyword_website_created "
        "ON traffic_rank_snapshot (keyword, website, created_at)"
    )
    conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_traffic_phien_campaign_status "
        "ON traffic_phien (campaign_id, status)"
    )


def _table_exists(conn, table: str) -> bool:
    row = conn.exec_driver_sql(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def init_db() -> None:
    settings.data_path.mkdir(parents=True, exist_ok=True)
    settings.chrome_profiles_path.mkdir(parents=True, exist_ok=True)
    SQLModel.metadata.create_all(engine)
    with engine.connect() as conn:
        _migrate_db(conn)
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_traffic_session_campaign_status_created "
            "ON traffic_session (campaign_id, status, created_at)"
        )
        conn.commit()


def get_session() -> Session:
    return Session(engine)


class Repository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # Campaigns
    def list_campaigns(self, *, limit: int = 100, offset: int = 0) -> list[Campaign]:
        stmt = select(Campaign).order_by(Campaign.id.desc()).offset(offset).limit(limit)
        return list(self.session.exec(stmt).all())

    def count_campaigns(self) -> int:
        return int(self.session.exec(select(func.count()).select_from(Campaign)).one())

    def get_campaign(self, campaign_id: int) -> Optional[Campaign]:
        return self.session.get(Campaign, campaign_id)

    def create_campaign(self, name: str, website: str, keywords: str) -> Campaign:
        campaign = Campaign(name=name, website=website, keywords=keywords.strip())
        self.session.add(campaign)
        self.session.commit()
        self.session.refresh(campaign)
        return campaign

    def delete_campaign(self, campaign_id: int) -> bool:
        campaign = self.get_campaign(campaign_id)
        if not campaign:
            return False
        self.session.delete(campaign)
        self.session.commit()
        return True

    # Jobs
    def create_job(self, campaign_id: int, total_keywords: int) -> Job:
        job = Job(campaign_id=campaign_id, total_keywords=total_keywords)
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def get_job(self, job_id: int) -> Optional[Job]:
        return self.session.get(Job, job_id)

    def list_jobs(self, limit: int = 50) -> list[Job]:
        return list(self.session.exec(select(Job).order_by(Job.id.desc()).limit(limit)).all())

    def update_job_status(
        self,
        job_id: int,
        status: JobStatus,
        *,
        error_message: Optional[str] = None,
        completed_keywords: Optional[int] = None,
    ) -> None:
        job = self.get_job(job_id)
        if not job:
            return
        job.status = status
        if status == JobStatus.running and not job.started_at:
            job.started_at = datetime.utcnow()
        if status in (JobStatus.completed, JobStatus.failed, JobStatus.cancelled):
            job.finished_at = datetime.utcnow()
        if error_message is not None:
            job.error_message = error_message
        if completed_keywords is not None:
            job.completed_keywords = completed_keywords
        self.session.add(job)
        self.session.commit()

    # SEO sessions
    def create_seo_session(self, job_id: int, campaign_id: int, keyword: str, website: str) -> SeoSession:
        seo_session = SeoSession(job_id=job_id, campaign_id=campaign_id, keyword=keyword, website=website)
        self.session.add(seo_session)
        self.session.commit()
        self.session.refresh(seo_session)
        return seo_session

    def get_seo_session(self, session_id: int) -> Optional[SeoSession]:
        return self.session.get(SeoSession, session_id)

    def list_seo_sessions(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
        job_id: Optional[int] = None,
    ) -> list[SeoSession]:
        stmt = select(SeoSession).order_by(SeoSession.id.desc()).offset(offset).limit(limit)
        if job_id is not None:
            stmt = stmt.where(SeoSession.job_id == job_id)
        return list(self.session.exec(stmt).all())

    def count_seo_sessions(self, *, job_id: Optional[int] = None) -> int:
        stmt = select(func.count()).select_from(SeoSession)
        if job_id is not None:
            stmt = stmt.where(SeoSession.job_id == job_id)
        return int(self.session.exec(stmt).one())

    def update_seo_session(
        self,
        session_id: int,
        *,
        status: Optional[SessionStatus] = None,
        rank: Optional[int] = None,
        serp_page: Optional[int] = None,
        result_url: Optional[str] = None,
        clicked: Optional[bool] = None,
        proxy_ip: Optional[str] = None,
        proxy_endpoint: Optional[str] = None,
        duration_seconds: Optional[float] = None,
        error_message: Optional[str] = None,
    ) -> None:
        seo_session = self.get_seo_session(session_id)
        if not seo_session:
            return
        if status == SessionStatus.running and not seo_session.started_at:
            seo_session.started_at = datetime.utcnow()
        if status in (SessionStatus.completed, SessionStatus.failed, SessionStatus.captcha_blocked):
            seo_session.finished_at = datetime.utcnow()
        if status is not None:
            seo_session.status = status
        if rank is not None:
            seo_session.rank = rank
        if serp_page is not None:
            seo_session.serp_page = serp_page
        if result_url is not None:
            seo_session.result_url = result_url
        if clicked is not None:
            seo_session.clicked = clicked
        if proxy_ip is not None:
            seo_session.proxy_ip = proxy_ip
        if proxy_endpoint is not None:
            seo_session.proxy_endpoint = proxy_endpoint
        if duration_seconds is not None:
            seo_session.duration_seconds = duration_seconds
        if error_message is not None:
            seo_session.error_message = error_message
        self.session.add(seo_session)
        self.session.commit()

    def log_action(self, session_id: int, action_type: str, params: dict[str, Any]) -> ActionLog:
        entry = ActionLog(
            session_id=session_id,
            action_type=action_type,
            params_json=json.dumps(params, ensure_ascii=False),
        )
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return entry

    def list_actions(
        self,
        session_id: int,
        *,
        limit: int = 500,
        offset: int = 0,
    ) -> list[ActionLog]:
        return list(
            self.session.exec(
                select(ActionLog)
                .where(ActionLog.session_id == session_id)
                .order_by(ActionLog.id)
                .offset(offset)
                .limit(limit)
            ).all()
        )

    def count_action_logs(self, session_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(ActionLog)
            .where(ActionLog.session_id == session_id)
        )
        return int(self.session.exec(stmt).one())

    def save_rank_snapshot(
        self,
        session_id: int,
        campaign_id: int,
        keyword: str,
        website: str,
        rank: Optional[int],
        serp_page: Optional[int],
        result_url: Optional[str],
        proxy_ip: Optional[str],
    ) -> RankSnapshot:
        snapshot = RankSnapshot(
            session_id=session_id,
            campaign_id=campaign_id,
            keyword=keyword,
            website=website,
            rank=rank,
            serp_page=serp_page,
            result_url=result_url,
            proxy_ip=proxy_ip,
        )
        self.session.add(snapshot)
        self.session.commit()
        self.session.refresh(snapshot)
        return snapshot

    def list_rank_snapshots(
        self,
        *,
        campaign_id: Optional[int] = None,
        keyword: Optional[str] = None,
        website: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[RankSnapshot]:
        stmt = select(RankSnapshot).order_by(RankSnapshot.id.desc()).offset(offset).limit(limit)
        if campaign_id is not None:
            stmt = stmt.where(RankSnapshot.campaign_id == campaign_id)
        if keyword is not None:
            stmt = stmt.where(RankSnapshot.keyword == keyword)
        if website is not None:
            stmt = stmt.where(RankSnapshot.website == website)
        return list(self.session.exec(stmt).all())

    def count_rank_snapshots(
        self,
        *,
        campaign_id: Optional[int] = None,
        keyword: Optional[str] = None,
        website: Optional[str] = None,
    ) -> int:
        stmt = select(func.count()).select_from(RankSnapshot)
        if campaign_id is not None:
            stmt = stmt.where(RankSnapshot.campaign_id == campaign_id)
        if keyword is not None:
            stmt = stmt.where(RankSnapshot.keyword == keyword)
        if website is not None:
            stmt = stmt.where(RankSnapshot.website == website)
        return int(self.session.exec(stmt).one())

    # =========================================================================
    # Traffic Bot Methods
    # =========================================================================

    # Traffic Campaigns
    def create_traffic_campaign(
        self,
        *,
        name: str,
        keyword: str,
        target_website: str,
        session_count: int = 1,
        keywords: Optional[str] = None,
        search_engines: Optional[str] = None,
    ) -> TrafficCampaign:
        from app.services.phien_utils import parse_keywords, serialize_keywords, serialize_search_engines

        kw_list = parse_keywords(keywords or keyword, fallback=keyword)
        campaign = TrafficCampaign(
            name=name,
            keyword=keyword,
            keywords=keywords or serialize_keywords(kw_list),
            search_engines=search_engines or serialize_search_engines(["google"]),
            target_website=target_website,
            session_count=session_count,
        )
        self.session.add(campaign)
        self.session.commit()
        self.session.refresh(campaign)
        return campaign

    def get_traffic_campaign(self, campaign_id: int) -> Optional[TrafficCampaign]:
        return self.session.get(TrafficCampaign, campaign_id)

    def list_traffic_campaigns(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TrafficCampaign]:
        stmt = select(TrafficCampaign).order_by(TrafficCampaign.id.desc()).offset(offset).limit(limit)
        if status is not None:
            stmt = stmt.where(TrafficCampaign.status == status)
        return list(self.session.exec(stmt).all())

    def count_traffic_campaigns(self, *, status: Optional[str] = None) -> int:
        stmt = select(func.count()).select_from(TrafficCampaign)
        if status is not None:
            stmt = stmt.where(TrafficCampaign.status == status)
        return int(self.session.exec(stmt).one())

    def update_traffic_campaign(self, campaign_id: int, **kwargs) -> Optional[TrafficCampaign]:
        campaign = self.get_traffic_campaign(campaign_id)
        if not campaign:
            return None
        for key, value in kwargs.items():
            if hasattr(campaign, key):
                setattr(campaign, key, value)
        campaign.updated_at = datetime.utcnow()
        self.session.add(campaign)
        self.session.commit()
        self.session.refresh(campaign)
        return campaign

    def delete_traffic_campaign(self, campaign_id: int) -> bool:
        campaign = self.get_traffic_campaign(campaign_id)
        if not campaign:
            return False
        sessions = self.list_traffic_sessions(campaign_id=campaign_id, limit=10000)
        snapshots = list(
            self.session.exec(
                select(TrafficRankSnapshot).where(TrafficRankSnapshot.campaign_id == campaign_id)
            ).all()
        )
        for snapshot in snapshots:
            self.session.delete(snapshot)
        for traffic_session in sessions:
            for action in self.list_traffic_actions(session_id=traffic_session.id, limit=10000):
                self.session.delete(action)
            self.session.delete(traffic_session)
        phiens = list(
            self.session.exec(
                select(TrafficPhien).where(TrafficPhien.campaign_id == campaign_id)
            ).all()
        )
        for phien in phiens:
            self.session.delete(phien)
        self.session.delete(campaign)
        self.session.commit()
        return True

    def purge_all_traffic_data(self) -> dict[str, int]:
        """Delete all traffic campaigns, sessions, and actions."""
        rank_snapshots = list(self.session.exec(select(TrafficRankSnapshot)).all())
        actions = list(self.session.exec(select(TrafficAction)).all())
        sessions = list(self.session.exec(select(TrafficSession)).all())
        phiens = list(self.session.exec(select(TrafficPhien)).all())
        campaigns = list(self.session.exec(select(TrafficCampaign)).all())
        for snapshot in rank_snapshots:
            self.session.delete(snapshot)
        for action in actions:
            self.session.delete(action)
        for traffic_session in sessions:
            self.session.delete(traffic_session)
        for phien in phiens:
            self.session.delete(phien)
        for campaign in campaigns:
            self.session.delete(campaign)
        self.session.commit()
        return {
            "campaigns": len(campaigns),
            "phiens": len(phiens),
            "sessions": len(sessions),
            "actions": len(actions),
            "rank_snapshots": len(rank_snapshots),
        }

    # Traffic Phiên
    def create_traffic_phien(
        self,
        *,
        campaign_id: int,
        target_website: str,
        keywords: str,
        search_engines: str,
        name: str = "",
        total_browsers: int = 0,
    ) -> TrafficPhien:
        phien = TrafficPhien(
            campaign_id=campaign_id,
            name=name,
            target_website=target_website,
            keywords=keywords,
            search_engines=search_engines,
            total_browsers=total_browsers,
        )
        self.session.add(phien)
        self.session.commit()
        self.session.refresh(phien)
        return phien

    def get_traffic_phien(self, phien_id: int) -> Optional[TrafficPhien]:
        return self.session.get(TrafficPhien, phien_id)

    def list_traffic_phiens(
        self,
        *,
        campaign_id: Optional[int] = None,
        status: Optional[SessionStatus] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TrafficPhien]:
        stmt = select(TrafficPhien).order_by(TrafficPhien.id.desc()).offset(offset).limit(limit)
        if campaign_id is not None:
            stmt = stmt.where(TrafficPhien.campaign_id == campaign_id)
        if status is not None:
            stmt = stmt.where(TrafficPhien.status == status)
        return list(self.session.exec(stmt).all())

    def count_traffic_phiens(self, *, campaign_id: Optional[int] = None) -> int:
        stmt = select(func.count()).select_from(TrafficPhien)
        if campaign_id is not None:
            stmt = stmt.where(TrafficPhien.campaign_id == campaign_id)
        return int(self.session.exec(stmt).one())

    def update_traffic_phien(self, phien_id: int, **kwargs: Any) -> Optional[TrafficPhien]:
        phien = self.get_traffic_phien(phien_id)
        if not phien:
            return None
        for key, value in kwargs.items():
            if hasattr(phien, key):
                setattr(phien, key, value)
        self.session.add(phien)
        self.session.commit()
        self.session.refresh(phien)
        return phien

    def mark_traffic_phien_running(
        self,
        phien_id: int,
        *,
        proxy_ip: str,
        proxy_endpoint: str,
    ) -> None:
        phien = self.get_traffic_phien(phien_id)
        if not phien:
            return
        phien.status = SessionStatus.running
        phien.proxy_ip = proxy_ip
        phien.proxy_endpoint = proxy_endpoint
        phien.started_at = datetime.utcnow()
        self.session.add(phien)
        self.session.commit()

    def mark_traffic_phien_completed(self, phien_id: int) -> None:
        phien = self.get_traffic_phien(phien_id)
        if not phien:
            return
        phien.status = SessionStatus.completed
        phien.ended_at = datetime.utcnow()
        self.session.add(phien)
        self.session.commit()

    def mark_traffic_phien_failed(self, phien_id: int, *, error: str) -> None:
        phien = self.get_traffic_phien(phien_id)
        if not phien:
            return
        phien.status = SessionStatus.failed
        phien.error_message = error
        phien.ended_at = datetime.utcnow()
        self.session.add(phien)
        self.session.commit()

    def increment_phien_browser_count(self, phien_id: int) -> None:
        phien = self.get_traffic_phien(phien_id)
        if not phien:
            return
        phien.completed_browsers = (phien.completed_browsers or 0) + 1
        self.session.add(phien)
        self.session.commit()

    # Traffic Sessions (browser runs)
    def create_traffic_session(
        self,
        *,
        campaign_id: int,
        phien_id: Optional[int] = None,
        keyword: Optional[str] = None,
        search_engine: str = "google",
    ) -> TrafficSession:
        session = TrafficSession(
            campaign_id=campaign_id,
            phien_id=phien_id,
            keyword=keyword,
            search_engine=search_engine,
        )
        self.session.add(session)
        self.session.commit()
        self.session.refresh(session)
        return session

    def get_traffic_session(self, session_id: int) -> Optional[TrafficSession]:
        return self.session.get(TrafficSession, session_id)

    def list_traffic_sessions(
        self,
        *,
        campaign_id: Optional[int] = None,
        phien_id: Optional[int] = None,
        status: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TrafficSession]:
        stmt = select(TrafficSession).order_by(TrafficSession.id.desc()).offset(offset).limit(limit)
        if campaign_id is not None:
            stmt = stmt.where(TrafficSession.campaign_id == campaign_id)
        if phien_id is not None:
            stmt = stmt.where(TrafficSession.phien_id == phien_id)
        if status is not None:
            stmt = stmt.where(TrafficSession.status == status)
        if date_from is not None:
            stmt = stmt.where(TrafficSession.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(TrafficSession.created_at <= date_to)
        return list(self.session.exec(stmt).all())

    def count_traffic_sessions(
        self,
        *,
        campaign_id: Optional[int] = None,
        phien_id: Optional[int] = None,
        status: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> int:
        stmt = select(func.count()).select_from(TrafficSession)
        if campaign_id is not None:
            stmt = stmt.where(TrafficSession.campaign_id == campaign_id)
        if phien_id is not None:
            stmt = stmt.where(TrafficSession.phien_id == phien_id)
        if status is not None:
            stmt = stmt.where(TrafficSession.status == status)
        if date_from is not None:
            stmt = stmt.where(TrafficSession.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(TrafficSession.created_at <= date_to)
        return int(self.session.exec(stmt).one())

    def update_traffic_session(self, session_id: int, **kwargs) -> Optional[TrafficSession]:
        session = self.get_traffic_session(session_id)
        if not session:
            return None
        for key, value in kwargs.items():
            if hasattr(session, key):
                setattr(session, key, value)
        self.session.add(session)
        self.session.commit()
        self.session.refresh(session)
        return session

    def mark_traffic_session_running(self, session_id: int, proxy_ip: str, proxy_endpoint: str) -> None:
        session = self.get_traffic_session(session_id)
        if not session:
            return
        session.status = SessionStatus.running
        session.proxy_ip = proxy_ip
        session.proxy_endpoint = proxy_endpoint
        session.started_at = datetime.utcnow()
        self.session.add(session)
        self.session.commit()

    def mark_traffic_session_completed(
        self,
        session_id: int,
        *,
        actions_count: int,
        page_found: bool = True,
        rank: Optional[int] = None,
        serp_page: Optional[int] = None,
        result_url: Optional[str] = None,
    ) -> None:
        session = self.get_traffic_session(session_id)
        if not session:
            return
        session.status = SessionStatus.completed
        session.page_found = page_found
        session.rank = rank
        session.serp_page = serp_page
        session.result_url = result_url
        session.ended_at = datetime.utcnow()
        session.actions_count = actions_count
        if session.started_at:
            session.duration_seconds = int((session.ended_at - session.started_at).total_seconds())
        self.session.add(session)
        self.session.commit()

    def mark_traffic_session_failed(
        self,
        session_id: int,
        *,
        error: str,
        rank: Optional[int] = None,
        serp_page: Optional[int] = None,
        result_url: Optional[str] = None,
    ) -> None:
        session = self.get_traffic_session(session_id)
        if not session:
            return
        session.status = SessionStatus.failed
        session.ended_at = datetime.utcnow()
        session.error_message = error
        if rank is not None or serp_page is not None or result_url is not None:
            session.rank = rank
            session.serp_page = serp_page
            session.result_url = result_url
        if session.started_at:
            session.duration_seconds = int((session.ended_at - session.started_at).total_seconds())
        self.session.add(session)
        self.session.commit()

    def mark_traffic_session_captcha_blocked(self, session_id: int, *, error: str) -> None:
        session = self.get_traffic_session(session_id)
        if not session:
            return
        session.status = SessionStatus.captcha_blocked
        session.ended_at = datetime.utcnow()
        session.error_message = error
        if session.started_at:
            session.duration_seconds = int((session.ended_at - session.started_at).total_seconds())
        self.session.add(session)
        self.session.commit()

    def mark_traffic_session_cancelled(self, session_id: int) -> None:
        session = self.get_traffic_session(session_id)
        if not session:
            return
        session.status = SessionStatus.cancelled
        session.ended_at = datetime.utcnow()
        session.error_message = "Session cancelled by user"
        if session.started_at:
            session.duration_seconds = int((session.ended_at - session.started_at).total_seconds())
        self.session.add(session)
        self.session.commit()

    def mark_traffic_session_page_found(
        self,
        session_id: int,
        *,
        serp_page: int,
        rank: Optional[int] = None,
        result_url: Optional[str] = None,
    ) -> None:
        session = self.get_traffic_session(session_id)
        if not session:
            return
        session.page_found = True
        session.serp_page = serp_page
        session.rank = rank
        session.result_url = result_url
        self.session.add(session)
        self.session.commit()

    def save_traffic_rank_snapshot(
        self,
        session_id: int,
        campaign_id: int,
        keyword: str,
        website: str,
        rank: Optional[int],
        serp_page: Optional[int],
        result_url: Optional[str],
        proxy_ip: Optional[str],
    ) -> TrafficRankSnapshot:
        snapshot = TrafficRankSnapshot(
            session_id=session_id,
            campaign_id=campaign_id,
            keyword=keyword,
            website=website,
            rank=rank,
            serp_page=serp_page,
            result_url=result_url,
            proxy_ip=proxy_ip,
        )
        self.session.add(snapshot)
        self.session.commit()
        self.session.refresh(snapshot)
        return snapshot

    def list_traffic_rank_snapshots(
        self,
        *,
        campaign_id: Optional[int] = None,
        keyword: Optional[str] = None,
        website: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[TrafficRankSnapshot]:
        stmt = (
            select(TrafficRankSnapshot)
            .order_by(TrafficRankSnapshot.id.desc())
            .offset(offset)
            .limit(limit)
        )
        if campaign_id is not None:
            stmt = stmt.where(TrafficRankSnapshot.campaign_id == campaign_id)
        if keyword is not None:
            stmt = stmt.where(TrafficRankSnapshot.keyword == keyword)
        if website is not None:
            stmt = stmt.where(TrafficRankSnapshot.website == website)
        return list(self.session.exec(stmt).all())

    def count_traffic_rank_snapshots(
        self,
        *,
        campaign_id: Optional[int] = None,
        keyword: Optional[str] = None,
        website: Optional[str] = None,
    ) -> int:
        stmt = select(func.count()).select_from(TrafficRankSnapshot)
        if campaign_id is not None:
            stmt = stmt.where(TrafficRankSnapshot.campaign_id == campaign_id)
        if keyword is not None:
            stmt = stmt.where(TrafficRankSnapshot.keyword == keyword)
        if website is not None:
            stmt = stmt.where(TrafficRankSnapshot.website == website)
        return int(self.session.exec(stmt).one())

    def get_latest_rank(
        self,
        *,
        keyword: str,
        website: str,
    ) -> Optional[dict[str, Any]]:
        seo_stmt = (
            select(RankSnapshot)
            .where(RankSnapshot.keyword == keyword, RankSnapshot.website == website)
            .order_by(RankSnapshot.created_at.desc())
            .limit(1)
        )
        traffic_stmt = (
            select(TrafficRankSnapshot)
            .where(TrafficRankSnapshot.keyword == keyword, TrafficRankSnapshot.website == website)
            .order_by(TrafficRankSnapshot.created_at.desc())
            .limit(1)
        )
        seo_row = self.session.exec(seo_stmt).first()
        traffic_row = self.session.exec(traffic_stmt).first()
        candidates: list[tuple[datetime, dict[str, Any]]] = []
        if seo_row:
            candidates.append(
                (
                    seo_row.created_at,
                    {
                        "source": "seo",
                        "session_id": seo_row.session_id,
                        "campaign_id": seo_row.campaign_id,
                        "keyword": seo_row.keyword,
                        "website": seo_row.website,
                        "rank": seo_row.rank,
                        "serp_page": seo_row.serp_page,
                        "result_url": seo_row.result_url,
                        "proxy_ip": seo_row.proxy_ip,
                        "created_at": seo_row.created_at.isoformat(),
                    },
                )
            )
        if traffic_row:
            candidates.append(
                (
                    traffic_row.created_at,
                    {
                        "source": "traffic",
                        "session_id": traffic_row.session_id,
                        "campaign_id": traffic_row.campaign_id,
                        "keyword": traffic_row.keyword,
                        "website": traffic_row.website,
                        "rank": traffic_row.rank,
                        "serp_page": traffic_row.serp_page,
                        "result_url": traffic_row.result_url,
                        "proxy_ip": traffic_row.proxy_ip,
                        "created_at": traffic_row.created_at.isoformat(),
                    },
                )
            )
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    # Traffic Actions
    def log_traffic_action(
        self,
        *,
        session_id: int,
        action_type: str,
        target_element: Optional[str] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> TrafficAction:
        action = TrafficAction(
            session_id=session_id,
            action_type=action_type,
            target_element=target_element,
            x=x,
            y=y,
            action_data=json.dumps(metadata, ensure_ascii=False) if metadata else None,
        )
        self.session.add(action)
        self.session.commit()
        self.session.refresh(action)
        return action

    def list_traffic_actions(
        self,
        *,
        session_id: int,
        limit: int = 500,
        offset: int = 0,
    ) -> list[TrafficAction]:
        return list(
            self.session.exec(
                select(TrafficAction)
                .where(TrafficAction.session_id == session_id)
                .order_by(TrafficAction.id)
                .offset(offset)
                .limit(limit)
            ).all()
        )

    def count_traffic_actions(self, session_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(TrafficAction)
            .where(TrafficAction.session_id == session_id)
        )
        return int(self.session.exec(stmt).one())

    # Traffic Stats
    def get_traffic_stats(self, campaign_id: Optional[int] = None) -> dict[str, Any]:
        """Get traffic statistics via SQL aggregation."""
        stmt = select(
            TrafficSession.status,
            func.count().label("cnt"),
            func.coalesce(func.sum(TrafficSession.actions_count), 0).label("actions"),
            func.coalesce(func.sum(TrafficSession.duration_seconds), 0).label("duration"),
        ).group_by(TrafficSession.status)
        if campaign_id is not None:
            stmt = stmt.where(TrafficSession.campaign_id == campaign_id)

        rows = self.session.exec(stmt).all()
        by_status: dict[str, int] = {}
        total_actions = 0
        total_duration = 0
        for row in rows:
            status_val = row[0].value if hasattr(row[0], "value") else str(row[0])
            count = int(row[1])
            by_status[status_val] = count
            total_actions += int(row[2] or 0)
            total_duration += int(row[3] or 0)

        total = sum(by_status.values())
        return {
            "total_sessions": total,
            "completed": by_status.get("completed", 0),
            "failed": by_status.get("failed", 0),
            "running": by_status.get("running", 0),
            "captcha_blocked": by_status.get("captcha_blocked", 0),
            "cancelled": by_status.get("cancelled", 0),
            "total_actions": total_actions,
            "total_duration_seconds": total_duration,
        }

    def count_traffic_campaigns_by_status(self, status: str) -> int:
        return self.count_traffic_campaigns(status=status)

"""Runtime settings API."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import ROOT_DIR, settings

router = APIRouter(prefix="/settings", tags=["settings"])

_SETTINGS_PATH = ROOT_DIR / "config" / "settings.yaml"


class TrafficSettingsUpdate(BaseModel):
    page_dwell_seconds_min: float | None = None
    page_dwell_seconds_max: float | None = None
    session_duration_min: int | None = None
    session_duration_max: int | None = None
    max_pages_search: int | None = None
    keyword_fallback_enabled: bool | None = None
    max_concurrent_browsers: int | None = None
    inter_session_delay_min: int | None = None
    inter_session_delay_max: int | None = None


def _load_settings_file() -> dict[str, Any]:
    if _SETTINGS_PATH.exists():
        with _SETTINGS_PATH.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _save_settings_file(data: dict[str, Any]) -> None:
    _SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _SETTINGS_PATH.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, default_flow_style=False)


@router.get("")
def get_settings() -> dict[str, Any]:
    """Get current traffic bot settings (runtime + config)."""
    file_data = _load_settings_file()
    return {
        "traffic_bot": {
            "page_dwell_seconds_min": settings.traffic_bot.page_dwell_seconds_min,
            "page_dwell_seconds_max": settings.traffic_bot.page_dwell_seconds_max,
            "session_duration_min": settings.traffic_bot.session_duration_min,
            "session_duration_max": settings.traffic_bot.session_duration_max,
            "max_pages_search": settings.traffic_bot.max_pages_search,
            "keyword_fallback_enabled": settings.traffic_bot.keyword_fallback_enabled,
            "max_concurrent_browsers": settings.traffic_bot.max_concurrent_browsers,
            "inter_session_delay_min": settings.traffic_bot.inter_session_delay_min,
            "inter_session_delay_max": settings.traffic_bot.inter_session_delay_max,
            "max_keywords_per_phien": settings.traffic_bot.max_keywords_per_phien,
            "fallback_direct_on_proxy_fail": settings.traffic_bot.fallback_direct_on_proxy_fail,
        },
        "app": {
            "dev_mode": settings.app.dev_mode,
        },
        "file_overrides": file_data.get("traffic_bot", {}),
    }


@router.put("/traffic")
def update_traffic_settings(body: TrafficSettingsUpdate) -> dict[str, Any]:
    """Update traffic settings in config/settings.yaml (requires restart for full effect)."""
    data = _load_settings_file()
    traffic = data.setdefault("traffic_bot", {})
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    traffic.update(updates)
    _save_settings_file(data)
    return {"ok": True, "updated": updates, "note": "Restart server to apply all changes"}

"""Application configuration."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_yaml_config() -> dict[str, Any]:
    for name in ("config.yaml", "config.example.yaml"):
        path = ROOT_DIR / name
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
    return {}


_yaml = _load_yaml_config()


class AppSettings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = 8767
    data_dir: str = "data"
    db_file: str = "seo.db"
    api_key: str = ""
    rate_limit_start_per_minute: int = 5
    json_logging: bool = False
    dev_mode: bool = False

    model_config = SettingsConfigDict(env_prefix="APP_")


class ChromeSettings(BaseSettings):
    executable_path: str = ""
    lang: str = "vi-VN"
    window_width_min: int = 1280
    window_width_max: int = 1920
    window_height_min: int = 720
    window_height_max: int = 1080

    model_config = SettingsConfigDict(env_prefix="CHROME_")


class VpstttSettings(BaseSettings):
    enabled: bool = True
    api_token: str = ""
    api_url: str = "https://proxy.webtui.vn/api.php"
    api_port: int = 443
    proxy_id: int = 0
    rotate_after_sessions: int = 20
    rotation_wait_seconds: int = 60

    model_config = SettingsConfigDict(env_prefix="VPSTTT_")


class SeoSettings(BaseSettings):
    google_url: str = "https://www.google.com"
    max_serp_pages: int = 5
    dwell_seconds_min: int = 4
    dwell_seconds_max: int = 7
    click_if_rank_within: int = 50

    model_config = SettingsConfigDict(env_prefix="SEO_")


class TrafficBotSettings(BaseSettings):
    enabled: bool = True
    page_dwell_seconds_min: float = 4.0  # seconds on target page (min) — legacy fallback
    page_dwell_seconds_max: float = 7.0  # seconds on target page (max) — legacy fallback
    target_site_dwell_seconds_min: float = 30.0
    target_site_dwell_seconds_max: float = 90.0
    session_duration_min: int = 1  # deprecated: use page_dwell_seconds_*
    session_duration_max: int = 1  # deprecated: use page_dwell_seconds_*
    scroll_interval_min: float = 0.12  # seconds between browse actions
    scroll_interval_max: float = 0.35  # seconds between browse actions
    human_speed: str = "fast"  # fast | balanced | careful
    max_pages_search: int = 20  # max SERP pages per search query
    keyword_fallback_enabled: bool = True  # retry with "keyword + brand" after primary miss
    idle_interval_min: int = 30  # seconds (only used when page_dwell > 10s)
    idle_interval_max: int = 45  # seconds
    inter_session_delay_min: int = 30  # seconds between phiên
    inter_session_delay_max: int = 120  # seconds between phiên
    inter_browser_delay_min: float = 5.0
    inter_browser_delay_max: float = 15.0
    max_concurrent_browsers: int = 1  # parallel Chrome runs per phiên (same IP)
    max_keywords_per_phien: int = 0  # 0 = all keywords per phiên
    max_actions_per_session: int = 20  # max human actions per session
    failure_browser_hold_seconds: int = 8  # keep browser open on failure for debugging
    fallback_direct_on_proxy_fail: bool = False
    max_internal_nav_depth: int = 0  # 0 = stay on landing page only
    screenshot_on_failure: bool = True
    viewport_widths: list[int] = Field(default_factory=lambda: [1280, 1366, 1440])
    viewport_heights: list[int] = Field(default_factory=lambda: [640, 720, 768])
    dwell_profiles: dict[str, list[int]] = Field(
        default_factory=lambda: {
            "blog": [4, 7],
            "shop": [4, 7],
            "default": [4, 7],
        }
    )
    geo_hl: str = "vi"
    geo_gl: str = "vn"
    fingerprint_seed: str = ""
    notify_webhook_url: str = ""
    multi_keyword_enabled: bool = False
    debug_serp_capture: bool = False
    debug_html_max_bytes: int = 524288

    model_config = SettingsConfigDict(env_prefix="TRAFFIC_")


class Settings:
    def __init__(self) -> None:
        app_raw = _yaml.get("app", {})
        chrome_raw = _yaml.get("chrome", {})
        vpsttt_raw = _yaml.get("vpsttt", {})
        seo_raw = _yaml.get("seo", {})
        traffic_raw = _yaml.get("traffic_bot", {})

        self.app = AppSettings(**{**app_raw, "api_key": app_raw.get("api_key") or os.getenv("APP_API_KEY", "")})
        self.chrome = ChromeSettings(**chrome_raw)
        self.vpsttt = VpstttSettings(**{**vpsttt_raw, "api_token": vpsttt_raw.get("api_token") or os.getenv("VPSTTT_API_TOKEN", "")})
        self.seo = SeoSettings(**seo_raw)
        self.traffic_bot = TrafficBotSettings(**traffic_raw)

    @property
    def data_path(self) -> Path:
        return ROOT_DIR / self.app.data_dir

    @property
    def db_path(self) -> Path:
        return ROOT_DIR / self.app.db_file

    @property
    def chrome_profiles_path(self) -> Path:
        return self.data_path / "chrome_profiles"


settings = Settings()

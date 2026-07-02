"""FastAPI application entry point."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import text
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api import campaigns, history, jobs, proxy, settings_api, traffic
from app.api.pagination import clamp_page_size, page_to_offset, paginated
from app.config import settings
from app.db.repository import Repository, get_session, init_db
from app.middleware.auth import ApiKeyMiddleware
from app.services.debug_session import debug_bundle_exists, debug_session_dir

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

app = FastAPI(title="SEO Google Search Tool", version="1.0.0")
app.add_middleware(ApiKeyMiddleware)

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

app.include_router(campaigns.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(history.router, prefix="/api")
app.include_router(proxy.router, prefix="/api")
app.include_router(traffic.router, prefix="/api")
app.include_router(settings_api.router, prefix="/api")

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _ui_context(active_nav: str) -> dict:
    return {
        "active_nav": active_nav,
        "api_port": settings.app.port,
        "proxy_enabled_default": settings.vpsttt.enabled,
    }


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> JSONResponse:
    db_ok = False
    try:
        with get_session() as session:
            session.exec(text("SELECT 1"))
            db_ok = True
    except Exception as exc:
        logging.getLogger(__name__).warning("Health DB check failed: %s", exc)
    status = "ok" if db_ok else "degraded"
    code = 200 if db_ok else 503
    return JSONResponse(
        status_code=code,
        content={
            "status": status,
            "db": "ok" if db_ok else "error",
            "port": settings.app.port,
            "host": settings.app.host,
        },
    )


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "index.html", _ui_context("home"))


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return templates.TemplateResponse(request, "settings.html", _ui_context("settings"))


@app.get("/traffic", response_class=HTMLResponse)
def traffic_page(request: Request):
    return templates.TemplateResponse(request, "traffic.html", _ui_context("traffic"))


@app.get("/seo", response_class=HTMLResponse)
def seo_page(request: Request):
    return templates.TemplateResponse(request, "seo.html", _ui_context("seo"))


@app.get("/seo/sessions/{session_id}", response_class=HTMLResponse)
def seo_session_detail(request: Request, session_id: int, page: int = 1, page_size: int = 20):
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        seo_session = repo.get_seo_session(session_id)
        if not seo_session:
            return HTMLResponse("Session not found", status_code=404)
        total = repo.count_action_logs(session_id)
        actions = repo.list_actions(session_id, limit=page_size, offset=offset)
    ctx = _ui_context("seo")
    ctx.update({
        "seo_session": seo_session,
        "actions": actions,
        "pagination": paginated([], total=total, page=max(1, page), page_size=page_size),
        "pagination_base_url": f"/seo/sessions/{session_id}",
    })
    return templates.TemplateResponse(request, "seo_session_detail.html", ctx)


@app.get("/traffic/sessions/{session_id}", response_class=HTMLResponse)
def traffic_session_detail(request: Request, session_id: int, page: int = 1, page_size: int = 20):
    page_size = clamp_page_size(page_size)
    offset = page_to_offset(page, page_size)
    with get_session() as session:
        repo = Repository(session)
        traffic_session = repo.get_traffic_session(session_id)
        if not traffic_session:
            return HTMLResponse("Session not found", status_code=404)
        total = repo.count_traffic_actions(session_id)
        actions = repo.list_traffic_actions(session_id=session_id, limit=page_size, offset=offset)

        search_keyword_used: str | None = None
        fallback_used = False
        for action in repo.list_traffic_actions(session_id=session_id, limit=500, offset=0):
            if action.action_type != "rank_detected" or not action.action_data:
                continue
            try:
                meta = json.loads(action.action_data)
            except json.JSONDecodeError:
                continue
            sk = meta.get("search_keyword")
            if sk:
                search_keyword_used = sk
                fallback_used = bool(meta.get("fallback_used"))
                break

    debug_manifest = None
    debug_screenshots: list[dict[str, str | int]] = []
    if debug_bundle_exists(session_id):
        manifest_path = debug_session_dir(session_id) / "manifest.json"
        try:
            debug_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for page_info in debug_manifest.get("pages_captured", []):
                shot = page_info.get("screenshot")
                if shot:
                    debug_screenshots.append(
                        {
                            "page": page_info.get("page", 0),
                            "filename": shot,
                            "url": f"/traffic/sessions/{session_id}/debug/{shot}",
                        }
                    )
        except Exception:
            debug_manifest = None

    ctx = _ui_context("traffic")
    ctx.update({
        "traffic_session": traffic_session,
        "actions": actions,
        "pagination": paginated([], total=total, page=max(1, page), page_size=page_size),
        "pagination_base_url": f"/traffic/sessions/{session_id}",
        "debug_bundle_available": debug_bundle_exists(session_id),
        "debug_manifest": debug_manifest,
        "debug_screenshots": debug_screenshots,
        "search_keyword_used": search_keyword_used,
        "fallback_used": fallback_used,
    })
    return templates.TemplateResponse(request, "traffic_session_detail.html", ctx)


@app.get("/traffic/sessions/{session_id}/debug/{filename}")
def traffic_debug_file(session_id: int, filename: str):
    if ".." in filename or "/" in filename or "\\" in filename:
        return HTMLResponse("Invalid filename", status_code=400)
    if not debug_bundle_exists(session_id):
        return HTMLResponse("Debug bundle not found", status_code=404)
    file_path = debug_session_dir(session_id) / filename
    if not file_path.is_file():
        return HTMLResponse("File not found", status_code=404)
    media = "application/octet-stream"
    if filename.endswith(".png"):
        media = "image/png"
    elif filename.endswith(".html"):
        media = "text/html"
    elif filename.endswith(".json"):
        media = "application/json"
    return FileResponse(file_path, media_type=media)


@app.get("/dashboard", include_in_schema=False)
def dashboard_redirect():
    return RedirectResponse(url="/traffic", status_code=302)


@app.get("/sessions/{session_id}", include_in_schema=False)
def legacy_seo_session_redirect(session_id: int):
    return RedirectResponse(url=f"/seo/sessions/{session_id}", status_code=301)

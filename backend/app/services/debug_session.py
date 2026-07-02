"""SERP debug capture — artifacts for investigating pagination / parse issues."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import ROOT_DIR, settings

logger = logging.getLogger(__name__)

DIAGNOSE_PAGINATION_JS = """
(() => {
  const viewport = { width: window.innerWidth, height: window.innerHeight };
  const scrollY = window.scrollY || document.documentElement.scrollTop || 0;
  const scrollHeight = document.documentElement.scrollHeight || 0;

  const inViewport = (r) => (
    r.width > 0 && r.height > 0
    && r.bottom > 0 && r.top < viewport.height
    && r.right > 0 && r.left < viewport.width
  );

  const candidates = [];
  const links = Array.from(document.querySelectorAll(
    'a#pnnext, a[aria-label="Next"], a[aria-label="Trang tiếp theo"], a[href*="start="], span a'
  ));
  for (const a of links) {
    const text = (a.innerText || '').toLowerCase().trim();
    const href = a.href || '';
    const id = a.id || '';
    const aria = a.getAttribute('aria-label') || '';
    const isNext = (
      id === 'pnnext'
      || aria.toLowerCase().includes('next')
      || aria.toLowerCase().includes('tiếp')
      || text.includes('next')
      || text.includes('tiếp')
      || /start=\\d+/.test(href)
    );
    if (!isNext) continue;
    const r = a.getBoundingClientRect();
    candidates.push({
      id,
      text: text.slice(0, 80),
      href: href.slice(0, 200),
      aria_label: aria.slice(0, 80),
      bbox: {
        left: r.left, top: r.top, width: r.width, height: r.height,
        bottom: r.bottom, right: r.right,
      },
      in_viewport: inViewport(r),
    });
  }

  const pnnext = document.querySelector('a#pnnext');
  let pnnext_found = false;
  let pnnext_visible = false;
  let pnnext_bbox = null;
  if (pnnext) {
    pnnext_found = true;
    const r = pnnext.getBoundingClientRect();
    pnnext_bbox = {
      left: r.left, top: r.top, width: r.width, height: r.height,
      bottom: r.bottom, right: r.right,
    };
    pnnext_visible = inViewport(r);
  }

  const traffic_selectors = {
    pnnext: !!document.querySelector('a#pnnext'),
    aria_next: !!document.querySelector('a[aria-label="Next"]'),
    aria_tiep: !!document.querySelector('a[aria-label="Trang tiếp theo"]'),
  };

  return {
    viewport,
    scrollY,
    scrollHeight,
    candidates,
    pnnext_found,
    pnnext_visible,
    pnnext_bbox,
    traffic_selectors,
    page_url: location.href,
  };
})()
"""


def debug_session_dir(session_id: int) -> Path:
    return ROOT_DIR / "logs" / "debug_sessions" / f"session_{session_id}"


def debug_bundle_exists(session_id: int) -> bool:
    return (debug_session_dir(session_id) / "manifest.json").is_file()


class SerpDebugCapture:
    """Capture per-SERP-page artifacts for post-run diagnosis."""

    def __init__(
        self,
        session_id: int,
        *,
        enabled: bool = True,
        html_max_bytes: int | None = None,
    ) -> None:
        self.session_id = session_id
        self.enabled = enabled
        self.html_max_bytes = html_max_bytes or settings.traffic_bot.debug_html_max_bytes
        self._dir: Optional[Path] = None
        self._started_at = datetime.now(timezone.utc).isoformat()
        self._pages_captured: list[dict[str, Any]] = []
        self._trace_summary: list[dict[str, Any]] = []
        self._session_meta: dict[str, Any] = {}

    @property
    def session_dir(self) -> Path:
        if self._dir is None:
            self._dir = debug_session_dir(self.session_id)
            self._dir.mkdir(parents=True, exist_ok=True)
        return self._dir

    def set_session_meta(
        self,
        *,
        campaign_id: int | None = None,
        keyword: str | None = None,
        target_website: str | None = None,
        proxy_ip: str | None = None,
    ) -> None:
        if not self.enabled:
            return
        self._session_meta.update(
            {
                k: v
                for k, v in {
                    "campaign_id": campaign_id,
                    "keyword": keyword,
                    "target_website": target_website,
                    "proxy_ip": proxy_ip,
                }.items()
                if v is not None
            }
        )
        self._write_manifest()

    def record_trace(self, step: str, *, elapsed_ms: int | None = None, **metadata: Any) -> None:
        if not self.enabled:
            return
        entry: dict[str, Any] = {
            "step": step,
            "at": datetime.now(timezone.utc).isoformat(),
        }
        if elapsed_ms is not None:
            entry["elapsed_ms"] = elapsed_ms
        entry.update(metadata)
        self._trace_summary.append(entry)
        self._write_manifest()

    def diagnose_pagination(self, page: Any) -> dict[str, Any]:
        try:
            raw = page.evaluate(DIAGNOSE_PAGINATION_JS)
            return raw if isinstance(raw, dict) else {"error": "invalid_js_result"}
        except Exception as exc:
            logger.warning("Pagination diagnose failed: %s", exc)
            return {"error": str(exc)[:300]}

    def capture_serp_page(
        self,
        page: Any,
        page_num: int,
        results: list[dict[str, Any]],
        *,
        keyword: str,
        target: str,
        rank_found: int | None = None,
        cumulative_rank: int = 0,
        explore_duration_ms: int | None = None,
    ) -> Path | None:
        if not self.enabled:
            return None

        prefix = f"serp_page_{page_num:02d}"
        out_dir = self.session_dir

        try:
            shot_path = out_dir / f"{prefix}_screenshot.png"
            page.screenshot(path=str(shot_path), full_page=True)
        except Exception as exc:
            logger.warning("SERP screenshot failed page %s: %s", page_num, exc)
            shot_path = None

        try:
            html = page.content()
            if len(html.encode("utf-8")) > self.html_max_bytes:
                html = html[: self.html_max_bytes] + "\n<!-- truncated -->"
            html_path = out_dir / f"{prefix}.html"
            html_path.write_text(html, encoding="utf-8")
        except Exception as exc:
            logger.warning("SERP HTML save failed page %s: %s", page_num, exc)
            html_path = None

        results_payload = {
            "page_num": page_num,
            "keyword": keyword,
            "target": target,
            "organic_count": len(results),
            "cumulative_rank": cumulative_rank,
            "rank_found": rank_found,
            "results": results,
            "page_url": getattr(page, "url", None),
            "title": None,
        }
        try:
            results_payload["title"] = page.title()
        except Exception:
            pass

        results_path = out_dir / f"{prefix}_results.json"
        results_path.write_text(
            json.dumps(results_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        pagination = self.diagnose_pagination(page)
        pagination_path = out_dir / f"{prefix}_pagination.json"
        pagination_path.write_text(
            json.dumps(pagination, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        page_entry = {
            "page": page_num,
            "organic_count": len(results),
            "rank_found": rank_found,
            "cumulative_rank": cumulative_rank,
            "explore_duration_ms": explore_duration_ms,
            "screenshot": shot_path.name if shot_path else None,
            "html": html_path.name if html_path else None,
            "results": results_path.name,
            "pagination": pagination_path.name,
            "page_url": results_payload.get("page_url"),
        }
        self._pages_captured.append(page_entry)
        self._write_manifest()

        logger.info(
            "SERP debug captured session=%s page=%s organic=%s",
            self.session_id,
            page_num,
            len(results),
        )
        return out_dir

    def finalize(
        self,
        *,
        status: str,
        error: str | None = None,
    ) -> Path | None:
        if not self.enabled:
            return None
        self._session_meta["final_status"] = status
        self._session_meta["error_message"] = error
        self._session_meta["finished_at"] = datetime.now(timezone.utc).isoformat()
        self._write_manifest()
        return self.session_dir

    def _write_manifest(self) -> None:
        if not self.enabled:
            return
        manifest = {
            "session_id": self.session_id,
            "started_at": self._started_at,
            "finished_at": self._session_meta.get("finished_at"),
            "final_status": self._session_meta.get("final_status"),
            "error_message": self._session_meta.get("error_message"),
            "campaign_id": self._session_meta.get("campaign_id"),
            "keyword": self._session_meta.get("keyword"),
            "target_website": self._session_meta.get("target_website"),
            "proxy_ip": self._session_meta.get("proxy_ip"),
            "pages_captured": self._pages_captured,
            "trace_summary": self._trace_summary,
        }
        path = self.session_dir / "manifest.json"
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

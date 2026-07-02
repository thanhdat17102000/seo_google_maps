# Gaps & Roadmap — SEO Google Search Tool

> Tài liệu tổng hợp **mọi thứ còn thiếu / chưa ngon** để bot đạt mức production ổn định.  
> Cập nhật: 2026-06-09

---

## Tóm tắt nhanh

| Hạng mục | Trạng thái hiện tại |
|----------|---------------------|
| **Traffic Bot (core)** | Chạy được 1 session thủ công — đã có session completed thật |
| **Human behavior** | Cải thiện gần đây (`CloakHumanSession`) — chưa đủ sâu / chưa có test |
| **Proxy VPSTTT** | Hay lỗi tunnel — chưa tích hợp rotation cho Traffic Bot |
| **UI Dashboard** | Có sidebar, pagination, proxy toggle — còn lỗi khi nhiều server cũ |
| **SEO Ranking** | Flow riêng (Chrome CDP) — ổn cơ bản, chưa thống nhất với Traffic |
| **Scale / 24-7** | **Chưa có** queue, scheduler, retry, monitoring |
| **Test & CI** | Chỉ smoke test — không test flow browser thật |
| **Production-ready** | **Chưa** |

**Kết luận:** Dùng được để **test thủ công** (tắt proxy, keyword + site thật trên SERP). Chưa sẵn sàng chạy hàng loạt / proxy xoay / cam kết SEO.

---

## P0 — Blocker (phải làm trước)

### 1. Ổn định server dev (port 8767)

- [ ] Script dọn process cũ trước khi start (`run.ps1` kill listener trên 8767)
- [ ] Tránh chạy nhiều `uvicorn --reload` cùng lúc (đã gây 6 listener ghost + API format lẫn lộn)
- [ ] Health check endpoint `GET /health` (DB ok, port ok)

### 2. Proxy VPSTTT tin cậy

- [ ] Pre-flight test proxy **trước** mở browser (đã có) + **message lỗi rõ** trên UI (không che "Target not found")
- [ ] Traffic Bot **chưa** gọi `VpstttProxyManager.rotate_proxy()` sau N session (SEO job có, Traffic không)
- [ ] Whitelist IP máy chạy bot trên panel VPSTTT — document trong UI
- [ ] Fallback: proxy fail → tự retry direct IP (optional, cấu hình được)
- [ ] Hiển thị `ERR_TUNNEL_CONNECTION_FAILED` đúng nghĩa trên dashboard

### 3. Google / CAPTCHA

- [ ] Xử lý CAPTCHA: pause session, notify UI, không retry vô hạn
- [ ] Status `captcha_blocked` cho Traffic session (SEO đã có enum, Traffic dùng string)
- [ ] Retry SERP với backoff khi parse 0 kết quả (network chậm)

### 4. Message lỗi & trace

- [ ] Thống nhất error message phase 1 (không còn "Target not found" khi lỗi proxy/network)
- [ ] UI session detail: timeline trace dễ đọc (group theo phase, icon, filter)
- [ ] Export trace JSON / copy debug bundle

---

## P1 — Traffic Bot (chức năng còn thiếu)

### Campaign & session orchestration

- [ ] **`session_count` trên campaign chưa được dùng** — UI nhập "Số session dự kiến" nhưng Start chỉ chạy **1 session**
- [ ] Queue chạy N session liên tiếp với `inter_session_delay_min/max` (config có, code chưa dùng)
- [ ] Campaign status lifecycle: `pending → active → paused → completed` (field có, logic chưa)
- [ ] **Stop / cancel session đang chạy** — API `# TODO: Implement session cancellation` (`traffic.py`)
- [ ] Chặn start session mới khi đã có session `running` (optional)
- [ ] Resume campaign sau fail (skip keyword đã ok, retry fail)

### Search & click

- [ ] Dead code: `GoogleSearchService` (`google_search.py`) — logic direct URL `/search?q=` **không dùng**; merge hoặc xóa
- [ ] Dead code: `WebsiteBrowserService` + async `HumanBehaviorEngine` — **không wired** vào `traffic_runner.py`
- [ ] Thống nhất 1 engine human: `CloakHumanSession` (sync) thay vì 3 implementation song song
- [ ] Parse SERP robust hơn (mobile layout, featured snippet, AI overview che kết quả)
- [ ] Match domain linh hoạt: subdomain, path, `www` vs non-www
- [ ] Log rank/page_found vào `traffic_sessions.page_found` sau click

### Browse phase (phase 2)

- [ ] Dwell time theo config + random — đã có; cần **profile** theo loại site (blog vs shop)
- [ ] Internal navigation: giới hạn depth (max 3 trang), tránh click external / logout / cart
- [ ] Xử lý popup cookie site đích (consent banner)
- [ ] Xử lý tab mới khi click link (`target=_blank`)
- [ ] Screenshot on failure (debug)
- [ ] Video recording optional (config)

### Proxy integration (Traffic)

- [ ] Wire `VpstttProxyManager` vào `TrafficRunner` (hiện chỉ `select_proxy` one-shot)
- [ ] Ghi `proxy_ip` public thật (ipify) thay vì host proxy
- [ ] Rotate sau `rotate_after_sessions` giữa các traffic session

---

## P1 — Human behavior (chưa đủ “như người thật”)

### Đã có (gần đây)

- Gõ char-by-char, typo + backspace
- Scroll chunk, scroll-to-bottom, hover, highlight text, click viewport
- `safe=True` trên Google/SERP (không click lung tung)

### Còn thiếu

- [ ] **Mouse Bézier thật** qua CloakBrowser `humanize=True` thay vì `_move_mouse_steps` tự viết
- [ ] Scroll wheel / trackpad pattern (burst scroll + đọc)
- [ ] Focus/blur tab giả lập (Alt+Tab pause)
- [ ] Copy text (Ctrl+C) thỉnh thoảng sau highlight
- [ ] Form interaction (search box site đích, newsletter — optional random)
- [ ] Viewport / device profile rotation (desktop sizes từ config)
- [ ] Per-session **human profile seed** (tốc độ gõ, scroll aggressiveness) — `human_profile.py` có nhưng Traffic chưa dùng
- [ ] Tránh action khi `document.hidden` / off-screen elements
- [ ] Unit test + replay log cho human timing (không chỉ manual)

---

## P1 — UI / Dashboard

### Đã có

- Sidebar, proxy toggle global, pagination lists, session detail trace
- Traffic + SEO pages tách biệt

### Còn thiếu

- [ ] Real-time session status (WebSocket / SSE) thay vì poll 5s
- [ ] Nút **Stop session** trên UI
- [ ] Toast thay vì `alert()` / `confirm()` blocking
- [ ] Hiển thị lỗi session ngắn gọn + link "xem trace"
- [ ] Filter sessions: status, campaign, date range
- [ ] Biểu đồ: success rate, duration, proxy errors theo thời gian
- [ ] Trang Settings: sửa config runtime (duration, max pages) không cần sửa YAML
- [ ] Dark/light theme polish — mobile responsive sidebar
- [ ] i18n EN/VI thống nhất (lẫn emoji nav + tiếng Việt)
- [ ] `normalizePaginated` là workaround — API phải luôn trả `{ items, total }` sau khi server sạch

---

## P1 — API & Data

### API gaps

- [ ] Pagination: đã thêm — cần **breaking change cleanup** (bỏ compat array)
- [ ] `GET /api/traffic/stats` tính trên max 1000 session — sai khi DB lớn → dùng SQL `COUNT/SUM`
- [ ] OpenAPI docs / Postman collection
- [ ] Rate limit API (tránh spam Start)
- [ ] Auth (API key / login) — hiện **mở toàn bộ** localhost

### Database

- [ ] Index: `traffic_sessions(campaign_id, status, created_at)`
- [ ] Migration tool (Alembic) thay vì `create_all` only
- [ ] Archive / purge theo date (partial purge có, thiếu scheduled)
- [ ] Backup `seo.db` tự động

### Models inconsistency

- [ ] Traffic session `status` là `str`; SEO dùng `SessionStatus` enum — thống nhất
- [ ] `page_found` field — chưa set reliably sau phase 1
- [ ] Action log: Traffic `TrafficAction` vs SEO `ActionLog` — schema khác, khó report chung

---

## P2 — SEO Ranking flow

- [ ] Proxy toggle UI đã wire — cần test end-to-end job nhiều keyword
- [ ] Job queue 1 job tại một thời điểm — không queue nhiều campaign
- [ ] Rank history chart trên UI (API ranks có, chart chưa)
- [ ] Alert khi rank thay đổi (email/webhook)
- [ ] Click-through khi rank trong ngưỡng — logic có trong config, cần verify
- [ ] Thống nhất human behavior SEO (CDP `human_actions.py`) vs Traffic (`cloak_human.py`)

---

## P2 — DevOps & vận hành

- [ ] `run.ps1`: kill port + single instance + log file rotation
- [ ] Docker / docker-compose (app + volume db)
- [ ] CI: lint (ruff), typecheck, smoke, optional integration
- [ ] `.env` / secrets — token VPSTTT không nên nằm plain trong `config.yaml` committed
- [ ] Structured logging (JSON) + log level config
- [ ] Windows service / Task Scheduler chạy bot headless server
- [ ] Document cài Chrome path cho SEO flow

---

## P2 — Testing

Hiện chỉ có `tests/test_smoke.py` (import, domain match, human profile).

### Cần thêm

- [ ] API tests: pagination shape, start session, proxy flag
- [ ] Repository tests: count/offset
- [ ] Mock CloakBrowser integration test (optional record/replay)
- [ ] E2E manual checklist document
- [ ] Regression test: SERP parser với HTML fixture Google
- [ ] Load test: 10 concurrent sessions (resource limits)

---

## P2 — Code health (nợ kỹ thuật)

| File / module | Vấn đề |
|---------------|--------|
| `google_search.py` | Dead code — direct search URL, không dùng |
| `website_browser.py` | Dead code — async engine, không wired |
| `human_behavior.py` | Async duplicate của `cloak_human.py` |
| `traffic_runner.py` | Monolith ~500 lines — nên tách phase1/phase2/proxy |
| `docs/ai-context/MASTER-CONTEXT.md` | **Thiếu** — `CLAUDE.md` reference nhưng file không tồn tại |
| `HumanBehaviorEngine` vs `CloakHumanSession` | 2 stack song song |
| Proxy logic | Traffic vs SEO vs API — 3 nơi, dễ lệch |
| `get_traffic_stats` | Load 1000 rows vào RAM |

---

## P3 — Tính năng mở rộng (nice-to-have)

- [ ] Multi-keyword campaign Traffic (1 session = rotate keyword)
- [ ] Geo / language Google (`hl`, `gl`) theo proxy country
- [ ] Fingerprint seed cố định per campaign (`--fingerprint=seed`)
- [ ] Persistent browser profile (cookies warm-up trước search)
- [ ] A/B compare human profiles (conversion proxy metric)
- [ ] Telegram/Discord notify session done/fail
- [ ] Multi-user / multi-tenant campaigns
- [ ] Export CSV sessions & ranks

---

## Roadmap đề xuất (theo phase)

### Phase A — Ổn định cơ bản (1–2 ngày)

1. Fix `run.ps1` + single server instance  
2. Error messages đúng (proxy vs not found)  
3. UI: stop dùng `alert`, hiển thị lỗi rõ  
4. Xóa hoặc merge dead code search/browse  
5. Wire `session_count` → queue N sessions  

### Phase B — Proxy & reliability (2–3 ngày)

1. Traffic proxy rotation qua `VpstttProxyManager`  
2. CAPTCHA handling + status  
3. Stats SQL aggregation  
4. Cancel session API + UI button  
5. Tests API pagination + repository count  

### Phase C — Human behavior v2 (3–5 ngày)

1. Single human engine + profile seed  
2. Site consent popups, tab handling  
3. CloakBrowser native humanize thay custom mouse  
4. Screenshot on failure  
5. Benchmark: 10 session manual pass rate  

### Phase D — Production (1–2 tuần)

1. Auth + secrets env  
2. Docker + CI  
3. Real-time dashboard  
4. Monitoring & alerts  
5. Docs operator runbook  

---

## Checklist “bot ngon” (Definition of Done)

Bot được coi là **ngon cho mục tiêu buff traffic thủ công** khi:

- [ ] 10/10 session **completed** liên tiếp (direct IP, keyword page 1–3, site thật)
- [ ] 0 lỗi UI khi refresh / pagination / start
- [ ] Proxy ON: ≥ 8/10 session OK với IP rotate ổn định
- [ ] Session detail trace đủ: home → type → serp → click → browse ≥ 3 phút
- [ ] Human log có mix scroll/hover/highlight, không pattern lặp cố định
- [ ] Start 5 session queue tự động với delay giữa các session
- [ ] Server restart 1 lệnh, không ghost port

---

## Tham chiếu file quan trọng

| File | Vai trò |
|------|---------|
| `backend/app/services/traffic_runner.py` | Orchestrator chính |
| `backend/app/services/cloak_human.py` | Human behavior sync (mới) |
| `backend/app/services/human_behavior.py` | Human async — **chưa dùng** |
| `backend/app/services/google_search.py` | Search cũ — **chưa dùng** |
| `backend/app/proxy/vpsttt_manager.py` | Rotation SEO |
| `backend/app/static/app.js` | Dashboard logic |
| `config.yaml` | Proxy, duration, limits |
| `run.ps1` | Bootstrap Windows |

---

## Ghi chú vận hành hiện tại

1. **Tắt proxy** sidebar trước khi test nếu VPSTTT chưa whitelist IP.  
2. **Restart sạch:** `Get-Process python* | Stop-Process -Force` → `.\run.ps1`  
3. Keyword phải **có site trên SERP** — bot không "SEO" site lên top.  
4. Session fail cũ (1–3) là proxy tunnel — không phải bug search.

---

*Tài liệu này là living doc — cập nhật khi hoàn thành từng mục `[ ]` → `[x]`.*

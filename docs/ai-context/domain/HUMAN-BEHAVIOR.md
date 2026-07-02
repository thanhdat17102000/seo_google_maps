# HUMAN-BEHAVIOR.md

> **Tier 3 - Domain Knowledge** | Load when implementing human-like behavior

---

## Overview

Dự án có **hai engine** human-like, dùng ở hai luồng khác nhau:

| Engine | File | Luồng |
|--------|------|-------|
| **CloakHumanSession** | `backend/app/services/cloak_human.py` | Traffic bot (CloakBrowser) |
| **HumanActionEngine** | `backend/app/services/human_actions.py` | SEO rank check (Chrome CDP) |

Cả hai dựa trên **HumanizationProfile** từ `backend/app/services/human_profile.py` — mỗi session có "personality" riêng (seed, tốc độ gõ, scroll, pause…).

Orchestration chính:

- Traffic: `backend/app/services/traffic_runner.py` → `_init_human_engine()`, `_phase1_google_search()`, `_phase2_browse_website()`
- SEO: `backend/app/services/seo_runner.py` → `HumanActionEngine` qua CDP

---

## 1. Danh sách hành động (action types)

### A. Traffic bot — `CloakHumanSession`

Các action được log qua `log_action(action_type=...)`:

| Action | Mô tả |
|--------|--------|
| **scroll** | Cuộn từng chunk (1–3 burst, smooth/auto), hướng down ~75–90%, đôi khi up |
| **scroll_to_bottom** | Quét trang xuống đáy theo 3–9 chunk, xen kẽ idle/hover/highlight |
| **mouse_move** | Di chuột pseudo-Bézier tới điểm ngẫu nhiên trong viewport |
| **hover** | Hover link/button (`a`, `button`, `.btn`, `nav a`…) 0.5–4.5s |
| **highlight** | Kéo chọn text trên `p/span/h1–h4/li/td`; 15% copy Ctrl+C, 55% Escape |
| **click_viewport** | Click điểm ngẫu nhiên (giả mis-click) |
| **click_link** | Click link nội bộ (lọc logout/cart/checkout/social); có thể navigate |
| **idle_reading** | "Đọc" im 1.5–5s (ngắn) hoặc ~7.5–29s (dài, từ config) |
| **explore_skip** | 5–15% bỏ qua explore — giả "do dự" |
| **copy_text** | Sau highlight, thỉnh thoảng copy |

**Hành vi ngoài class** (helpers trong `cloak_human.py` + `traffic_runner.py`):

| Hành vi | Khi nào |
|---------|---------|
| **human_type_text** | Gõ keyword Google: typo + backspace, delay từng ký tự, pause giữa từ |
| **human_click_element** | Click ô search, consent, SERP result — offset ngẫu nhiên trong bounding box |
| **_move_mouse_steps** | Chuột theo curve smoothstep + jitter |
| **SERP decoy hover** | Trước click target: shuffle 0–3 kết quả khác, hover + đôi khi highlight |
| **SERP scroll-to-target** | Chia scroll thành 1–3 bước trước khi click |

### B. SEO runner — `HumanActionEngine` (async CDP)

| Action | Mô tả |
|--------|--------|
| **mouse_move** | Bézier thật (4 control points), 12–28 bước |
| **scroll_wheel** / **scroll_reverse** | Cuộn wheel tại vị trí gần giữa màn hình ± offset |
| **hover** | Dwell 300–1200ms |
| **click** | Click với offset ± `click_offset_ratio` |
| **type_char** | Gõ từng ký tự + **micro_pause** |
| **select_text** | Chọn block text ngẫu nhiên (p/span/li/h1–h3/div, >40 ký tự) |
| **read_dwell** | Ở lại trang 15–90s, xen scroll + jitter chuột |
| **micro_pause** | Pause ngắn giữa thao tác |
| **focus_blur** | `Page.bringToFront` |

---

## 2. Luồng theo phase (Traffic)

```mermaid
flowchart TD
    subgraph phase1 [Phase1_GoogleSearch]
        Home[Open google.com]
        ExploreHome["explore_page safe light 1-3 actions 85%"]
        Consent[Click consent]
        TypeKeyword[human_type_text]
        SerpExplore["explore_page safe light/medium 2-5 actions"]
        DecoyHover[Decoy hover trên SERP]
        ClickTarget[Scroll + click organic result]
    end
    subgraph phase2 [Phase2_BrowseSite]
        DwellPick["duration random theo dwell_profiles 3-5 phút"]
        BrowseSession["execute_browse_session loop"]
    end
    Home --> ExploreHome --> Consent --> TypeKeyword --> SerpExplore --> DecoyHover --> ClickTarget --> DwellPick --> BrowseSession
```

**Phase 2** gọi `execute_browse_session(duration_minutes)` — vòng lặp chính cho đến hết thời gian dwell (3–4 phút mặc định, blog 3–5, shop 2–4).

---

## 3. Cơ chế random — 4 lớp

### Lớp 1: Profile cố định theo session (`HumanizationProfile`)

`build_humanization_profile()` trong `human_profile.py` tạo seed `10_000–99_999_999` (hoặc truyền vào), rồi derive toàn bộ tham số:

- `target_seconds = uniform(8, 25)` → scale tốc độ (`natural_fast` 0.72×, `balanced` 1×, `careful` 1.18×)
- Scroll distance: ~35–95px (scaled)
- Micro-pause probability: 18–30%
- Key/space/click pause ranges
- `click_offset_ratio`: 10–22%

Traffic runner map dwell từ config:

```python
build_humanization_profile(
    dwell_seconds_min=session_duration_min * 60,
    dwell_seconds_max=session_duration_max * 60,
)
```

**Lưu ý:** `CloakHumanSession` dùng profile cho scroll distance/pause; nhiều chỗ vẫn dùng `random` global (không bind seed profile).

### Lớp 2: Weighted random chọn hành động

**`explore_page()`** — mix micro-actions (light 1–3, medium 2–6, heavy 4–10 lần):

- Mỗi vòng: `random.choices()` với weights **random lại mỗi lần** (không cố định)
- Mode **safe=True** (Google home/SERP): không `click_viewport` / `click_link`
- Mode **safe=False**: thêm click viewport + link

Weights mẫu (mode thường):

- scroll 35–65%, scroll_bottom 5–20%, hover 8–22%, highlight 4–14%, mouse 5–15%, click_viewport 2–8%, click_link 3–12%, idle 4–12%, nothing 5–18%

**`execute_browse_session()`** — vòng lặp dài trên target site (threshold cố định):

| Roll | Hành động |
|------|-----------|
| < 0.42 | scroll_chunk |
| < 0.58 | scroll_to_bottom |
| < 0.70 | hover |
| < 0.80 | highlight |
| < 0.88 | mouse_move |
| < 0.93 | click_viewport |
| < 0.97 | click_link (same domain, 55% navigate) |
| else | pause 0.8–3.5s |

### Lớp 3: Uniform / randint cho chi tiết từng hành động

Ví dụ tiêu biểu trong `cloak_human.py`:

- Scroll: `bursts = randint(1,3)`, `behavior = smooth` 72%, pause sau scroll từ profile
- Highlight: `start_frac/end_frac` ngẫu nhiên, drag 4–12 bước, jitter ±2px
- Click element: x = 20–80% width, y = 25–75% height box
- Typing: 5–12% "suy nghĩ" giữa ký tự; 2–6% gõ sai + Backspace; delay 35–320ms theo 3 tier
- Mouse path: 6–18 steps, jitter ±8px, sleep 12–55ms/step

**HumanActionEngine** dùng `random.Random(profile.seed)` — **deterministic trong 1 profile** cho CDP actions.

### Lớp 4: Config & session-level random

Từ `TrafficBotSettings` trong `backend/app/config.py` (`config.yaml` → `traffic_bot`):

| Config | Default | Ảnh hưởng |
|--------|---------|-----------|
| `scroll_interval_min/max` | 3–8s | Pause giữa actions (× uniform 0.4–1.5) |
| `idle_interval_min/max` | 30–45s | Trigger `idle_reading` dài |
| `session_duration_min/max` | 3–4 phút | Thời gian browse phase 2 |
| `dwell_profiles` | blog/shop/default | Random phút theo loại site |
| `viewport_widths/heights` | 1280–1920 × 720–1080 | `random.choice` mỗi session |
| `max_actions_per_session` | 50 | Cap tổng actions |
| `max_internal_nav_depth` | 3 | Giới hạn click link lồng nhau |
| `inter_session_delay_min/max` | 30–120s | Delay giữa các session queue |

Orchestration random khác trong `traffic_runner.py`:

- 85% explore nhẹ khi vào Google home
- 35% move mouse trước click search box
- SERP: `random.choice(["light","medium"])`, `randint(2,5)` actions
- Decoy: `random.shuffle` + 0–3 hover decoy, 20% highlight
- Phase 2 duration: `randint(dur_min, dur_max)` theo host (shop/blog/default)

---

## 4. CloakBrowser `humanize=True`

Traffic runner launch browser với `humanize=True` — CloakBrowser tự xử lý mouse/keyboard stealth ở tầng engine; code project **bổ sung thêm** layer hành vi cấp cao (scroll pattern, SERP decoy, dwell loop).

---

## 5. Action logging

Mọi hành động quan trọng ghi vào DB qua `traffic_actions` (type + metadata JSON): `scroll`, `hover`, `highlight`, `click_link`, `type`, `target_click`, `idle_reading`, v.v.

SEO sessions log qua `repo.log_action(session_id, action_type, params)`.

---

## 6. So sánh nhanh Traffic vs SEO

| Khía cạnh | Traffic (CloakHuman) | SEO (HumanActionEngine) |
|-----------|----------------------|-------------------------|
| Browser | CloakBrowser sync API | Chrome CDP async |
| Typo khi gõ | Có (`human_type_text`) | Không |
| Browse lâu | `execute_browse_session` 3–4+ phút | `read_dwell` 15–90s |
| Click link nội bộ | Có, filter domain | Không (chỉ rank + optional click target) |
| SERP decoy | Có (traffic_runner) | Có (hover decoy, seo_runner) |
| Seed deterministic | Profile partial | Full qua `rng = Random(seed)` |

---

## 7. Anti-Detection Measures

1. **Random timing**: Interval giữa actions không cố định (config × uniform multiplier)
2. **Variable actions**: Mix scroll, hover, highlight, click, idle — weights thay đổi mỗi vòng
3. **Reading pauses**: `idle_reading` ngắn/dài + explore_skip giả do dự
4. **Mouse curves**: Pseudo-Bézier (`cloak_human`) hoặc Bézier 4 điểm (`human_actions`); CloakBrowser `humanize=True` thêm stealth layer
5. **Session personality**: `HumanizationProfile` seed per session
6. **SERP decoy**: Hover kết quả không phải target trước khi click
7. **Typing realism**: Typo + backspace, burst typing, pause giữa từ (traffic only)

---

## Key Files

| File | Role |
|------|------|
| `backend/app/services/cloak_human.py` | CloakHumanSession + human_type_text, human_click_element |
| `backend/app/services/human_actions.py` | HumanActionEngine (CDP async) |
| `backend/app/services/human_profile.py` | HumanizationProfile builder |
| `backend/app/services/traffic_runner.py` | Phase 1/2 orchestration, SERP decoy |
| `backend/app/services/seo_runner.py` | SEO flow với HumanActionEngine |
| `backend/app/config.py` | TrafficBotSettings, SeoSettings defaults |

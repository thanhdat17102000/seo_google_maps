# E2E Manual Checklist

## Pre-flight
- [ ] `.\run.ps1` — health OK at http://127.0.0.1:8767/health
- [ ] Proxy OFF for direct IP test
- [ ] Keyword has target site on SERP page 1–3

## Traffic bot (direct IP)
- [ ] Create campaign, session_count=5
- [ ] Start queue — 5 sessions run with inter-session delay
- [ ] Session detail trace: home → type → serp → click → browse
- [ ] 10/10 consecutive completed (stretch goal)

## Proxy ON
- [ ] Whitelist IP on VPSTTT panel
- [ ] Proxy test OK on home page
- [ ] ≥ 8/10 sessions OK with rotation

## UI
- [ ] No blocking alert/confirm — toasts work
- [ ] Stop queue button works
- [ ] Pagination refresh without errors
- [ ] SSE updates session list

## Server
- [ ] Restart via run.ps1 — no ghost port 8767

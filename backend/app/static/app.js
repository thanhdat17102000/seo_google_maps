/** Shared UI logic for SEO Google Search Tool */

const App = (() => {
  const PROXY_STORAGE_KEY = 'seo_tool_use_proxy';
  const PAGE_SIZE_KEY = 'seo_tool_page_size';

  const listPages = {
    trafficCampaigns: 1,
    trafficPhiens: 1,
    trafficSessions: 1,
    trafficRanks: 1,
    seoCampaigns: 1,
    seoSessions: 1,
    seoRanks: 1,
  };

  const trafficRuntimeConfig = {
    maxKeywordsPerPhien: 0,
    maxConcurrentBrowsers: 1,
    devMode: false,
  };

  const API = {
    traffic: '/api/traffic',
    campaigns: '/api/campaigns',
    jobs: '/api/jobs',
    history: '/api/history',
    proxy: '/api/proxy',
  };

  async function parseError(res) {
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') return data.detail;
      if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg || JSON.stringify(d)).join(', ');
      return data.message || data.error || JSON.stringify(data);
    } catch {
      return res.statusText || 'Unknown error';
    }
  }

  async function fetchJson(url, options = {}) {
    const res = await fetch(url, options);
    if (!res.ok) throw new Error(await parseError(res));
    return res.json();
  }

  function badge(status) {
    const cls = (status || 'pending').replace(/\s/g, '_');
    return `<span class="badge badge-${cls}">${status}</span>`;
  }

  function showAlert(el, message, type = 'success') {
    if (!el) return;
    el.innerHTML = `<div class="alert alert-${type}">${message}</div>`;
    setTimeout(() => { el.innerHTML = ''; }, 6000);
  }

  function showToast(message, type = 'success') {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      container.className = 'toast-container';
      document.body.appendChild(container);
    }
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.classList.add('toast-out'), 4500);
    setTimeout(() => toast.remove(), 5000);
  }

  function confirmDialog(message) {
    return new Promise((resolve) => {
      let overlay = document.getElementById('confirm-overlay');
      if (!overlay) {
        overlay = document.createElement('div');
        overlay.id = 'confirm-overlay';
        overlay.className = 'confirm-overlay';
        overlay.innerHTML = `
          <div class="confirm-box">
            <p id="confirm-message"></p>
            <div class="confirm-actions">
              <button type="button" class="btn btn-secondary" id="confirm-cancel">Hủy</button>
              <button type="button" class="btn" id="confirm-ok">OK</button>
            </div>
          </div>`;
        document.body.appendChild(overlay);
      }
      document.getElementById('confirm-message').textContent = message;
      overlay.style.display = 'flex';
      const cleanup = (result) => {
        overlay.style.display = 'none';
        resolve(result);
      };
      document.getElementById('confirm-cancel').onclick = () => cleanup(false);
      document.getElementById('confirm-ok').onclick = () => cleanup(true);
    });
  }

  function truncateError(msg, max = 40) {
    if (!msg) return '—';
    if (msg.length <= max) return msg;
    return `${msg.slice(0, max)}…`;
  }

  function renderEmpty(message = 'Chưa có dữ liệu') {
    return `<p class="empty-state">${message}</p>`;
  }

  // ─── Pagination ───────────────────────────────────────────────────────

  function getPageSize() {
    const stored = localStorage.getItem(PAGE_SIZE_KEY);
    const size = stored ? parseInt(stored, 10) : 20;
    return [10, 20, 50].includes(size) ? size : 20;
  }

  async function fetchPaginated(url, page, pageSize) {
    const sep = url.includes('?') ? '&' : '?';
    const raw = await fetchJson(`${url}${sep}page=${page}&page_size=${pageSize}`);
    return normalizePaginated(raw, page, pageSize);
  }

  function normalizePaginated(raw, page, pageSize) {
    if (raw == null) {
      return { items: [], total: 0, page, page_size: pageSize, total_pages: 1 };
    }
    if (Array.isArray(raw)) {
      return {
        items: raw,
        total: raw.length,
        page: 1,
        page_size: pageSize,
        total_pages: Math.max(1, Math.ceil(raw.length / pageSize)),
      };
    }
    if (raw && Array.isArray(raw.items)) {
      return {
        items: raw.items,
        total: raw.total ?? raw.items.length,
        page: raw.page ?? page,
        page_size: raw.page_size ?? pageSize,
        total_pages: raw.total_pages ?? 1,
      };
    }
    return { items: [], total: 0, page, page_size: pageSize, total_pages: 1 };
  }

  function renderPagination(containerId, meta, onPageChange) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!meta || meta.total === 0) {
      el.innerHTML = '';
      return;
    }
    const { page, page_size: pageSize, total_pages: totalPages, total } = meta;
    el.innerHTML = `
      <div class="pagination-info">Trang ${page} / ${totalPages} · ${total} mục</div>
      <div class="pagination-controls">
        <label class="pagination-size-label">
          <select class="pagination-size-select" aria-label="Số dòng mỗi trang">
            <option value="10" ${pageSize === 10 ? 'selected' : ''}>10 / trang</option>
            <option value="20" ${pageSize === 20 ? 'selected' : ''}>20 / trang</option>
            <option value="50" ${pageSize === 50 ? 'selected' : ''}>50 / trang</option>
          </select>
        </label>
        <button type="button" class="btn btn-sm btn-secondary pagination-prev" ${page <= 1 ? 'disabled' : ''}>« Trước</button>
        <button type="button" class="btn btn-sm btn-secondary pagination-next" ${page >= totalPages ? 'disabled' : ''}>Sau »</button>
      </div>
    `;
    el.querySelector('.pagination-prev')?.addEventListener('click', () => {
      if (page > 1) onPageChange(page - 1);
    });
    el.querySelector('.pagination-next')?.addEventListener('click', () => {
      if (page < totalPages) onPageChange(page + 1);
    });
    el.querySelector('.pagination-size-select')?.addEventListener('change', (e) => {
      localStorage.setItem(PAGE_SIZE_KEY, e.target.value);
      onPageChange(1);
    });
  }

  // ─── Global proxy toggle (sidebar, all pages) ─────────────────────────

  function getUseProxy() {
    const el = document.getElementById('global-use-proxy');
    if (el) return el.checked;
    const stored = localStorage.getItem(PROXY_STORAGE_KEY);
    if (stored !== null) return stored === 'true';
    return false;
  }

  function updateProxyBanner() {
    const banner = document.getElementById('proxy-mode-banner');
    if (!banner) return;
    const on = getUseProxy();
    banner.className = `proxy-mode-banner ${on ? 'mode-proxy' : 'mode-direct'}`;
    banner.innerHTML = on
      ? '<strong>Proxy BẬT</strong> — session/job sẽ chạy qua VPSTTT (cần token + proxy hoạt động).'
      : '<strong>Proxy TẮT</strong> — chạy bằng IP trực tiếp của máy. Bật checkbox ở sidebar trái nếu cần proxy.';
  }

  function initGlobalProxy() {
    const checkbox = document.getElementById('global-use-proxy');
    if (!checkbox) return;

    const stored = localStorage.getItem(PROXY_STORAGE_KEY);
    checkbox.checked = stored !== null ? stored === 'true' : false;

    checkbox.addEventListener('change', () => {
      localStorage.setItem(PROXY_STORAGE_KEY, String(checkbox.checked));
      updateProxyBanner();
    });

    updateProxyBanner();
  }

  // ─── Home ───────────────────────────────────────────────────────────────

  async function loadProxyPanel(resultEl) {
    const statusEl = document.getElementById('proxy-status');
    try {
      const data = await fetchJson(`${API.proxy}/status`);
      statusEl.innerHTML = `
        Proxy: <strong>${data.enabled ? 'bật (config)' : 'tắt (config)'}</strong> ·
        Token: <strong>${data.configured ? 'đã cấu hình' : 'chưa cấu hình'}</strong> ·
        ID: <strong>${data.proxy_id || '—'}</strong>
        ${data.current_public_ip ? ` · IP hiện tại: <strong>${data.current_public_ip}</strong>` : ''}
      `;
    } catch (err) {
      statusEl.textContent = `Lỗi: ${err.message}`;
    }

    document.getElementById('btn-proxy-test')?.addEventListener('click', async () => {
      try {
        const data = await fetchJson(`${API.proxy}/test`);
        showAlert(resultEl, data.success ? 'Kết nối VPSTTT OK' : `Lỗi: ${data.error || 'failed'}`, data.success ? 'success' : 'error');
      } catch (err) {
        showAlert(resultEl, err.message, 'error');
      }
    });

    document.getElementById('btn-proxy-rotate')?.addEventListener('click', async () => {
      try {
        const data = await fetchJson(`${API.proxy}/rotate`, { method: 'POST' });
        showAlert(resultEl, data.success !== false ? 'Đã gửi lệnh xoay IP' : (data.error || 'Lỗi xoay IP'), data.success !== false ? 'success' : 'error');
        loadProxyPanel(resultEl);
      } catch (err) {
        showAlert(resultEl, err.message, 'error');
      }
    });
  }

  async function initHome() {
    const proxyResult = document.getElementById('proxy-result');
    loadProxyPanel(proxyResult);

    try {
      const [trafficCampaigns, trafficStats, trafficSessions, seoCampaigns, seoSessions] = await Promise.all([
        fetchJson(`${API.traffic}/campaigns?page=1&page_size=1`),
        fetchJson(`${API.traffic}/stats`),
        fetchPaginated(`${API.traffic}/sessions`, 1, 5),
        fetchJson(`${API.campaigns}?page=1&page_size=1`),
        fetchPaginated(`${API.history}/sessions`, 1, 5),
      ]);

      document.getElementById('stat-traffic-campaigns').textContent = normalizePaginated(trafficCampaigns, 1, 1).total ?? 0;
      document.getElementById('stat-traffic-sessions').textContent = trafficStats.total_sessions ?? 0;
      document.getElementById('stat-seo-campaigns').textContent = normalizePaginated(seoCampaigns, 1, 1).total ?? 0;
      document.getElementById('stat-seo-sessions').textContent = normalizePaginated(seoSessions, 1, 5).total ?? 0;

      const trafficEl = document.getElementById('recent-traffic-sessions');
      const trafficItems = trafficSessions.items || [];
      if (trafficEl && trafficItems.length) {
        trafficEl.innerHTML = `<table><tr><th>ID</th><th>Status</th><th></th></tr>${
          trafficItems.map((s) => `<tr><td>#${s.id}</td><td>${badge(s.status)}</td><td><a href="/traffic/sessions/${s.id}">Chi tiết</a></td></tr>`).join('')
        }</table>`;
      } else if (trafficEl) {
        trafficEl.innerHTML = renderEmpty('Chưa có traffic session');
      }

      const seoEl = document.getElementById('recent-seo-sessions');
      const seoItems = seoSessions.items || [];
      if (seoEl && seoItems.length) {
        seoEl.innerHTML = `<table><tr><th>Keyword</th><th>Rank</th><th>Status</th><th></th></tr>${
          seoItems.map((s) => `<tr><td>${s.keyword}</td><td>${s.rank ?? '—'}</td><td>${badge(s.status)}</td><td><a href="/seo/sessions/${s.id}">Chi tiết</a></td></tr>`).join('')
        }</table>`;
      } else if (seoEl) {
        seoEl.innerHTML = renderEmpty('Chưa có SEO session');
      }
    } catch (err) {
      console.error(err);
    }
  }

  function getSelectedEngines() {
    const boxes = document.querySelectorAll('input[name="traffic-engine"]:checked');
    const engines = Array.from(boxes).map((el) => el.value);
    return engines.length ? engines : ['google'];
  }

  function formatEngines(engines) {
    if (!engines) return 'google';
    if (Array.isArray(engines)) return engines.join(', ');
    try {
      const parsed = JSON.parse(engines);
      return Array.isArray(parsed) ? parsed.join(', ') : String(engines);
    } catch {
      return String(engines);
    }
  }

  function formatKeywords(keywords, fallback) {
    if (Array.isArray(keywords) && keywords.length) return keywords.join(', ');
    if (typeof keywords === 'string' && keywords.startsWith('[')) {
      try {
        const parsed = JSON.parse(keywords);
        if (Array.isArray(parsed) && parsed.length) return parsed.join(', ');
      } catch { /* ignore */ }
    }
    return fallback || keywords || '—';
  }

  function countKeywordsFromText(raw) {
    if (!raw || !String(raw).trim()) return 0;
    return String(raw).split('\n').map((l) => l.trim()).filter(Boolean).length;
  }

  function chromeRunsPerPhien(keywordCount, engineCount, maxKwPerPhien) {
    if (!keywordCount || !engineCount) return 0;
    const kwInPhien = maxKwPerPhien > 0 ? Math.min(keywordCount, maxKwPerPhien) : keywordCount;
    return kwInPhien * engineCount;
  }

  function updateTrafficRunEstimate() {
    const el = document.getElementById('traffic-run-estimate');
    if (!el) return;
    const kwCount = countKeywordsFromText(document.getElementById('traffic-keywords')?.value || '');
    const engineCount = getSelectedEngines().length;
    const phienCount = parseInt(document.getElementById('traffic-session-count')?.value || '1', 10) || 1;
    const maxKw = trafficRuntimeConfig.maxKeywordsPerPhien;
    const chromePerPhien = chromeRunsPerPhien(kwCount, engineCount, maxKw);
    const kwPerPhienLabel = maxKw > 0 ? `tối đa ${Math.min(kwCount || maxKw, maxKw)} kw` : `${kwCount} kw`;
    if (!kwCount) {
      el.innerHTML = 'Nhập keywords → hệ thống tính số <strong>Chrome/phiên</strong> (không phải số phiên).';
      return;
    }
    el.innerHTML = [
      `<strong>Ước tính khi Start:</strong> ${phienCount} phiên × ${chromePerPhien} Chrome/phiên`,
      `= <strong>${phienCount * chromePerPhien}</strong> lần mở browser.`,
      `Mỗi phiên: 1 IP, ${kwPerPhienLabel} × ${engineCount} engine.`,
      'Mỗi Chrome xong → đóng &amp; xóa data.',
    ].join(' ');
  }

  // ─── Traffic Bot ────────────────────────────────────────────────────────

  function initTraffic() {
    const form = document.getElementById('traffic-campaign-form');
    const formResult = document.getElementById('traffic-form-result');

    form?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const name = document.getElementById('traffic-name').value.trim();
      const keywordsRaw = document.getElementById('traffic-keywords').value.trim();
      const website = document.getElementById('traffic-website').value.trim();
      const sessionCount = document.getElementById('traffic-session-count').value;
      const engines = getSelectedEngines();
      const firstKeyword = keywordsRaw.split('\n').map((l) => l.trim()).filter(Boolean)[0] || '';
      const params = new URLSearchParams({
        name,
        keyword: firstKeyword,
        target_website: website,
        session_count: sessionCount,
        keywords: keywordsRaw,
        search_engines: JSON.stringify(engines),
      });
      try {
        const data = await fetchJson(`${API.traffic}/campaigns?${params.toString()}`, { method: 'POST' });
        showAlert(formResult, `Đã tạo campaign #${data.id} (${data.keywords?.length || 1} kw × ${data.search_engines?.length || 1} engine)`, 'success');
        form.reset();
        document.getElementById('traffic-session-count').value = '1';
        document.querySelector('input[name="traffic-engine"][value="google"]').checked = true;
        loadTrafficCampaigns(listPages.trafficCampaigns);
        populatePhienCampaignFilter();
        updateTrafficRunEstimate();
      } catch (err) {
        showAlert(formResult, err.message, 'error');
      }
    });

    document.getElementById('btn-traffic-refresh')?.addEventListener('click', () => loadTrafficCampaigns(listPages.trafficCampaigns));
    document.getElementById('btn-traffic-purge')?.addEventListener('click', purgeTrafficAll);
    document.getElementById('btn-traffic-phiens-refresh')?.addEventListener('click', () => loadTrafficPhiens(listPages.trafficPhiens));
    document.getElementById('traffic-filter-campaign-phien')?.addEventListener('change', () => loadTrafficPhiens(1));
    document.getElementById('btn-traffic-sessions-refresh')?.addEventListener('click', () => loadTrafficSessions(listPages.trafficSessions));
    document.getElementById('btn-traffic-stop')?.addEventListener('click', stopTrafficQueue);
    document.getElementById('traffic-filter-status')?.addEventListener('change', () => loadTrafficSessions(1));
    document.getElementById('btn-traffic-export')?.addEventListener('click', exportTrafficSessions);
    document.getElementById('btn-traffic-ranks-refresh')?.addEventListener('click', () => loadTrafficRanks(listPages.trafficRanks));

    document.getElementById('traffic-keywords')?.addEventListener('input', updateTrafficRunEstimate);
    document.getElementById('traffic-session-count')?.addEventListener('input', updateTrafficRunEstimate);
    document.querySelectorAll('input[name="traffic-engine"]').forEach((box) => {
      box.addEventListener('change', updateTrafficRunEstimate);
    });

    loadTrafficCampaigns(1);
    populatePhienCampaignFilter();
    loadTrafficPhiens(1);
    loadTrafficSessions(1);
    loadTrafficRanks(1);
    loadTrafficCharts();
    loadTrafficConfigHint();
    connectTrafficEvents();

    if (window.location.hash === '#sessions') {
      document.getElementById('sessions')?.scrollIntoView({ behavior: 'smooth' });
    }
    if (window.location.hash === '#phiens') {
      document.getElementById('phiens')?.scrollIntoView({ behavior: 'smooth' });
    }
  }

  async function loadTrafficCampaigns(page = 1) {
    const el = document.getElementById('traffic-campaigns-list');
    if (!el) return;
    listPages.trafficCampaigns = page;
    const pageSize = getPageSize();
    try {
      const data = await fetchPaginated(`${API.traffic}/campaigns`, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có campaign');
        renderPagination('traffic-campaigns-pagination', data, loadTrafficCampaigns);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>ID</th><th>Tên</th><th>Keywords</th><th>Engines</th><th>Website</th><th>Phiên</th><th>Status</th><th>Hành động</th></tr>
        ${items.map((c) => {
          const phienCount = c.phien_count || c.session_count || 1;
          const kwLabel = formatKeywords(c.keywords, c.keyword);
          const engList = Array.isArray(c.search_engines)
            ? c.search_engines
            : (() => { try { return JSON.parse(c.search_engines || '["google"]'); } catch { return ['google']; } })();
          const kwCount = Array.isArray(c.keywords)
            ? c.keywords.length
            : countKeywordsFromText(c.keywords || c.keyword || '');
          const engCount = engList.length || 1;
          const chromePerPhien = chromeRunsPerPhien(kwCount, engCount, trafficRuntimeConfig.maxKeywordsPerPhien);
          const engLabel = formatEngines(c.search_engines);
          return `<tr>
          <td>${c.id}</td><td>${c.name}</td><td title="${kwLabel}">${kwCount} kw</td>
          <td>${engLabel}</td><td>${c.target_website}</td>
          <td title="${chromePerPhien} Chrome/phiên">${phienCount} phiên</td>
          <td>${badge(c.status)}</td>
          <td class="actions-cell">
            <button type="button" class="btn btn-sm" onclick="App.startTrafficSession(${c.id}, ${phienCount}, ${kwCount}, ${engCount})">Start</button>
            <button type="button" class="btn btn-sm btn-danger" onclick="App.deleteTrafficCampaign(${c.id})">Xóa</button>
          </td>
        </tr>`;
        }).join('')}
      </table>`;
      renderPagination('traffic-campaigns-pagination', data, loadTrafficCampaigns);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function loadTrafficConfigHint() {
    const el = document.getElementById('traffic-config-hint');
    if (!el) return;
    try {
      const data = await fetchJson('/api/settings');
      const tb = data.traffic_bot || {};
      trafficRuntimeConfig.devMode = !!data.app?.dev_mode;
      trafficRuntimeConfig.maxKeywordsPerPhien = tb.max_keywords_per_phien ?? 0;
      trafficRuntimeConfig.maxConcurrentBrowsers = tb.max_concurrent_browsers ?? 1;
      const maxKw = trafficRuntimeConfig.maxKeywordsPerPhien;
      const kwLabel = maxKw > 0 ? `${maxKw} keywords/phiên` : 'không giới hạn kw/phiên';
      const conc = trafficRuntimeConfig.maxConcurrentBrowsers;
      el.innerHTML = `Config: <strong>${kwLabel}</strong>, <strong>${conc}</strong> Chrome song song/phiên, dev_mode=<strong>${trafficRuntimeConfig.devMode ? 'bật' : 'tắt'}</strong> — sửa <code>config.yaml</code>, restart server.`;
      updateTrafficRunEstimate();
      loadTrafficCampaigns(listPages.trafficCampaigns);
    } catch {
      el.textContent = 'Config: xem config.yaml (max_keywords_per_phien, dev_mode).';
    }
  }

  async function populatePhienCampaignFilter() {
    const select = document.getElementById('traffic-filter-campaign-phien');
    if (!select) return;
    try {
      const data = await fetchPaginated(`${API.traffic}/campaigns`, 1, 100);
      const items = data.items || [];
      const current = select.value;
      select.innerHTML = '<option value="">Tất cả</option>' + items.map((c) =>
        `<option value="${c.id}">#${c.id} ${c.name}</option>`
      ).join('');
      if (current) select.value = current;
    } catch { /* ignore */ }
  }

  async function loadTrafficPhiens(page = 1) {
    const el = document.getElementById('traffic-phiens-list');
    if (!el) return;
    listPages.trafficPhiens = page;
    const pageSize = getPageSize();
    const campaignId = document.getElementById('traffic-filter-campaign-phien')?.value || '';
    const baseUrl = campaignId
      ? `${API.traffic}/phien?campaign_id=${encodeURIComponent(campaignId)}`
      : `${API.traffic}/phien`;
    try {
      const data = await fetchPaginated(baseUrl, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có phiên — start campaign để tạo phiên tự động');
        renderPagination('traffic-phiens-pagination', data, loadTrafficPhiens);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>ID</th><th>Campaign</th><th>IP</th><th>Keywords</th><th>Engines</th><th>Chrome</th><th>Status</th><th></th></tr>
        ${items.map((p) => {
          const progress = `${p.completed_browsers || 0}/${p.total_browsers || 0}`;
          const kwLabel = Array.isArray(p.keywords) ? p.keywords.join(', ') : '—';
          const engLabel = Array.isArray(p.search_engines) ? p.search_engines.join(', ') : 'google';
          return `<tr>
          <td>${p.id}</td><td>#${p.campaign_id}</td><td>${p.proxy_ip || '—'}</td>
          <td title="${kwLabel}">${truncateError(kwLabel, 24)}</td><td>${engLabel}</td>
          <td>${progress}</td><td>${badge(p.status)}</td>
          <td><button type="button" class="btn btn-sm" onclick="App.showPhienDetail(${p.id})">Chi tiết</button></td>
        </tr>`;
        }).join('')}
      </table>`;
      renderPagination('traffic-phiens-pagination', data, loadTrafficPhiens);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function showPhienDetail(phienId) {
    const el = document.getElementById('traffic-phien-detail');
    if (!el) return;
    el.style.display = 'block';
    el.innerHTML = '<p style="color:var(--muted)">Đang tải...</p>';
    try {
      const data = await fetchJson(`${API.traffic}/phien/${phienId}`);
      const runs = data.browser_runs || [];
      el.innerHTML = `
        <h3 style="margin:0 0 8px">Phiên #${data.id} — IP: ${data.proxy_ip || 'chưa gán'}</h3>
        <p style="color:var(--muted);font-size:0.85rem;margin:0 0 12px">
          ${(data.keywords || []).length} keyword × [${(data.search_engines || []).join(', ')}] → ${data.target_website}.
          Mỗi dòng Chrome bên dưới = mở browser mới, xong thì đóng sạch.
        </p>
        ${runs.length ? `<table>
          <tr><th>Chrome #</th><th>Keyword</th><th>Engine</th><th>Status</th><th>Rank</th><th></th></tr>
          ${runs.map((r) => `<tr>
            <td>${r.id}</td><td>${r.keyword || '—'}</td><td>${r.search_engine || 'google'}</td>
            <td>${badge(r.status)}</td><td>${r.rank != null ? '#' + r.rank : '—'}</td>
            <td><a href="/traffic/sessions/${r.id}">Trace</a></td>
          </tr>`).join('')}
        </table>` : renderEmpty('Chưa có browser run')}
      `;
      el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function loadTrafficSessions(page = 1) {
    const el = document.getElementById('traffic-sessions-list');
    if (!el) return;
    listPages.trafficSessions = page;
    const pageSize = getPageSize();
    const statusFilter = document.getElementById('traffic-filter-status')?.value || '';
    const baseUrl = statusFilter
      ? `${API.traffic}/sessions?status=${encodeURIComponent(statusFilter)}`
      : `${API.traffic}/sessions`;
    try {
      const data = await fetchPaginated(baseUrl, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có session');
        renderPagination('traffic-sessions-pagination', data, loadTrafficSessions);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>ID</th><th>Phiên</th><th>Keyword</th><th>Engine</th><th>Status</th><th>Rank</th><th>Proxy</th><th>Actions</th><th>Duration</th><th>Lỗi</th><th></th></tr>
        ${items.map((s) => {
          const errShort = truncateError(s.error_message, 36);
          const errCell = s.error_message
            ? `<span title="${(s.error_message || '').replace(/"/g, '&quot;')}">${errShort}</span> <a href="/traffic/sessions/${s.id}">trace</a>`
            : '—';
          const stopBtn = s.status === 'running'
            ? `<button type="button" class="btn btn-sm btn-danger" onclick="App.stopTrafficQueue(${s.id})">Stop</button> `
            : '';
          const rankCell = s.rank != null ? `#${s.rank}` : '—';
          return `<tr>
          <td>${s.id}</td><td>${s.phien_id ? '#' + s.phien_id : '—'}</td>
          <td>${s.keyword || '—'}</td><td>${s.search_engine || 'google'}</td>
          <td>${badge(s.status)}</td>
          <td>${rankCell}</td>
          <td>${s.proxy_ip || '—'}</td><td>${s.actions_count || 0}</td>
          <td>${s.duration_seconds ? s.duration_seconds + 's' : '—'}</td>
          <td style="color:#f85149;font-size:0.8rem">${errCell}</td>
          <td>${stopBtn}<a href="/traffic/sessions/${s.id}">Chi tiết</a></td>
        </tr>`;
        }).join('')}
      </table>`;
      renderPagination('traffic-sessions-pagination', data, loadTrafficSessions);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function startTrafficSession(campaignId, phienCount = 1, kwCount = 0, engineCount = 1) {
    const useProxy = getUseProxy();
    const modeLabel = useProxy ? 'qua proxy VPSTTT' : 'IP trực tiếp';
    const chromePerPhien = chromeRunsPerPhien(kwCount, engineCount, trafficRuntimeConfig.maxKeywordsPerPhien);
    const totalChrome = phienCount * chromePerPhien;
    const devNote = trafficRuntimeConfig.devMode ? '\n• dev_mode: KHÔNG đổi IP giữa phiên' : '\n• Hết phiên → IP mới cho phiên tiếp';
    const ok = await confirmDialog(
      `Start campaign #${campaignId}?\n\n`
      + `• ${phienCount} phiên (mỗi phiên = 1 IP)\n`
      + `• ${chromePerPhien} Chrome/phiên (kw × engine)\n`
      + `• Tổng ~${totalChrome} lần mở browser\n`
      + `• Mỗi Chrome xong → đóng & xóa data${devNote}\n`
      + `• Chế độ: ${modeLabel}`
    );
    if (!ok) return;
    try {
      const data = await fetchJson(
        `${API.traffic}/sessions/start?campaign_id=${campaignId}&use_proxy=${useProxy}`,
        { method: 'POST' }
      );
      showToast(data.message || `Queue ${phienCount} phiên — ${data.use_proxy ? 'có proxy' : 'IP trực tiếp'}`, 'success');
      document.getElementById('phiens')?.scrollIntoView({ behavior: 'smooth' });
      loadTrafficPhiens(listPages.trafficPhiens);
      loadTrafficSessions(listPages.trafficSessions);
      loadTrafficCampaigns(listPages.trafficCampaigns);
    } catch (err) {
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  }

  async function stopTrafficQueue(sessionId) {
    const url = sessionId
      ? `${API.traffic}/sessions/stop?session_id=${sessionId}`
      : `${API.traffic}/sessions/stop`;
    try {
      await fetchJson(url, { method: 'POST' });
      showToast('Đã gửi lệnh dừng session/queue', 'info');
      loadTrafficSessions(listPages.trafficSessions);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function exportTrafficSessions() {
    window.location.href = `${API.traffic}/sessions/export`;
  }

  async function loadTrafficRanks(page = 1) {
    const el = document.getElementById('traffic-ranks-list');
    if (!el) return;
    listPages.trafficRanks = page;
    const pageSize = getPageSize();
    try {
      const data = await fetchPaginated(`${API.traffic}/ranks`, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có snapshot rank');
        renderPagination('traffic-ranks-pagination', data, loadTrafficRanks);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>Thời gian</th><th>Keyword</th><th>Website</th><th>Rank</th><th>Trang SERP</th><th>Proxy IP</th><th></th></tr>
        ${items.map((r) => `<tr>
          <td>${new Date(r.created_at).toLocaleString('vi-VN')}</td>
          <td>${r.keyword}</td><td>${r.website}</td>
          <td>${r.rank ?? '—'}</td><td>${r.serp_page ?? '—'}</td>
          <td>${r.proxy_ip || '—'}</td>
          <td><a href="/traffic/sessions/${r.session_id}">Session</a></td>
        </tr>`).join('')}
      </table>`;
      renderPagination('traffic-ranks-pagination', data, loadTrafficRanks);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function loadTrafficCharts() {
    const el = document.getElementById('traffic-charts');
    if (!el) return;
    try {
      const data = await fetchJson(`${API.traffic}/charts`);
      el.innerHTML = `
        <div class="chart-row">
          <div class="chart-stat"><span class="chart-label">Success</span><strong>${data.success_rate}%</strong></div>
          <div class="chart-stat"><span class="chart-label">Failed</span><strong>${data.failure_rate}%</strong></div>
          <div class="chart-stat"><span class="chart-label">CAPTCHA</span><strong>${data.captcha_rate}%</strong></div>
          <div class="chart-stat"><span class="chart-label">Avg duration</span><strong>${data.avg_duration_seconds}s</strong></div>
        </div>`;
    } catch {
      el.innerHTML = '';
    }
  }

  function connectTrafficEvents() {
    if (!document.getElementById('traffic-sessions-list')) return;
    try {
      const es = new EventSource(`${API.traffic}/events`);
      es.onmessage = () => {
        loadTrafficPhiens(listPages.trafficPhiens);
        loadTrafficSessions(listPages.trafficSessions);
        loadTrafficCampaigns(listPages.trafficCampaigns);
        loadTrafficRanks(listPages.trafficRanks);
        loadTrafficCharts();
      };
    } catch (err) {
      console.warn('SSE not available', err);
    }
  }

  async function deleteTrafficCampaign(id) {
    if (!(await confirmDialog(`Xóa campaign #${id}?`))) return;
    try {
      await fetchJson(`${API.traffic}/campaigns/${id}`, { method: 'DELETE' });
      showToast(`Đã xóa campaign #${id}`, 'success');
      loadTrafficCampaigns(listPages.trafficCampaigns);
      loadTrafficPhiens(listPages.trafficPhiens);
      loadTrafficSessions(listPages.trafficSessions);
    } catch (err) {
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  }

  async function purgeTrafficAll() {
    if (!(await confirmDialog('Xóa TẤT CẢ traffic campaigns và sessions?'))) return;
    try {
      const data = await fetchJson(`${API.traffic}/campaigns/all`, { method: 'DELETE' });
      showToast(`Đã xóa ${data.deleted?.campaigns ?? 0} campaigns, ${data.deleted?.sessions ?? 0} sessions`, 'success');
      loadTrafficCampaigns(listPages.trafficCampaigns);
      loadTrafficPhiens(listPages.trafficPhiens);
      loadTrafficSessions(listPages.trafficSessions);
    } catch (err) {
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  }

  // ─── SEO Ranking ────────────────────────────────────────────────────────

  function initSeo() {
    document.getElementById('seo-campaign-form')?.addEventListener('submit', submitSeoCampaign);
    document.getElementById('btn-seo-refresh')?.addEventListener('click', () => loadSeoCampaigns(listPages.seoCampaigns));
    document.getElementById('btn-seo-sessions-refresh')?.addEventListener('click', () => loadSeoSessions(listPages.seoSessions));
    document.getElementById('btn-ranks-refresh')?.addEventListener('click', () => loadSeoRanks(listPages.seoRanks));
    document.getElementById('btn-seo-cancel-job')?.addEventListener('click', cancelSeoJob);

    loadSeoJobStatus();
    loadSeoCampaigns(1);
    loadSeoSessions(1);
    loadSeoRanks(1);
    setInterval(() => {
      loadSeoJobStatus();
      loadSeoSessions(listPages.seoSessions);
    }, 5000);

    if (window.location.hash === '#ranks') {
      document.getElementById('ranks')?.scrollIntoView({ behavior: 'smooth' });
    }
  }

  async function submitSeoCampaign(e) {
    e.preventDefault();
    const resultEl = document.getElementById('seo-form-result');
    const fd = new FormData();
    fd.append('name', document.getElementById('seo-name').value.trim());
    fd.append('website', document.getElementById('seo-website').value.trim());
    fd.append('keywords', document.getElementById('seo-keywords').value.trim());
    try {
      const res = await fetch(API.campaigns, { method: 'POST', body: fd });
      if (!res.ok) throw new Error(await parseError(res));
      const data = await res.json();
      showAlert(resultEl, `Đã tạo campaign #${data.id}`, 'success');
      e.target.reset();
      loadSeoCampaigns(listPages.seoCampaigns);
    } catch (err) {
      showAlert(resultEl, err.message, 'error');
    }
  }

  async function loadSeoJobStatus() {
    const el = document.getElementById('seo-job-status');
    if (!el) return;
    try {
      const data = await fetchJson(`${API.jobs}/status`);
      el.innerHTML = data.running
        ? `<span class="badge badge-running">Đang chạy</span> Job #${data.current_job_id}`
        : '<span class="badge badge-muted">Không có job đang chạy</span>';
    } catch {
      el.textContent = '—';
    }
  }

  async function loadSeoCampaigns(page = 1) {
    const el = document.getElementById('seo-campaigns-list');
    if (!el) return;
    listPages.seoCampaigns = page;
    const pageSize = getPageSize();
    try {
      const data = await fetchPaginated(API.campaigns, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có campaign SEO');
        renderPagination('seo-campaigns-pagination', data, loadSeoCampaigns);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>ID</th><th>Tên</th><th>Website</th><th>Keywords</th><th>Hành động</th></tr>
        ${items.map((c) => `<tr>
          <td>${c.id}</td><td>${c.name}</td><td>${c.website}</td>
          <td style="white-space:pre-wrap;font-size:0.8rem">${(c.keywords || '').replace(/\n/g, '<br>')}</td>
          <td class="actions-cell">
            <button type="button" class="btn btn-sm" onclick="App.startSeoJob(${c.id})">Chạy job</button>
            <button type="button" class="btn btn-sm btn-danger" onclick="App.deleteSeoCampaign(${c.id})">Xóa</button>
          </td>
        </tr>`).join('')}
      </table>`;
      renderPagination('seo-campaigns-pagination', data, loadSeoCampaigns);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function loadSeoSessions(page = 1) {
    const el = document.getElementById('seo-sessions-list');
    if (!el) return;
    listPages.seoSessions = page;
    const pageSize = getPageSize();
    try {
      const data = await fetchPaginated(`${API.history}/sessions`, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có session');
        renderPagination('seo-sessions-pagination', data, loadSeoSessions);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>ID</th><th>Keyword</th><th>Rank</th><th>Click</th><th>Status</th><th>Proxy</th><th>Thời gian</th><th></th></tr>
        ${items.map((s) => `<tr>
          <td>${s.id}</td><td>${s.keyword}</td><td>${s.rank ?? '—'}</td>
          <td>${s.clicked ? '✓' : '—'}</td><td>${badge(s.status)}</td>
          <td>${s.proxy_ip || '—'}</td>
          <td>${s.duration_seconds ? s.duration_seconds + 's' : '—'}</td>
          <td><a href="/seo/sessions/${s.id}">Chi tiết</a></td>
        </tr>`).join('')}
      </table>`;
      renderPagination('seo-sessions-pagination', data, loadSeoSessions);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  async function loadSeoRanks(page = 1) {
    const el = document.getElementById('seo-ranks-list');
    if (!el) return;
    listPages.seoRanks = page;
    const pageSize = getPageSize();
    try {
      const data = await fetchPaginated(`${API.history}/ranks`, page, pageSize);
      const items = data.items || [];
      if (!items.length) {
        el.innerHTML = renderEmpty('Chưa có snapshot rank');
        renderPagination('seo-ranks-pagination', data, loadSeoRanks);
        return;
      }
      el.innerHTML = `<table>
        <tr><th>Thời gian</th><th>Keyword</th><th>Website</th><th>Rank</th><th>Trang SERP</th><th>Proxy IP</th><th></th></tr>
        ${items.map((r) => `<tr>
          <td>${new Date(r.created_at).toLocaleString('vi-VN')}</td>
          <td>${r.keyword}</td><td>${r.website}</td>
          <td>${r.rank ?? '—'}</td><td>${r.serp_page ?? '—'}</td>
          <td>${r.proxy_ip || '—'}</td>
          <td><a href="/seo/sessions/${r.session_id}">Session</a></td>
        </tr>`).join('')}
      </table>`;
      renderPagination('seo-ranks-pagination', data, loadSeoRanks);
      renderSeoRankChart(items);
    } catch (err) {
      el.innerHTML = `<div class="alert alert-error">${err.message}</div>`;
    }
  }

  function renderSeoRankChart(items) {
    const el = document.getElementById('seo-rank-chart');
    if (!el || !items.length) {
      if (el) el.innerHTML = '';
      return;
    }
    const ranked = items.filter((r) => r.rank != null).slice(0, 10);
    if (!ranked.length) {
      el.innerHTML = '<p class="empty-state">Chưa có rank để vẽ biểu đồ</p>';
      return;
    }
    const maxRank = Math.max(...ranked.map((r) => r.rank), 10);
    el.innerHTML = ranked.map((r) => {
      const pct = Math.max(8, (1 - (r.rank - 1) / maxRank) * 100);
      return `<div class="chart-stat" style="flex:1;min-width:80px">
        <span class="chart-label">${(r.keyword || '').slice(0, 12)}</span>
        <div style="background:var(--accent);height:${pct}px;border-radius:4px;margin:6px 0"></div>
        <strong>#${r.rank}</strong>
      </div>`;
    }).join('');
  }

  async function startSeoJob(campaignId) {
    const useProxy = getUseProxy();
    const modeLabel = useProxy ? 'qua proxy VPSTTT' : 'IP trực tiếp (không proxy)';
    if (!(await confirmDialog(`Chạy job SEO?\nChế độ: ${modeLabel}\nChrome sẽ tự mở cho từng keyword.`))) return;
    try {
      const data = await fetchJson(`${API.jobs}/start/${campaignId}?use_proxy=${useProxy}`, { method: 'POST' });
      showToast(`Job #${data.job_id} đã bắt đầu`, 'success');
      loadSeoJobStatus();
      loadSeoSessions(listPages.seoSessions);
    } catch (err) {
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  }

  async function deleteSeoCampaign(id) {
    if (!(await confirmDialog(`Xóa campaign SEO #${id}?`))) return;
    try {
      await fetchJson(`${API.campaigns}/${id}/delete`, { method: 'POST' });
      showToast(`Đã xóa campaign #${id}`, 'success');
      loadSeoCampaigns(listPages.seoCampaigns);
    } catch (err) {
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  }

  async function cancelSeoJob() {
    try {
      const data = await fetchJson(`${API.jobs}/cancel`, { method: 'POST' });
      showToast(data.ok ? 'Đã gửi lệnh hủy job' : (data.message || 'Không có job'), data.ok ? 'info' : 'error');
      loadSeoJobStatus();
    } catch (err) {
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  }

  async function initSettings() {
    const form = document.getElementById('settings-traffic-form');
    if (!form) return;
    try {
      const data = await fetchJson('/api/settings');
      const tb = data.traffic_bot || {};
      document.getElementById('set-duration-min').value = tb.session_duration_min ?? 3;
      document.getElementById('set-duration-max').value = tb.session_duration_max ?? 4;
      document.getElementById('set-max-pages').value = tb.max_pages_search ?? 20;
      const concEl = document.getElementById('set-max-concurrent');
      if (concEl) concEl.value = tb.max_concurrent_browsers ?? 2;
    } catch (err) {
      showToast(err.message, 'error');
    }
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = {
        session_duration_min: parseInt(document.getElementById('set-duration-min').value, 10),
        session_duration_max: parseInt(document.getElementById('set-duration-max').value, 10),
        max_pages_search: parseInt(document.getElementById('set-max-pages').value, 10),
        max_concurrent_browsers: parseInt(document.getElementById('set-max-concurrent')?.value || '1', 10),
      };
      try {
        await fetchJson('/api/settings/traffic', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        showToast('Đã lưu settings — restart server để áp dụng đầy đủ', 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  return {
    initGlobalProxy,
    getUseProxy,
    initHome,
    initTraffic,
    initSeo,
    initSettings,
    startTrafficSession,
    stopTrafficQueue,
    deleteTrafficCampaign,
    showPhienDetail,
    startSeoJob,
    deleteSeoCampaign,
  };
})();

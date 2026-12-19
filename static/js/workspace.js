/* HLRA workspace: multiple simultaneous sessions with tab switching. */
(function () {
  const cfg = window.HLRA_WORKSPACE || { connections: [], openId: null };
  const tabsEl = document.getElementById('workspace-tabs');
  const panelsEl = document.getElementById('workspace-panels');
  const emptyEl = document.getElementById('workspace-empty');
  const tabsEmptyEl = document.getElementById('workspace-tabs-empty');
  const selectEl = document.getElementById('workspace-conn-select');
  const openBtn = document.getElementById('workspace-open-btn');
  if (!tabsEl || !panelsEl) return;

  const STORAGE_KEY = 'hlra.workspace.tabs';
  const connections = new Map((cfg.connections || []).map((c) => [String(c.id), c]));
  // tabs: [{id, connId, name, protocol, host, port}]
  let tabs = [];
  let activeId = null;
  let seq = 0;

  function uid() {
    seq += 1;
    return 's' + Date.now().toString(36) + seq.toString(36);
  }

  function connById(id) {
    return connections.get(String(id)) || null;
  }

  function save() {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ tabs, activeId }));
    } catch (_) { /* ignore */ }
  }

  function load() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const data = JSON.parse(raw);
      if (!data || !Array.isArray(data.tabs)) return null;
      // Keep only tabs whose connections still exist.
      const valid = data.tabs.filter((t) => t && connById(t.connId));
      return { tabs: valid, activeId: data.activeId };
    } catch (_) {
      return null;
    }
  }

  function protoLabel(proto) {
    return String(proto || '').toUpperCase();
  }

  function notifyFrame(tabId) {
    const panel = panelsEl.querySelector('[data-panel-id="' + CSS.escape(tabId) + '"]');
    const iframe = panel ? panel.querySelector('iframe') : null;
    if (!iframe || !iframe.contentWindow) return iframe;
    try {
      iframe.contentWindow.postMessage({ type: 'hlra:activate' }, window.location.origin);
    } catch (_) { /* ignore */ }
    return iframe;
  }

  function updateEmptyState() {
    const has = tabs.length > 0;
    if (emptyEl) emptyEl.style.display = has ? 'none' : '';
    if (tabsEmptyEl) tabsEmptyEl.style.display = has ? 'none' : '';
  }

  function renderTabs() {
    // Remove old tab buttons (keep empty placeholder).
    Array.from(tabsEl.querySelectorAll('.workspace-tab')).forEach((el) => el.remove());
    tabs.forEach((tab) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'workspace-tab' + (tab.id === activeId ? ' is-active' : '');
      btn.dataset.tabId = tab.id;
      btn.setAttribute('role', 'tab');
      btn.setAttribute('aria-selected', tab.id === activeId ? 'true' : 'false');
      btn.title = `${protoLabel(tab.protocol)} ${tab.name} (${tab.host}:${tab.port})`;

      const dot = document.createElement('span');
      dot.className = 'workspace-tab-dot proto-' + String(tab.protocol || 'ssh').toLowerCase();
      btn.appendChild(dot);

      const label = document.createElement('span');
      label.className = 'workspace-tab-label';
      label.textContent = tab.name;
      btn.appendChild(label);

      const meta = document.createElement('span');
      meta.className = 'workspace-tab-meta';
      meta.textContent = protoLabel(tab.protocol);
      btn.appendChild(meta);

      const close = document.createElement('span');
      close.className = 'workspace-tab-close';
      close.setAttribute('role', 'button');
      close.setAttribute('tabindex', '0');
      close.setAttribute('aria-label', 'Закрыть ' + tab.name);
      close.innerHTML = '<svg aria-hidden="true" focusable="false" width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M6 6l12 12M18 6 6 18" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>';
      close.addEventListener('click', (e) => {
        e.stopPropagation();
        closeTab(tab.id);
      });
      close.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          e.stopPropagation();
          closeTab(tab.id);
        }
      });
      btn.appendChild(close);

      btn.addEventListener('click', () => activateTab(tab.id));
      btn.addEventListener('auxclick', (e) => {
        if (e.button === 1) { e.preventDefault(); closeTab(tab.id); }
      });
      tabsEl.appendChild(btn);
    });
    updateEmptyState();
  }

  function renderPanels() {
    tabs.forEach((tab) => {
      let panel = panelsEl.querySelector('[data-panel-id="' + CSS.escape(tab.id) + '"]');
      if (!panel) {
        panel = document.createElement('div');
        panel.className = 'workspace-panel';
        panel.dataset.panelId = tab.id;
        panel.setAttribute('role', 'tabpanel');

        const iframe = document.createElement('iframe');
        iframe.className = 'workspace-frame';
        iframe.src = '/connect/' + encodeURIComponent(tab.connId) + '?embed=1';
        iframe.title = tab.name;
        iframe.loading = 'eager';
        iframe.allow = 'clipboard-read; clipboard-write; fullscreen';
        iframe.addEventListener('load', function () {
          if (tab.id === activeId) {
            try { iframe.focus(); } catch (_) { /* ignore */ }
            notifyFrame(tab.id);
          }
        });
        panel.appendChild(iframe);
        panelsEl.appendChild(panel);
      }
      panel.classList.toggle('is-active', tab.id === activeId);
    });
    // Remove panels for closed tabs.
    Array.from(panelsEl.querySelectorAll('.workspace-panel')).forEach((panel) => {
      if (!tabs.find((t) => t.id === panel.dataset.panelId)) panel.remove();
    });
  }

  function sync() {
    renderTabs();
    renderPanels();
    save();
  }

  function activateTab(tabId) {
    if (!tabs.find((t) => t.id === tabId)) return;
    activeId = tabId;
    sync();
    // Focus the iframe and ask it to repaint (noVNC can keep a stale frame
    // after the panel was hidden with display:none).
    const iframe = notifyFrame(tabId);
    if (iframe) {
      try { iframe.focus(); } catch (_) { /* ignore */ }
    }
  }

  function openConnection(connId) {
    const conn = connById(connId);
    if (!conn) return;
    const tab = {
      id: uid(),
      connId: String(conn.id),
      name: conn.name,
      protocol: conn.protocol,
      host: conn.host,
      port: conn.port,
    };
    tabs.push(tab);
    activeId = tab.id;
    sync();
    // Focus iframe after it mounts.
    requestAnimationFrame(() => {
      const iframe = notifyFrame(tab.id);
      if (iframe) {
        try { iframe.focus(); } catch (_) { /* ignore */ }
      }
    });
  }

  function closeTab(tabId) {
    const idx = tabs.findIndex((t) => t.id === tabId);
    if (idx === -1) return;
    const wasActive = activeId === tabId;
    tabs.splice(idx, 1);
    if (wasActive) {
      const next = tabs[idx] || tabs[idx - 1] || null;
      activeId = next ? next.id : null;
    }
    sync();
  }

  function openSelected() {
    if (!selectEl) return;
    const value = selectEl.value;
    if (!value) return;
    openConnection(value);
    selectEl.value = '';
    selectEl.dispatchEvent(new Event('change', { bubbles: true }));
  }

  if (openBtn) openBtn.addEventListener('click', openSelected);
  if (selectEl) {
    selectEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); openSelected(); }
    });
  }

  // Restore previous tabs, then open requested connection (if any).
  const restored = load();
  if (restored && restored.tabs.length) {
    tabs = restored.tabs;
    activeId = restored.tabs.find((t) => t.id === restored.activeId) ? restored.activeId : restored.tabs[0].id;
  }
  if (cfg.openId && connById(cfg.openId)) {
    openConnection(cfg.openId);
  } else {
    sync();
  }
})();

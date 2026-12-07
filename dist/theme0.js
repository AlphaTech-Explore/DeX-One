(() => {
  const canvasEl = document.getElementById('canvas');
  const qsEl = document.getElementById('quick-settings');
  const drawerEl = document.getElementById('app-drawer');
  const qsToggleBtn = document.getElementById('tb-qs-toggle');
  const drawerToggleBtn = document.getElementById('tb-drawer-toggle');
  const clockEl = document.getElementById('tb-clock');
  const searchInput = document.getElementById('drawer-search-input');
  const drawerGrid = document.getElementById('drawer-grid');
  const drawerBottom = document.getElementById('drawer-bottom-row');
  const tbDock = document.getElementById('tb-dock');

  let allApps = [];
  let activeCategory = 'All';

  function fitCanvas() {
    const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    canvasEl.style.transform = `scale(${scale})`;
  }
  window.addEventListener('resize', fitCanvas);
  fitCanvas();

  function updateClock() {
    const now = new Date();
    const time = now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    const date = now.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
    clockEl.textContent = `${time}  ${date}`;
  }
  updateClock();
  setInterval(updateClock, 15000);

  function toggleQS(force) {
    const next = typeof force === 'boolean' ? force : !qsEl.classList.contains('open');
    qsEl.classList.toggle('open', next);
    if (next) drawerEl.classList.remove('open');
  }

  function toggleDrawer(force) {
    const next = typeof force === 'boolean' ? force : !drawerEl.classList.contains('open');
    drawerEl.classList.toggle('open', next);
    if (next) {
      qsEl.classList.remove('open');
      setTimeout(() => searchInput && searchInput.focus(), 50);
    }
  }

  qsToggleBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    toggleQS();
  });

  drawerToggleBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    toggleDrawer();
  });

  document.querySelectorAll('.qs-pill, .qs-hero-pill').forEach((el) => {
    el.addEventListener('click', () => {
      if (el.id === 'qs-dark-theme') {
        document.body.classList.toggle('light-theme');
      }
      el.classList.toggle('active');
    });
  });

  document.querySelectorAll('.drawer-tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.drawer-tab').forEach((t) => t.classList.remove('active'));
      tab.classList.add('active');
      activeCategory = tab.dataset.cat || 'All';
      renderDrawer();
    });
  });

  if (searchInput) {
    searchInput.addEventListener('input', renderDrawer);
  }

  function renderDock() {
    const pinned = allApps.slice(0, 7);
    tbDock.innerHTML = '';
    pinned.forEach((app) => {
      const btn = document.createElement('div');
      btn.className = 'tb-icon';
      btn.title = app.name;
      btn.innerHTML = `<img src="/api/icon?pkg=${encodeURIComponent(app.pkg)}" alt="${app.name}">`;
      btn.addEventListener('click', () => launchApp(app));
      tbDock.appendChild(btn);
    });
  }

  function renderDrawer() {
    const q = (searchInput ? searchInput.value : '').trim().toLowerCase();
    const filtered = allApps.filter((a) => !q || a.name.toLowerCase().includes(q));
    const gridApps = filtered.slice(0, 36);
    drawerGrid.innerHTML = '';
    gridApps.forEach((app) => {
      const cell = document.createElement('div');
      cell.className = 'app-cell';
      cell.innerHTML = `
        <div class="app-squircle"><img src="/api/icon?pkg=${encodeURIComponent(app.pkg)}" alt="${app.name}"></div>
        <div class="app-label">${app.name}</div>
      `;
      cell.addEventListener('click', () => {
        toggleDrawer(false);
        launchApp(app);
      });
      drawerGrid.appendChild(cell);
    });

    drawerBottom.innerHTML = '';
    allApps.slice(0, 4).forEach((app) => {
      const cell = document.createElement('div');
      cell.className = 'app-cell';
      cell.innerHTML = `<div class="app-squircle"><img src="/api/icon?pkg=${encodeURIComponent(app.pkg)}" alt="${app.name}"></div>`;
      cell.addEventListener('click', () => {
        toggleDrawer(false);
        launchApp(app);
      });
      drawerBottom.appendChild(cell);
    });
  }

  async function loadApps() {
    try {
      const r = await fetch('/api/apps');
      if (r.ok) {
        const data = await r.json();
        allApps = Array.isArray(data.apps) ? data.apps : (Array.isArray(data) ? data : []);
      }
    } catch (_) {}
    renderDock();
    renderDrawer();
  }

  function launchApp(app) {
    const win = document.createElement('div');
    win.className = 'dex-win';
    win.innerHTML = `
      <div class="dex-win-bar">
        <span>${app.name}</span>
        <button class="dex-win-close">×</button>
      </div>
      <canvas width="960" height="566"></canvas>
    `;
    win.querySelector('.dex-win-close').addEventListener('click', () => {
      if (win._ws) win._ws.close();
      win.remove();
    });
    canvasEl.appendChild(win);

    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${location.host}/ws/vd?pkg=${encodeURIComponent(app.pkg)}&w=960&h=566`);
    win._ws = ws;
  }

  async function syncCompanion() {
    try {
      const r = await fetch('/api/companion_settings');
      if (!r.ok) return;
      const cs = await r.json();
      if (cs.theme === 'Theme_1') {
        location.replace('/Theme_1.html');
        return;
      }
      if (cs.accent) {
        document.documentElement.style.setProperty('--accent', cs.accent);
      }
      if (cs.dark_mode === false) {
        document.body.classList.add('light-theme');
      } else if (cs.dark_mode === true) {
        document.body.classList.remove('light-theme');
      }
    } catch (_) {}
  }

  loadApps();
  syncCompanion();
  setInterval(syncCompanion, 3000);
})();

/**
 * DeX One dynamic display density.
 *
 * The Python backend reads the host monitor's physical size from EDID (via
 * WMI) and returns an Android-style density bucket.  Pixel Desktop Mode uses
 * the same idea instead of a single hardcoded DPI for every 1080p monitor.
 */
(function () {
  const MIN_DPI = 120;
  const MAX_DPI = 320;
  const listeners = [];
  const state = { info: null, ready: false };

  const isHttp = location.protocol === 'http:' || location.protocol === 'https:';

  function clampDpi(value) {
    const n = Math.round(Number(value) || 190);
    return Math.max(MIN_DPI, Math.min(MAX_DPI, n));
  }

  function notify() {
    for (const fn of listeners.slice()) {
      try {
        fn(state.info);
      } catch (_) {}
    }
  }

  function apply(info) {
    if (!info || info.error) return null;
    state.info = info;
    state.ready = true;
    document.documentElement.dataset.displayDpi = String(info.effective_dpi || info.default_dpi || 190);
    notify();
    return info;
  }

  async function load() {
    if (!isHttp) return state.info;
    try {
      const response = await fetch('/api/display_info', { cache: 'no-store' });
      if (response.ok) apply(await response.json());
    } catch (_) {}
    return state.info;
  }

  async function setDpi(dpi) {
    if (!isHttp) return null;
    const isAuto = dpi === null || dpi === undefined || dpi === '' || String(dpi).toLowerCase() === 'auto';
    try {
      const response = await fetch('/api/display_info', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dpi: isAuto ? null : clampDpi(dpi) })
      });
      if (response.ok) return apply(await response.json());
    } catch (_) {}
    return null;
  }

  function effectiveDpi(fallback) {
    return state.info && state.info.effective_dpi
      ? clampDpi(state.info.effective_dpi)
      : clampDpi(fallback || 190);
  }

  /**
   * Density to request from scrcpy for a virtual display of rw x rh.
   *
   * A full-screen desktop stream follows the EDID-derived monitor density.
   * Small freeform / phone-shaped streams keep their phone-friendly density
   * so Android still picks handset layouts in narrow windows.
   */
  function calcDpi(rw, rh, options) {
    const opts = options || {};
    const base = effectiveDpi(opts.fallback || 190);
    if (rw >= 1600 && rh >= 900) return base;
    if (rw < rh) return clampDpi(Math.max(320, base));
    return clampDpi(Math.max(280, base));
  }

  function describe(info) {
    const data = info || state.info;
    if (!data) return 'Detecting monitor…';
    const parts = [];
    if (data.monitor) parts.push(data.monitor);
    if (data.width && data.height) parts.push(`${data.width}×${data.height}`);
    if (data.diagonal_inches) parts.push(`${data.diagonal_inches}″`);
    if (data.ppi) parts.push(`${Math.round(data.ppi)} PPI`);
    parts.push(data.source === 'edid' ? 'EDID' : 'estimated');
    return parts.join(' · ');
  }

  function onChange(fn) {
    if (typeof fn !== 'function') return () => {};
    listeners.push(fn);
    if (state.info) {
      try {
        fn(state.info);
      } catch (_) {}
    }
    return () => {
      const index = listeners.indexOf(fn);
      if (index >= 0) listeners.splice(index, 1);
    };
  }

  window.DeXDisplay = {
    MIN_DPI,
    MAX_DPI,
    load,
    setDpi,
    effectiveDpi,
    calcDpi,
    describe,
    onChange,
    clampDpi,
    get info() {
      return state.info;
    },
    get ready() {
      return state.ready;
    }
  };

  load();
  // Pick up monitor hot-plug / resolution changes while DeX One is running.
  setInterval(load, 60000);
})();

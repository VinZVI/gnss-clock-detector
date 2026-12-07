/**
 * Тонкий клиент Supabase PostgREST + клиентский расчёт скользящего MAD.
 * Работает напрямую из браузера на GitHub Pages (RLS SELECT only).
 */

(function (global) {
  function getConfig() {
    const cfg = global.GNSS_CONFIG || {};
    return {
      url: (cfg.supabaseUrl || "").replace(/\/+$/, ""),
      key: cfg.supabaseAnonKey || "",
    };
  }

  function isConfigured() {
    const { url, key } = getConfig();
    return Boolean(url && key);
  }

  async function sbSelect(table, queryParams = {}) {
    const { url, key } = getConfig();
    if (!url || !key) {
      throw new Error("Supabase не настроен в web/config.js (SUPABASE_URL / SUPABASE_ANON_KEY).");
    }
    const qs = new URLSearchParams(queryParams);
    const endpoint = `${url}/rest/v1/${table}?${qs.toString()}`;
    const resp = await fetch(endpoint, {
      headers: {
        apikey: key,
        Authorization: `Bearer ${key}`,
        Accept: "application/json",
      },
    });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`Supabase ${table} HTTP ${resp.status}: ${body.slice(0, 200)}`);
    }
    return resp.json();
  }

  function median(arr) {
    if (!arr.length) return 0;
    const s = Float64Array.from(arr).sort();
    const mid = Math.floor(s.length / 2);
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
  }

  /**
   * Скользящий MAD-детектор в браузере (эквивалентен detector.py).
   * points: [{ epoch: string, clock_bias: number }]
   */
  function detectOutliersJS(points, threshold = 3.0, windowSize = 15) {
    const n = points.length;
    if (!n) return [];
    const half = Math.max(1, Math.floor(windowSize / 2));
    const biases = points.map((p) => Number(p.clock_bias));

    return points.map((p, i) => {
      const start = Math.max(0, i - half);
      const end = Math.min(n, i + half + 1);
      const win = biases.slice(start, end);
      const med = median(win);
      const mad = median(win.map((v) => Math.abs(v - med))) || 1e-9;
      const score = Math.abs(biases[i] - med) / mad;
      return {
        epoch: p.epoch,
        clock_bias: biases[i],
        median: med,
        mad,
        score,
        is_outlier: n >= 3 && score > threshold,
      };
    });
  }

  function fmtSci(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toExponential(2);
  }

  function fmtNum(v, digits = 3) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toFixed(digits);
  }

  function fmtIso(iso) {
    if (!iso) return "—";
    return iso.replace("T", " ").slice(0, 19);
  }

  function hltBadge(code) {
    if (code === 0) return '<span class="badge ok">0 · Здоров</span>';
    if (code === 1) return '<span class="badge danger">1 · Не здоров</span>';
    if (code === 3) return '<span class="badge warn">3 · ТО</span>';
    if (code === null || code === undefined) return '<span class="badge muted">Нет данных</span>';
    return `<span class="badge warn">${code} · Прочее</span>`;
  }

  function isoDateOffset(daysBack) {
    const d = new Date(Date.now() - daysBack * 86400_000);
    return d.toISOString().slice(0, 10);
  }

  global.GNSS = {
    isConfigured,
    sbSelect,
    detectOutliersJS,
    fmtSci,
    fmtNum,
    fmtIso,
    hltBadge,
    isoDateOffset,
  };
})(window);

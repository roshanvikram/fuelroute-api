// Shared app helpers: API client, formatting, toasts, theme toggle, command palette.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const money = (n, digits = 2) =>
  "$" + Number(n).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const num = (n, d = 0) => Number(n).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: 0 });
export const hours = (h) => {
  const H = Math.floor(h);
  const M = Math.round((h - H) * 60);
  return H ? `${H} h ${String(M).padStart(2, "0")} m` : `${M} min`;
};
export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export const PRESETS = [
  ["New York, NY", "Los Angeles, CA"],
  ["Chicago, IL", "Miami, FL"],
  ["Seattle, WA", "Dallas, TX"],
  ["Austin, TX", "Houston, TX"],
  ["Boston, MA", "Washington, DC"],
  ["Denver, CO", "Salt Lake City, UT"],
];

function csrfToken() {
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

/** Call the public API. Resolves to {ok, status, body}; body is the error envelope on failure. */
export async function api(path, { method = "GET", data, signal } = {}) {
  const init = { method, signal, headers: { Accept: "application/json" }, credentials: "same-origin" };
  if (method !== "GET" && method !== "HEAD") init.headers["X-CSRFToken"] = csrfToken();
  if (data !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(data);
  }
  try {
    const resp = await fetch(path, init);
    const body = await resp.json().catch(() => ({ error: { code: "bad_response", message: `Server error (${resp.status}).` } }));
    return { ok: resp.ok, status: resp.status, body };
  } catch (err) {
    if (err.name === "AbortError") throw err;
    return { ok: false, status: 0, body: { error: { code: "network", message: "Could not reach the server. Check your connection." } } };
  }
}

/** Price -> color on a green (cheap) -> amber -> red (expensive) scale. */
export function priceColor(price, lo, hi) {
  const t = hi > lo ? Math.min(1, Math.max(0, (price - lo) / (hi - lo))) : 0.5;
  const stops = [[52, 211, 153], [251, 191, 36], [248, 113, 113]];
  const [a, b, u] = t < 0.5 ? [stops[0], stops[1], t * 2] : [stops[1], stops[2], (t - 0.5) * 2];
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * u)).join(",")})`;
}

// ---- toasts ---------------------------------------------------------------------------
export function toast(title, message = "", kind = "info", ms = 5000) {
  const box = $("#toasts");
  if (!box) return;
  const el = document.createElement("div");
  el.className = `toast glass ${kind}`;
  el.innerHTML = `<b>${esc(title)}</b>${message ? `<span class="muted">${esc(message)}</span>` : ""}`;
  box.append(el);
  setTimeout(() => {
    el.classList.add("out");
    el.addEventListener("animationend", () => el.remove(), { once: true });
    setTimeout(() => el.remove(), 600);
  }, ms);
}

// ---- theme ------------------------------------------------------------------------------
export const theme = () => document.documentElement.dataset.theme || "light";
function initTheme() {
  $("#theme-btn")?.addEventListener("click", () => {
    const next = theme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("fr-theme", next); } catch (e) { /* private mode */ }
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", next === "dark" ? "#070417" : "#f6f3ff");
    window.dispatchEvent(new CustomEvent("themechange", { detail: next }));
  });
}

// ---- command palette (Ctrl/⌘ + K) ------------------------------------------------------
function initPalette() {
  const root = $("#palette");
  const input = $("#palette-input");
  const list = $("#palette-list");
  if (!root) return;
  const items = [
    ...PRESETS.map(([s, f]) => ({ group: "Route", label: `${s} → ${f}`, href: `/app/plan/?start=${encodeURIComponent(s)}&finish=${encodeURIComponent(f)}` })),
    { group: "Page", label: "Dashboard", href: "/app/" },
    { group: "Page", label: "Route planner", href: "/app/plan/" },
    { group: "Page", label: "Live trip", href: "/app/plan/?tab=live" },
    { group: "Page", label: "Trips & history", href: "/app/trips/" },
    { group: "Page", label: "Station explorer", href: "/app/stations/" },
    { group: "Page", label: "Price insights", href: "/app/insights/" },
    { group: "Page", label: "Fleet", href: "/app/fleet/" },
    { group: "Page", label: "Calculators", href: "/app/tools/" },
    { group: "Page", label: "Developers", href: "/app/developers/" },
    { group: "Page", label: "Settings", href: "/app/settings/" },
    { group: "Page", label: "About the algorithm", href: "/about/" },
    { group: "Page", label: "API docs (Swagger)", href: "/api/docs/" },
    { group: "Action", label: "Toggle light / dark theme", run: () => $("#theme-btn").click() },
  ];
  let shown = items;
  let sel = 0;
  const render = () => {
    list.innerHTML = shown
      .map((it, i) => `<li role="option" id="pal-${i}" aria-selected="${i === sel}" data-i="${i}"><span>${esc(it.label)}</span><span class="grp">${it.group}</span></li>`)
      .join("") || `<li aria-disabled="true">No matches</li>`;
    input.setAttribute("aria-activedescendant", shown.length ? `pal-${sel}` : "");
    list.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  };
  const open = () => { root.classList.add("open"); input.value = ""; shown = items; sel = 0; render(); input.focus(); };
  const close = () => root.classList.remove("open");
  const go = (it) => {
    if (!it) return;
    close();
    if (it.run) it.run();
    else if (location.pathname === "/app/plan/" && it.href.startsWith("/app/plan/?start")) {
      history.pushState(null, "", it.href);
      window.dispatchEvent(new Event("fr:route-from-url"));
    } else location.href = it.href;
  };
  $("#palette-btn")?.addEventListener("click", open);
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); root.classList.contains("open") ? close() : open(); }
    else if (e.key === "Escape" && root.classList.contains("open")) close();
  });
  root.addEventListener("click", (e) => { if (e.target === root) close(); });
  input.addEventListener("input", () => {
    const q = input.value.toLowerCase();
    shown = items.filter((it) => it.label.toLowerCase().includes(q));
    sel = 0;
    render();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(sel + 1, shown.length - 1); render(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(sel - 1, 0); render(); }
    else if (e.key === "Enter") { e.preventDefault(); go(shown[sel]); }
  });
  list.addEventListener("click", (e) => { const li = e.target.closest("li[data-i]"); if (li) go(shown[Number(li.dataset.i)]); });
}

/**
 * Basemap matching the current theme: Esri Dark/Light Gray Canvas (free, keyless; CARTO's
 * basemaps now require an API key): a base layer plus a label layer.
 */
export const MAP_STYLES = { auto: "Auto (theme)", streets: "Streets", satellite: "Satellite" };
export const mapStyle = () => { try { return localStorage.getItem("fr-map-style") || "auto"; } catch (e) { return "auto"; } };

export function baseTiles(L) {
  const style = mapStyle();
  const esri = (svc) => `https://server.arcgisonline.com/ArcGIS/rest/services/${svc}/MapServer/tile/{z}/{y}/{x}`;
  if (style === "streets" || style === "satellite") {
    const attribution = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a>, Maxar, Earthstar Geographics, HERE, Garmin, &copy; OpenStreetMap contributors';
    const layers = [L.tileLayer(esri(style === "streets" ? "World_Street_Map" : "World_Imagery"), { maxZoom: 18, attribution })];
    if (style === "satellite") layers.push(L.tileLayer(esri("Reference/World_Boundaries_and_Places"), { maxZoom: 18 }));
    return L.layerGroup(layers);
  }
  const tone = theme() === "dark" ? "Dark" : "Light";
  const url = (kind) => `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_${tone}_Gray_${kind}/MapServer/tile/{z}/{y}/{x}`;
  const attribution = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a>, HERE, Garmin, &copy; OpenStreetMap contributors';
  return L.layerGroup([
    L.tileLayer(url("Base"), { maxZoom: 16, attribution }),
    L.tileLayer(url("Reference"), { maxZoom: 16, opacity: 0.85 }),
  ]);
}

initTheme();
initPalette();

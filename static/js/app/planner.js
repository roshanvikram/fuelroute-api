// Route planner page: hero stats, autocomplete, form -> /api/v1/route/, map + results rendering.
import { $, $$, api, esc, money, num, hours, priceColor, toast, baseTiles, PRESETS, reducedMotion } from "./common.js";
import { countUp, splitReveal, reveal } from "../fx/motion.js";
import { drawRoute, pinIcon, animateTruck } from "../fx/map-fx.js";
import { store, emit } from "./state.js";

const L = window.L;
const form = $("#form");
const results = $("#results");
const sidebar = $("#sidebar");
const FIELDS = ["start", "finish", "mpg", "max_range_miles", "corridor_miles", "stop_penalty", "start_fuel_fraction", "include_detour"];
const DEFAULTS = { mpg: "10", max_range_miles: "500", corridor_miles: "10", stop_penalty: "10", start_fuel_fraction: "0", include_detour: "false" };

let lastPlan = null;
let inflight = null;
let cancelTruck = () => {};
const stopMarkers = [];

// ---------------------------------------------------------------- hero
splitReveal($("#hero-title"));
api("/api/v1/stats/").then(({ ok, body }) => {
  if (!ok) return;
  countUp($("#stat-stations"), body.stations);
  countUp($("#stat-states"), body.states);
  countUp($("#stat-avg"), body.avg_price, (v) => money(v, 2));
});

// ---------------------------------------------------------------- map
const map = L.map("map", { zoomControl: false, zoomSnap: 0.25, minZoom: 3 })
  .setView([38.5, -96], 4);
let tiles = baseTiles(L).addTo(map);
window.addEventListener("themechange", () => { map.removeLayer(tiles); tiles = baseTiles(L).addTo(map); });
L.control.zoom({ position: "topright" }).addTo(map);
const layer = L.layerGroup().addTo(map);
store.map = map;
store.layer = layer;

const FitControl = L.Control.extend({
  options: { position: "topright" },
  onAdd() {
    const box = L.DomUtil.create("div", "map-ctl");
    box.innerHTML = `<button type="button" title="Fit route" aria-label="Fit the whole route in view">⤢</button>`;
    L.DomEvent.disableClickPropagation(box);
    box.firstChild.addEventListener("click", fitRoute);
    return box;
  },
});
new FitControl().addTo(map);

/** Padding so the route is not hidden behind the floating sidebar / bottom sheet. */
function fitPadding() {
  const mobile = innerWidth <= 720;
  const r = sidebar.getBoundingClientRect();
  return mobile
    ? { paddingTopLeft: [28, 120], paddingBottomRight: [28, innerHeight - r.top + 28] }
    : { paddingTopLeft: [r.right + 32, 110], paddingBottomRight: [80, 40] };
}
let routeBounds = null;
function fitRoute() {
  if (routeBounds) map.fitBounds(routeBounds, { ...fitPadding(), animate: !reducedMotion() });
}

// ---------------------------------------------------------------- form helpers
function readForm() {
  const fd = new FormData(form);
  const params = {};
  for (const f of FIELDS) {
    if (f === "include_detour") params[f] = $("#include_detour").checked ? "true" : "false";
    else params[f] = String(fd.get(f) ?? "").trim();
  }
  return params;
}
function writeForm(params) {
  for (const f of FIELDS) {
    const v = params[f] ?? DEFAULTS[f];
    if (v === undefined) continue;
    if (f === "include_detour") $("#include_detour").checked = v === "true";
    else if (f === "start_fuel_fraction") {
      const radio = $$('input[name="start_fuel_fraction"]').find((r) => Number(r.value) === Number(v));
      if (radio) radio.checked = true;
    } else $("#" + f).value = v;
  }
  if (FIELDS.slice(2).some((f) => params[f] !== undefined && params[f] !== DEFAULTS[f])) $("details.adv").open = true;
}
/** Shareable URL: only non-default values are written. */
function shareUrl(params) {
  const q = new URLSearchParams();
  for (const f of FIELDS) if (params[f] && params[f] !== DEFAULTS[f]) q.set(f, params[f]);
  return `${location.origin}/app/plan/?${q}`;
}

// ---------------------------------------------------------------- autocomplete
function autocomplete(input) {
  const list = $("#" + input.getAttribute("aria-controls"));
  let items = [];
  let sel = -1;
  let timer = 0;
  let ctrl = null;
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); sel = -1; };
  const render = () => {
    if (!items.length) return close();
    list.innerHTML = items
      .map((p, i) => `<li role="option" id="${list.id}-${i}" data-i="${i}" aria-selected="${i === sel}"><span>${esc(p.label)}</span><span class="pop">${p.population ? num(p.population) : ""}</span></li>`)
      .join("");
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `${list.id}-${sel}`);
  };
  const pick = (i) => { if (items[i]) { input.value = items[i].label; close(); } };
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2 || /^-?\d/.test(q)) { items = []; return close(); }
    timer = setTimeout(async () => {
      ctrl?.abort();
      ctrl = new AbortController();
      try {
        const { ok, body } = await api(`/api/v1/places/?q=${encodeURIComponent(q)}`, { signal: ctrl.signal });
        items = ok ? body : [];
        sel = -1;
        render();
      } catch (e) { /* aborted */ }
    }, 120);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown") { e.preventDefault(); sel = (sel + 1) % items.length; render(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = (sel - 1 + items.length) % items.length; render(); }
    else if (e.key === "Enter" && sel >= 0) { e.preventDefault(); pick(sel); }
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
  list.addEventListener("mousedown", (e) => { const li = e.target.closest("li[data-i]"); if (li) { e.preventDefault(); pick(Number(li.dataset.i)); } });
}
autocomplete($("#start"));
autocomplete($("#finish"));

$("#swap").addEventListener("click", () => { const a = $("#start"); const b = $("#finish"); [a.value, b.value] = [b.value, a.value]; });

$("#chips").innerHTML = PRESETS.map(([s, f], i) => `<button type="button" class="chip" data-i="${i}">${esc(s.split(",")[0])} → ${esc(f.split(",")[0])}</button>`).join("");
$("#chips").addEventListener("click", (e) => {
  const b = e.target.closest(".chip");
  if (!b) return;
  const [s, f] = PRESETS[Number(b.dataset.i)];
  $("#start").value = s;
  $("#finish").value = f;
  form.requestSubmit();
});

// ---------------------------------------------------------------- loading state
const STAGES = ["Resolving locations…", "Fetching the route (1 API call)…", "Scanning stations along the corridor…", "Optimizing fuel stops…"];
function showLoading() {
  $("#go").disabled = true;
  $("#go-label").textContent = "Planning…";
  results.innerHTML = `
    <div class="gauge-row"><svg class="gauge" viewBox="0 0 44 26" aria-hidden="true"><path d="M4 24a18 18 0 0 1 36 0" fill="none" stroke="var(--glass-border-hi)" stroke-width="3" stroke-linecap="round"/><path d="M4 24a18 18 0 0 1 36 0" fill="none" stroke="url(#gg)" stroke-width="3" stroke-linecap="round" stroke-dasharray="57" stroke-dashoffset="20"/><defs><linearGradient id="gg"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#f59e0b"/></linearGradient></defs><line class="needle" x1="22" y1="24" x2="22" y2="9" stroke="var(--ink)" stroke-width="2" stroke-linecap="round"/></svg><span id="stage">${STAGES[0]}</span></div>
    <div class="skeleton" aria-hidden="true"><div class="sk tall"></div><div class="cards"><div class="sk"></div><div class="sk"></div></div><div class="sk"></div><div class="sk"></div></div>`;
  let i = 0;
  const t = setInterval(() => { i = Math.min(i + 1, STAGES.length - 1); const s = $("#stage"); if (s) s.textContent = STAGES[i]; else clearInterval(t); }, 650);
  return () => { clearInterval(t); $("#go").disabled = false; $("#go-label").textContent = "Plan route"; };
}

// ---------------------------------------------------------------- submit
async function plan(params, { pushUrl = true } = {}) {
  if (!params.start || !params.finish) {
    toast("Missing location", "Enter both a start and a finish.", "error");
    (params.start ? $("#finish") : $("#start")).focus();
    return;
  }
  if (pushUrl) history.replaceState(null, "", shareUrl(params).replace(location.origin, ""));
  inflight?.abort();
  inflight = new AbortController();
  const done = showLoading();
  const data = { ...params, include_detour: params.include_detour === "true" };
  for (const k of ["mpg", "max_range_miles", "corridor_miles", "stop_penalty", "start_fuel_fraction"]) data[k] = Number(data[k]);
  let res;
  try {
    res = await api("/api/v1/route/", { method: "POST", data, signal: inflight.signal });
  } catch (e) {
    return; // superseded by a newer request
  } finally {
    done();
  }
  if (res.ok) renderPlan(res.body, params);
  else renderError(res.body.error || {}, res.status);
}
form.addEventListener("submit", (e) => { e.preventDefault(); plan(readForm()); });

// ---------------------------------------------------------------- render: success
function renderPlan(plan, params) {
  lastPlan = { plan, params };
  const s = plan.summary;
  const stops = plan.fuel_stops;
  const total = plan.route.distance_miles;
  const prices = stops.map((x) => x.price_per_gallon);
  const lo = Math.min(...prices);
  const hi = Math.max(...prices);
  const cheapest = stops.length ? stops.reduce((a, b) => (b.price_per_gallon < a.price_per_gallon ? b : a)) : null;
  const m = plan.meta;
  const routeMs = m.timings_ms.route ?? 0;

  results.innerHTML = `
    <div class="cards">
      <div class="card glass hero-card spot" data-reveal>
        <div class="k">Total fuel cost</div>
        <div class="v grad-text" id="c-cost">${money(s.total_fuel_cost)}</div>
        <div class="k" style="margin-top:6px">${s.savings_vs_naive > 0 ? `<span class="save">Saves ${money(s.savings_vs_naive)}</span> vs. filling up whenever low (${money(s.naive_cost_comparison)})` : "Matches a fill-when-low strategy"}</div>
      </div>
      <div class="card glass spot" data-reveal><div class="k">Distance</div><div class="v" id="c-dist">${num(total, 1)}</div><div class="k">miles · ${hours(plan.route.duration_hours)}</div></div>
      <div class="card glass spot" data-reveal><div class="k">Fuel stops</div><div class="v" id="c-stops">${s.number_of_stops}</div><div class="k">${num(s.total_gallons, 1)} gal bought</div></div>
      <div class="card glass spot" data-reveal><div class="k">Avg price paid</div><div class="v">${money(s.average_price_paid, 3)}</div><div class="k">per gallon</div></div>
      <div class="card glass spot" data-reveal><div class="k">Tank</div><div class="v">${num(s.tank_capacity_gallons)}</div><div class="k">gal · ${num(s.mpg, 1)} mpg</div></div>
    </div>
    ${s.pure_fuel_optimum_stops > s.number_of_stops ? `<p class="hint">The absolute cheapest fuel (${money(s.pure_fuel_optimum_cost)}) needs ${s.pure_fuel_optimum_stops} stops; at ${money(s.stop_penalty, 0)} per stop, ${s.number_of_stops} stops is better overall.</p>` : ""}
    <div class="perf" aria-label="Performance">
      <span>⚡ ${num(m.compute_ms, 0)} ms compute</span>
      <span class="${m.cache_hit ? "hit" : ""}">${m.cache_hit ? "route cache hit" : `routing ${num(routeMs, 0)} ms`}</span>
      <span>${m.routing_api_calls} routing call${m.routing_api_calls === 1 ? "" : "s"}</span>
      <span>${m.candidate_stations} stations scanned</span>
    </div>

    <div class="section-title">Fuel level <small>gallons in the tank along the route</small></div>
    <div class="chart-wrap glass" id="chart"></div>

    <div class="section-title">Stops <small>tap a stop to see it on the map</small></div>
    <ol class="timeline" id="timeline">
      <li class="tl-item" data-k="start"><span class="tl-num" style="background:var(--cyan)">A</span><div><div class="tl-name">${esc(plan.route.start.label)}</div><div class="tl-meta">Start · ${s.start_fuel_gallons ? `${num(s.start_fuel_gallons, 1)} gal in tank` : "empty tank"}</div></div><div></div></li>
      ${stops.map((x, i) => {
        const prev = i ? stops[i - 1].mile_marker : 0;
        return `<li class="tl-leg">↓ ${num(x.mile_marker - prev, 1)} mi</li>
        <li class="tl-item" data-k="${i}" tabindex="0">
          <span class="tl-num" style="background:${priceColor(x.price_per_gallon, lo, hi)}">${x.order}</span>
          <div><div class="tl-name">${esc(x.name)}${x === cheapest && stops.length > 1 ? '<span class="badge-best">Best price</span>' : ""}</div>
          <div class="tl-meta">${esc(x.city)}, ${esc(x.state)} · mile ${num(x.mile_marker, 0)}${x.detour_miles >= 0.5 ? ` · ${num(x.detour_miles, 1)} mi off route` : ""}</div></div>
          <div class="tl-cost"><b>${money(x.cost)}</b><div class="tl-meta">${num(x.gallons_purchased, 1)} gal @ ${money(x.price_per_gallon, 3)}</div></div>
        </li>`;
      }).join("")}
      <li class="tl-leg">↓ ${num(total - (stops.at(-1)?.mile_marker ?? 0), 1)} mi</li>
      <li class="tl-item" data-k="finish"><span class="tl-num" style="background:var(--amber)">B</span><div><div class="tl-name">${esc(plan.route.finish.label)}</div><div class="tl-meta">Arrive with ${num(s.fuel_at_destination_gallons, 1)} gal</div></div><div></div></li>
    </ol>

    <div class="actions" id="actions">
      <button class="btn btn-sm" type="button" id="copy-link">Copy link</button>
      <button class="btn btn-sm" type="button" id="dl-json">Download JSON</button>
      <a class="btn btn-sm" href="${esc(plan.map_url)}" target="_blank" rel="noopener">Printable map</a>
    </div>
    <p class="hint">Provider: ${esc(m.provider)} · prices from the supplied CSV · ${m.geocoding_api_calls} external geocoding calls</p>`;

  reveal(results);
  countUp($("#c-cost"), s.total_fuel_cost, (v) => money(v));
  countUp($("#c-dist"), total, (v) => num(v, 1));
  renderChart($("#chart"), plan);
  drawPlanOnMap(plan, lo, hi, cheapest);
  sidebar.classList.add("active");
  setTimeout(() => sidebar.classList.remove("active"), 2600);

  $("#copy-link").addEventListener("click", async () => {
    const url = shareUrl(params);
    try { await navigator.clipboard.writeText(url); toast("Link copied", "Anyone with it sees this plan.", "success", 2500); }
    catch (e) { prompt("Copy this link:", url); }
  });
  $("#dl-json").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(plan, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    const slug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    a.href = URL.createObjectURL(blob);
    a.download = `fuelroute-${slug(plan.route.start.label)}-to-${slug(plan.route.finish.label)}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  $("#timeline").addEventListener("click", focusStop);
  $("#timeline").addEventListener("keydown", (e) => { if (e.key === "Enter") focusStop(e); });
  if (innerWidth <= 720) setSheet(innerHeight * 0.5);
  store.plan = plan;
  store.params = params;
  emit("plan", { plan, params });
  $("#sidebar-scroll").scrollTo({ top: results.offsetTop - 12, behavior: reducedMotion() ? "auto" : "smooth" });
}

function focusStop(e) {
  const li = e.target.closest(".tl-item");
  if (!li) return;
  $$(".tl-item").forEach((x) => x.classList.toggle("active", x === li));
  const mk = stopMarkers.find((x) => x.k === li.dataset.k);
  if (!mk) return;
  map.setView(mk.marker.getLatLng(), Math.max(map.getZoom(), 10), { animate: !reducedMotion() });
  mk.marker.openPopup();
  if (innerWidth <= 720) setSheet(innerHeight * 0.3);
}

/** Fuel-level sawtooth: linear burn between stops, vertical jump at each fill. */
function renderChart(el, plan) {
  const s = plan.summary;
  const total = plan.route.distance_miles;
  const cap = s.tank_capacity_gallons;
  const pts = [[0, s.start_fuel_gallons]];
  for (const x of plan.fuel_stops) {
    pts.push([x.mile_marker, x.fuel_on_arrival_gallons]);
    pts.push([x.mile_marker, x.fuel_on_arrival_gallons + x.gallons_purchased]);
  }
  pts.push([total, s.fuel_at_destination_gallons]);
  const W = 360, H = 150, P = { l: 30, r: 8, t: 10, b: 22 };
  const X = (mi) => P.l + (mi / total) * (W - P.l - P.r);
  const Y = (g) => P.t + (1 - g / cap) * (H - P.t - P.b);
  const d = pts.map(([a, b], i) => `${i ? "L" : "M"}${X(a).toFixed(1)},${Y(b).toFixed(1)}`).join("");
  const area = `${d}L${X(total).toFixed(1)},${Y(0)}L${X(0)},${Y(0)}Z`;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * total));
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Fuel level along the route: starts at ${num(s.start_fuel_gallons, 1)} gallons, ${plan.fuel_stops.length} refuels, never below zero">
    <defs><linearGradient id="fuelfill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#ec4899" stop-opacity=".35"/><stop offset="1" stop-color="#fbbf24" stop-opacity="0"/></linearGradient><linearGradient id="fuelline" x1="0" x2="1"><stop offset="0" stop-color="#fbbf24"/><stop offset=".5" stop-color="#f97316"/><stop offset="1" stop-color="#ec4899"/></linearGradient></defs>
    ${[0.5].map((f) => `<line class="chart-grid" x1="${P.l}" x2="${W - P.r}" y1="${Y(cap * f)}" y2="${Y(cap * f)}"/>`).join("")}
    <line class="chart-cap" x1="${P.l}" x2="${W - P.r}" y1="${Y(cap)}" y2="${Y(cap)}"/>
    <line class="chart-zero" x1="${P.l}" x2="${W - P.r}" y1="${Y(0)}" y2="${Y(0)}"/>
    <text x="${P.l - 4}" y="${Y(cap) + 3}" text-anchor="end">${cap}</text>
    <text x="${P.l - 4}" y="${Y(0) + 3}" text-anchor="end">0</text>
    ${ticks.map((t) => `<text x="${X(t)}" y="${H - 6}" text-anchor="middle">${num(t)}</text>`).join("")}
    <path d="${area}" fill="url(#fuelfill)"/>
    <path class="chart-line" id="chart-line" d="${d}"/>
    ${plan.fuel_stops.map((x) => `<circle class="chart-dot" r="3" cx="${X(x.mile_marker)}" cy="${Y(x.fuel_on_arrival_gallons + x.gallons_purchased)}"><title>Stop ${x.order}: +${num(x.gallons_purchased, 1)} gal at mile ${num(x.mile_marker)}</title></circle>`).join("")}
  </svg>`;
  const line = $("#chart-line", el);
  if (!reducedMotion() && line.getTotalLength) {
    const len = line.getTotalLength();
    line.animate([{ strokeDasharray: `${len}`, strokeDashoffset: len }, { strokeDasharray: `${len}`, strokeDashoffset: 0 }], { duration: 1400, easing: "cubic-bezier(.65,0,.35,1)" });
  }
}

function clearMap() {
  cancelTruck();
  layer.clearLayers();
  stopMarkers.length = 0;
}

function drawPlanOnMap(plan, lo, hi, cheapest) {
  clearMap();
  const latlngs = plan.route.geojson.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
  routeBounds = L.latLngBounds(latlngs);
  map.fitBounds(routeBounds, { ...fitPadding(), animate: false });
  drawRoute(L, layer, latlngs);
  const { start, finish } = plan.route;
  const a = L.marker([start.lat, start.lon], { icon: pinIcon(L, "A", { cls: "end", title: "Start" }), keyboard: false })
    .bindPopup(`<b>Start</b><br>${esc(start.label)}`).addTo(layer);
  const b = L.marker([finish.lat, finish.lon], { icon: pinIcon(L, "B", { cls: "end b", delay: 1.2, title: "Finish" }), keyboard: false })
    .bindPopup(`<b>Finish</b><br>${esc(finish.label)}`).addTo(layer);
  stopMarkers.push({ k: "start", marker: a }, { k: "finish", marker: b });
  const n = plan.fuel_stops.length;
  plan.fuel_stops.forEach((x, i) => {
    const color = priceColor(x.price_per_gallon, lo, hi);
    const marker = L.marker([x.lat, x.lon], {
      icon: pinIcon(L, x.order, { color, delay: 0.3 + (i / Math.max(n, 1)) * 1.2, best: x === cheapest && n > 1, title: `Stop ${x.order}, ${x.name}` }),
      zIndexOffset: 1000 - i,
    }).bindPopup(`<b>${x.order}. ${esc(x.name)}</b><br>${esc(x.address)}<br>${esc(x.city)}, ${esc(x.state)}<br>
      <span style="color:${color}">●</span> ${money(x.price_per_gallon, 3)}/gal · ${num(x.gallons_purchased, 1)} gal = <b>${money(x.cost)}</b><br>
      <span class="muted">mile ${num(x.mile_marker, 1)} · ${num(x.detour_miles, 1)} mi off route</span>`).addTo(layer);
    stopMarkers.push({ k: String(i), marker });
  });
  const total = plan.route.distance_miles;
  cancelTruck = animateTruck(L, layer, latlngs, plan.fuel_stops.map((x) => x.mile_marker / total));
}

// ---------------------------------------------------------------- render: errors
const FRIENDLY = {
  outside_usa: "That location isn't in the USA",
  location_not_found: "We couldn't find that place",
  infeasible_route: "No fuel within range on part of this route",
  routing_unavailable: "The routing service is busy",
  route_not_found: "No drivable route between those points",
  validation_error: "Check the form",
  throttled: "Slow down a little",
  network: "You're offline",
};
function renderError(err, status) {
  lastPlan = null;
  store.plan = null;
  emit("clear");
  clearMap();
  const d = err.details || {};
  const fieldMsgs = err.code === "validation_error" && typeof d === "object"
    ? Object.entries(d).map(([k, v]) => `${k.replace(/_/g, " ")}: ${[].concat(v).join(" ")}`) : [];
  results.innerHTML = `<div class="alert" role="alert"><span aria-hidden="true">⚠</span><div>
    <b>${esc(FRIENDLY[err.code] || `Request failed (${status})`)}</b>${esc(err.message || "")}
    ${fieldMsgs.length ? `<small>${fieldMsgs.map(esc).join("<br>")}</small>` : ""}
    ${d.hint ? `<small>${esc(d.hint)}</small>` : ""}</div></div>`;
  if (d.gap_start && d.gap_end) {
    const p = [d.gap_start.lat, d.gap_start.lon];
    const q = [d.gap_end.lat, d.gap_end.lon];
    routeBounds = L.latLngBounds([p, q]).pad(1.5);
    map.fitBounds(routeBounds, { ...fitPadding(), animate: false });
    const gap = L.polyline([p, q], { color: "#f87171", weight: 5, dashArray: "8 8" }).addTo(layer);
    L.marker(p, { icon: pinIcon(L, "!", { cls: "warn", title: "Gap start" }) }).addTo(layer);
    L.marker(q, { icon: pinIcon(L, "!", { cls: "warn", title: "Gap end" }) }).addTo(layer);
    gap.bindPopup(`<b>No fuel for ${num(d.gap_miles, 1)} miles</b><br>mile ${num(d.gap_start_mile)} → ${num(d.gap_end_mile)}`, { autoPan: false }).openPopup();
  }
  if (innerWidth <= 720) setSheet(innerHeight * 0.45);
}

// ---------------------------------------------------------------- mobile bottom sheet
function setSheet(px) {
  const max = innerHeight - 88;
  sidebar.style.setProperty("--sheet-h", `${Math.max(120, Math.min(max, px))}px`);
}
(() => {
  const handle = $("#sheet-handle");
  let y0 = 0, h0 = 0, moved = false;
  handle.addEventListener("pointerdown", (e) => {
    y0 = e.clientY; h0 = sidebar.getBoundingClientRect().height; moved = false;
    handle.setPointerCapture(e.pointerId);
    sidebar.classList.add("dragging");
  });
  handle.addEventListener("pointermove", (e) => {
    if (!handle.hasPointerCapture(e.pointerId)) return;
    if (Math.abs(e.clientY - y0) > 4) moved = true;
    setSheet(h0 + (y0 - e.clientY));
  });
  handle.addEventListener("pointerup", (e) => {
    sidebar.classList.remove("dragging");
    handle.releasePointerCapture(e.pointerId);
    const h = sidebar.getBoundingClientRect().height;
    // snap to peek / half / full; a tap toggles between peek and half
    const snaps = [innerHeight * 0.22, innerHeight * 0.55, innerHeight - 88];
    if (!moved) setSheet(h < innerHeight * 0.4 ? snaps[1] : snaps[0]);
    else setSheet(snaps.reduce((a, b) => (Math.abs(b - h) < Math.abs(a - h) ? b : a)));
    setTimeout(() => map.invalidateSize(), 400);
  });
})();

// ---------------------------------------------------------------- boot: plan from URL
function planFromUrl() {
  const q = new URLSearchParams(location.search);
  const params = Object.fromEntries(FIELDS.filter((f) => q.has(f)).map((f) => [f, q.get(f)]));
  writeForm(params);
  if (params.start && params.finish) {
    $("#planner").scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth" });
    plan(readForm(), { pushUrl: false });
  }
}
window.addEventListener("fr:route-from-url", planFromUrl);
store.fitRoute = fitRoute;
store.cancelTruck = () => cancelTruck();
store.readForm = readForm;
store.planWith = (params) => {
  writeForm(params);
  $("#planner").scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth" });
  return plan(readForm());
};
$("#hero-demo")?.addEventListener("click", (e) => {
  e.preventDefault();
  history.replaceState(null, "", e.currentTarget.getAttribute("href"));
  planFromUrl();
});
planFromUrl();

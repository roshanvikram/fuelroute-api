// More Plan-tab features: cheapest fuel near me, round-trip price, cost projector, itinerary
// export (copy / CSV / print sheet), map style switch, focus mode and keyboard shortcuts.
import { $, api, esc, money, num, hours, toast, MAP_STYLES, mapStyle } from "./common.js";
import { store, on } from "./state.js";

const L = window.L;
const CO2_KG_PER_GAL = 10.18;
const box = $("#extras");

// ---------------------------------------------------------------- helpers
const milesBetween = (a, b, c, d) => {
  const r = Math.PI / 180;
  const h = Math.sin(((c - a) * r) / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin(((d - b) * r) / 2) ** 2;
  return 7917.5 * Math.asin(Math.sqrt(h));
};
function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const slug = (p) => `fuelroute-${p.route.start.label}-${p.route.finish.label}`.toLowerCase().replace(/[^a-z0-9]+/g, "-");

// ---------------------------------------------------------------- layout
function render(plan, params) {
  box.innerHTML = `
    ${plan ? `
    <div class="section-title">Round trip <small>there and back</small></div>
    <div id="roundtrip"><button class="btn btn-sm" type="button" id="rt-go">Price the return leg too</button></div>

    <div class="section-title">Cost projector <small>if you run this route regularly</small></div>
    <div class="glass projector">
      <label for="per-week">Trips per week</label>
      <input type="number" id="per-week" min="1" max="50" value="${Number(localStorage.getItem("fr-per-week")) || 2}">
      <div class="proj-grid" id="proj"></div>
    </div>

    <div class="section-title">Itinerary</div>
    <div class="actions">
      <button class="btn btn-sm" type="button" id="copy-itin">Copy as text</button>
      <button class="btn btn-sm" type="button" id="dl-csv">Stops CSV</button>
      <button class="btn btn-sm" type="button" id="print-sheet-btn">Print trip sheet</button>
    </div>` : ""}

    <div class="section-title">Cheapest fuel near me <small>within 25 miles</small></div>
    <div id="nearme"><button class="btn btn-sm" type="button" id="near-go">📍 Find stations near me</button></div>
    <p class="hint">Press <kbd>?</kbd> for keyboard shortcuts.</p>`;

  $("#near-go").addEventListener("click", nearMe);
  if (!plan) return;
  $("#rt-go").addEventListener("click", () => roundTrip(plan, params));
  const pw = $("#per-week");
  const project = () => {
    const n = Math.min(50, Math.max(1, Number(pw.value) || 1));
    try { localStorage.setItem("fr-per-week", String(n)); } catch (e) { /* ignore */ }
    const s = plan.summary;
    const row = (label, k) => `<div><small>${label}</small><b>${money(s.total_fuel_cost * n * k, 0)}</b><span>${num(plan.route.distance_miles * n * k, 0)} mi · ${num((s.fuel_consumed_gallons * n * k * CO2_KG_PER_GAL) / 1000, 1)} t CO₂</span></div>`;
    $("#proj").innerHTML = row("Week", 1) + row("Month", 52 / 12) + row("Year", 52);
  };
  pw.addEventListener("input", project);
  project();
  $("#copy-itin").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(itinerary(plan)); toast("Itinerary copied", "Paste it into a message or note.", "success", 2000); }
    catch (e) { toast("Couldn't copy", "Your browser blocked clipboard access.", "error"); }
  });
  $("#dl-csv").addEventListener("click", () => download(`${slug(plan)}.csv`, csv(plan), "text/csv"));
  $("#print-sheet-btn").addEventListener("click", () => printSheet(plan));
}

// ---------------------------------------------------------------- round trip
async function roundTrip(plan, params) {
  const el = $("#roundtrip");
  el.innerHTML = `<div class="sk" style="height:70px"></div>`;
  const data = { ...params, start: params.finish, finish: params.start, history: false, include_detour: params.include_detour === "true" };
  for (const k of ["mpg", "max_range_miles", "corridor_miles", "start_fuel_fraction", "stop_penalty"]) if (k in data) data[k] = Number(data[k]);
  const { ok, body } = await api("/api/v1/route/", { method: "POST", data });
  if (!ok) { el.innerHTML = `<p class="hint">${esc(body.error?.message || "Couldn't price the return leg.")}</p>`; return; }
  const out = plan.summary.total_fuel_cost;
  const back = body.summary.total_fuel_cost;
  el.innerHTML = `<div class="glass rt">
    <div><small>Outbound</small><b>${money(out)}</b><span>${plan.summary.number_of_stops} stops</span></div>
    <div><small>Return</small><b>${money(back)}</b><span>${body.summary.number_of_stops} stops</span></div>
    <div class="rt-total"><small>Round trip</small><b>${money(out + back)}</b><span>${num(plan.route.distance_miles + body.route.distance_miles, 0)} mi</span></div>
  </div><p class="hint">Prices differ by direction because stops fall in different places. <button type="button" class="link" id="rt-plan">Show the return route</button></p>`;
  $("#rt-plan").addEventListener("click", () => store.planWith({ ...params, start: params.finish, finish: params.start }));
}

// ---------------------------------------------------------------- exports
function itinerary(plan) {
  const r = plan.route;
  const s = plan.summary;
  const lines = [
    `FuelRoute: ${r.start.label} → ${r.finish.label}`,
    `${num(r.distance_miles, 0)} mi · ${hours(r.duration_hours)} driving · ${s.number_of_stops} fuel stops · ${money(s.total_fuel_cost)}`,
    "",
    ...plan.fuel_stops.map((f) => `${f.order}. Mile ${num(f.mile_marker, 0)}: ${f.name}, ${f.city} ${f.state} · ${num(f.gallons_purchased, 1)} gal @ ${money(f.price_per_gallon, 3)} = ${money(f.cost)}`),
    "",
    `Saves ${money(s.savings_vs_naive)} vs. filling up whenever low.`,
    location.href,
  ];
  return lines.join("\n");
}
function csv(plan) {
  const q = (v) => `"${String(v).replace(/"/g, '""')}"`;
  const head = ["order", "mile_marker", "name", "address", "city", "state", "lat", "lon", "price_per_gallon", "gallons", "cost"];
  const rows = plan.fuel_stops.map((f) => [f.order, f.mile_marker, f.name, f.address, f.city, f.state, f.lat, f.lon, f.price_per_gallon, f.gallons_purchased, f.cost].map(q).join(","));
  return [head.join(","), ...rows].join("\n");
}
function printSheet(plan) {
  const r = plan.route;
  const s = plan.summary;
  let sheet = $("#print-sheet");
  if (!sheet) { sheet = document.createElement("div"); sheet.id = "print-sheet"; document.body.append(sheet); }
  sheet.innerHTML = `<h1>${esc(r.start.label)} → ${esc(r.finish.label)}</h1>
    <p>${num(r.distance_miles, 0)} miles · ${hours(r.duration_hours)} driving · ${s.mpg} mpg · ${num(s.max_range_miles, 0)} mi range</p>
    <p class="big">Fuel: <b>${money(s.total_fuel_cost)}</b> over ${s.number_of_stops} stops (${num(s.total_gallons, 1)} gal, avg ${money(s.average_price_paid, 3)}/gal)</p>
    <table><thead><tr><th>#</th><th>Mile</th><th>Station</th><th>Location</th><th>Price</th><th>Gallons</th><th>Cost</th><th>✓</th></tr></thead><tbody>
    ${plan.fuel_stops.map((f) => `<tr><td>${f.order}</td><td>${num(f.mile_marker, 0)}</td><td>${esc(f.name)}<br><small>${esc(f.address)}</small></td><td>${esc(f.city)}, ${esc(f.state)}</td><td>${money(f.price_per_gallon, 3)}</td><td>${num(f.gallons_purchased, 1)}</td><td>${money(f.cost)}</td><td>☐</td></tr>`).join("")}
    </tbody></table><p><small>Generated by FuelRoute · ${new Date().toLocaleString()}</small></p>`;
  document.body.classList.add("printing-sheet");
  window.addEventListener("afterprint", () => document.body.classList.remove("printing-sheet"), { once: true });
  window.print();
}

// ---------------------------------------------------------------- near me
let pointsPromise = null;
let nearLayer = null;
function nearMe() {
  const el = $("#nearme");
  if (!navigator.geolocation) { toast("Location unavailable", "This browser can't share its location.", "error"); return; }
  el.innerHTML = `<div class="sk" style="height:90px"></div>`;
  navigator.geolocation.getCurrentPosition(async ({ coords }) => {
    pointsPromise ||= api("/api/v1/stations/points/").then((x) => (x.ok ? x.body : { rows: [] }));
    const { rows } = await pointsPromise;
    const near = rows
      .map(([id, lat, lon, price, name, city, state]) => ({ id, lat, lon, price, name, city, state, d: milesBetween(coords.latitude, coords.longitude, lat, lon) }))
      .filter((x) => x.d <= 25)
      .sort((a, b) => a.price - b.price || a.d - b.d)
      .slice(0, 6);
    if (!near.length) { el.innerHTML = `<p class="hint">No stations from the dataset within 25 miles of you. The data covers US truck stops only.</p><button class="btn btn-sm" type="button" id="near-go">Try again</button>`; $("#near-go").addEventListener("click", nearMe); return; }
    el.innerHTML = `<ol class="near">${near.map((x, i) => `<li tabindex="0" data-i="${i}"><b>${money(x.price, 3)}</b><div>${esc(x.name)}<small>${esc(x.city)}, ${esc(x.state)} · ${num(x.d, 1)} mi away</small></div></li>`).join("")}</ol>`;
    if (nearLayer) store.map.removeLayer(nearLayer);
    nearLayer = L.layerGroup([
      L.circleMarker([coords.latitude, coords.longitude], { radius: 7, color: "#fff", weight: 2, fillColor: "#2563eb", fillOpacity: 1 }).bindTooltip("You"),
      ...near.map((x) => L.circleMarker([x.lat, x.lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#059669", fillOpacity: 1 }).bindPopup(`<b>${esc(x.name)}</b><br>${esc(x.city)}, ${esc(x.state)}<br>${money(x.price, 3)}/gal`)),
    ]).addTo(store.map);
    store.map.fitBounds(L.latLngBounds([[coords.latitude, coords.longitude], ...near.map((x) => [x.lat, x.lon])]).pad(0.3));
    const go = (li) => { if (!li) return; const x = near[li.dataset.i]; store.map.setView([x.lat, x.lon], 13); };
    el.querySelector(".near").addEventListener("click", (e) => go(e.target.closest("li")));
    el.querySelector(".near").addEventListener("keydown", (e) => { if (e.key === "Enter") go(e.target.closest("li")); });
  }, () => { el.innerHTML = `<p class="hint">Location permission was denied.</p><button class="btn btn-sm" type="button" id="near-go">Try again</button>`; $("#near-go").addEventListener("click", nearMe); },
  { timeout: 10000, maximumAge: 300000 });
}

// ---------------------------------------------------------------- map style + focus controls
function setStyle(style) {
  try { localStorage.setItem("fr-map-style", style); } catch (e) { /* ignore */ }
  window.dispatchEvent(new CustomEvent("themechange", { detail: document.documentElement.dataset.theme }));
  const sel = $("#map-style");
  if (sel) sel.value = style;
}
function toggleFocus() {
  const on_ = document.body.classList.toggle("focus-map");
  $("#focus-btn")?.setAttribute("aria-pressed", String(on_));
  setTimeout(() => store.map?.invalidateSize(), 320);
}
if (store.map) {
  const Ctl = L.Control.extend({
    options: { position: "topright" },
    onAdd() {
      const div = L.DomUtil.create("div", "leaflet-bar map-extras");
      div.innerHTML = `<select id="map-style" aria-label="Map style">${Object.entries(MAP_STYLES).map(([k, v]) => `<option value="${k}" ${k === mapStyle() ? "selected" : ""}>${v}</option>`).join("")}</select>
        <button type="button" id="focus-btn" aria-pressed="false" title="Focus on the map (F)" aria-label="Focus on the map">⛶</button>`;
      L.DomEvent.disableClickPropagation(div);
      div.querySelector("select").addEventListener("change", (e) => setStyle(e.target.value));
      div.querySelector("button").addEventListener("click", toggleFocus);
      return div;
    },
  });
  new Ctl().addTo(store.map);
}

// ---------------------------------------------------------------- keyboard shortcuts
const KEYS = [
  ["1 / 2", "Plan or Live mode"],
  ["G then D · P · T · I · F · S", "Go to Dashboard, Planner, Trips, Insights, Fleet, Settings"],
  ["F", "Focus on the map (hide the sidebar)"],
  ["M", "Next map style (auto, streets, satellite)"],
  ["T", "Light / dark theme"],
  ["S", "Save trip"],
  ["R", "Return trip"],
  ["⌘K / Ctrl K", "Command palette"],
  ["?", "This help"],
  ["Esc", "Close dialogs"],
];
function help() {
  let dlg = $("#keys-modal");
  if (!dlg) {
    dlg = document.createElement("div");
    dlg.id = "keys-modal";
    dlg.className = "modal";
    dlg.setAttribute("role", "dialog");
    dlg.setAttribute("aria-modal", "true");
    dlg.setAttribute("aria-label", "Keyboard shortcuts");
    dlg.innerHTML = `<div class="modal-box glass"><button class="icon-btn modal-x" type="button" aria-label="Close">✕</button>
      <h2>Keyboard shortcuts</h2><table class="keys">${KEYS.map(([k, v]) => `<tr><td><kbd>${k}</kbd></td><td>${v}</td></tr>`).join("")}</table></div>`;
    document.body.append(dlg);
    dlg.addEventListener("click", (e) => { if (e.target === dlg || e.target.closest(".modal-x")) dlg.classList.remove("open"); });
  }
  dlg.classList.add("open");
  dlg.querySelector(".modal-x").focus();
}
const TABS = ["plan", "live"];
const GO = { d: "/app/", p: "/app/plan/", t: "/app/trips/", i: "/app/insights/", f: "/app/fleet/", s: "/app/settings/" };
let goPending = 0;
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented) return;
  if (e.target instanceof Element && e.target.closest("input, textarea, select, [contenteditable]")) return;
  if (e.key === "Escape") { $("#keys-modal")?.classList.remove("open"); return; }
  if (document.querySelector(".modal.open, .palette.open")) return;
  const k = e.key.toLowerCase();
  if (Date.now() - goPending < 1200 && GO[k]) { location.href = GO[k]; return; }
  goPending = 0;
  if (k === "g") { goPending = Date.now(); return; }
  if (k === "?") help();
  else if (/^[1-2]$/.test(k)) window.dispatchEvent(new CustomEvent("fr:tab", { detail: TABS[Number(k) - 1] }));
  else if (k === "f") toggleFocus();
  else if (k === "m") { const ks = Object.keys(MAP_STYLES); setStyle(ks[(ks.indexOf(mapStyle()) + 1) % ks.length]); }
  else if (k === "t") $("#theme-btn")?.click();
  else if (k === "s") $("#save-trip")?.click();
  else if (k === "r") $("#return-trip")?.click();
  else return;
  e.preventDefault();
});

// ---------------------------------------------------------------- wiring
on("plan", ({ plan, params }) => render(plan, params));
on("clear", () => render(null));
if (store.plan) render(store.plan, store.params); else render(null);

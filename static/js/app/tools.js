// Plan-tab tools that build on a finished plan: vehicles, location, trip insights, strategy
// comparison, price what-if, stations-near-route layer, save / return / GPX / share.
import { $, api, esc, money, num, hours, priceColor, toast } from "./common.js";
import { store, on } from "./state.js";
import { onAuth, getMe, requireLogin } from "./auth.js";

const L = window.L;
const CO2_KG_PER_GAL = 10.18; // EPA: burning one gallon of diesel emits ~10.18 kg CO2
const HOS = { shift: 11, breakAfter: 8, rest: 10, brk: 0.5 }; // US FMCSA hours-of-service, simplified

// ---------------------------------------------------------------- vehicles
const PRESETS = [
  { id: "p-default", name: "Assessment truck", mpg: 10, max_range_miles: 500 },
  { id: "p-semi", name: "Class 8 semi", mpg: 6.5, max_range_miles: 1300 },
  { id: "p-box", name: "Box truck", mpg: 10, max_range_miles: 400 },
  { id: "p-van", name: "Cargo van", mpg: 18, max_range_miles: 450 },
  { id: "p-rv", name: "Motorhome / RV", mpg: 8, max_range_miles: 600 },
];
let garage = [];
const sel = $("#vehicle");

function renderVehicles() {
  const current = sel.value || localStorage.getItem("fr-vehicle") || "p-default";
  const opt = (v) => `<option value="${v.id}">${esc(v.name)} · ${num(v.mpg, 1)} mpg · ${num(v.max_range_miles)} mi</option>`;
  sel.innerHTML = `<optgroup label="Presets">${PRESETS.map(opt).join("")}</optgroup>`
    + (garage.length ? `<optgroup label="Your garage">${garage.map((v) => opt({ ...v, id: `g-${v.id}` })).join("")}</optgroup>` : "")
    + `<option value="custom">Custom (set in Advanced)</option>`;
  sel.value = [...sel.options].some((o) => o.value === current) ? current : "p-default";
}
function vehicleById(id) {
  return PRESETS.find((v) => v.id === id) || garage.map((v) => ({ ...v, id: `g-${v.id}` })).find((v) => v.id === id);
}
sel.addEventListener("change", () => {
  const v = vehicleById(sel.value);
  try { localStorage.setItem("fr-vehicle", sel.value); } catch (e) { /* ignore */ }
  if (!v) { $("details.adv").open = true; $("#mpg").focus(); return; }
  $("#mpg").value = v.mpg;
  $("#max_range_miles").value = v.max_range_miles;
});
["mpg", "max_range_miles"].forEach((id) => $("#" + id).addEventListener("input", () => {
  const v = vehicleById(sel.value);
  if (v && (Number($("#mpg").value) !== v.mpg || Number($("#max_range_miles").value) !== v.max_range_miles)) sel.value = "custom";
}));
export async function loadGarage() {
  if (!getMe().authenticated) { garage = []; renderVehicles(); return; }
  const { ok, body } = await api("/api/v1/vehicles/");
  garage = ok ? body : [];
  renderVehicles();
}
onAuth(loadGarage);
window.addEventListener("fr:garage-changed", loadGarage);

// ---------------------------------------------------------------- use my location
$("#locate").addEventListener("click", () => {
  if (!navigator.geolocation) return toast("Location unavailable", "This browser can't share its location.", "error");
  const btn = $("#locate");
  btn.classList.add("busy");
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      btn.classList.remove("busy");
      $("#start").value = `${pos.coords.latitude.toFixed(5)},${pos.coords.longitude.toFixed(5)}`;
      toast("Start set to your location", "Accuracy ±" + Math.round(pos.coords.accuracy) + " m", "success", 2500);
    },
    (err) => { btn.classList.remove("busy"); toast("Couldn't get your location", err.message, "error"); },
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
  );
});

// ---------------------------------------------------------------- insights
function hosPlan(driveHours) {
  const shifts = Math.max(1, Math.ceil(driveHours / HOS.shift));
  let breaks = 0;
  for (let i = 0; i < shifts; i++) {
    const inShift = Math.min(HOS.shift, driveHours - i * HOS.shift);
    if (inShift > HOS.breakAfter) breaks++;
  }
  const rests = shifts - 1;
  return { rests, breaks, total: driveHours + rests * HOS.rest + breaks * HOS.brk };
}
const fmtClock = (d) => d.toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" });

function annotateTimes(plan, depart) {
  document.querySelectorAll(".tl-time").forEach((x) => x.remove());
  if (!depart) return;
  const mph = plan.route.distance_miles / plan.route.duration_hours;
  const at = (mile) => new Date(depart.getTime() + (mile / mph) * 3600e3);
  const stamp = (k, d) => {
    const el = document.querySelector(`.tl-item[data-k="${k}"] .tl-meta`);
    if (el) el.insertAdjacentHTML("beforeend", ` <span class="tl-time">· ${fmtClock(d)}</span>`);
  };
  stamp("start", depart);
  plan.fuel_stops.forEach((x, i) => stamp(String(i), at(x.mile_marker)));
  stamp("finish", at(plan.route.distance_miles));
}

function renderTools(plan, params) {
  const s = plan.summary;
  const miles = plan.route.distance_miles;
  const drive = plan.route.duration_hours;
  const hos = hosPlan(drive);
  const drivers = Math.max(1, Number($("#drivers").value) || 1);
  const budget = Number($("#budget").value) || 0;
  const departVal = $("#depart").value;
  const depart = departVal ? new Date(departVal) : null;
  const co2 = s.fuel_consumed_gallons * CO2_KG_PER_GAL;
  const arrive = depart ? new Date(depart.getTime() + hos.total * 3600e3) : null;

  $("#tools").innerHTML = `
    <div class="section-title">Trip insights <small>from this plan</small></div>
    <div class="insights">
      <div class="ins glass"><span class="ins-ic amber">$</span><div><b>${money(s.total_fuel_cost / miles, 3)}</b><small>fuel cost per mile</small></div></div>
      <div class="ins glass"><span class="ins-ic violet">÷</span><div><b>${money(s.total_fuel_cost / drivers)}</b><small>${drivers > 1 ? `each, split ${drivers} ways` : "per driver (set “Split between”)"}</small></div></div>
      <div class="ins glass"><span class="ins-ic green">CO₂</span><div><b>${num(co2 / 1000, 2)} t</b><small>CO₂ from ${num(s.fuel_consumed_gallons, 0)} gal of diesel</small></div></div>
      <div class="ins glass"><span class="ins-ic cyan">⏱</span><div><b>${hours(drive)}</b><small>driving · ${hos.rests ? `${hos.rests}×10 h rest, ` : ""}${hos.breaks}×30 min break (HOS)</small></div></div>
      ${budget ? `<div class="ins glass full ${s.total_fuel_cost > budget ? "over" : "under"}"><span class="ins-ic ${s.total_fuel_cost > budget ? "red" : "green"}">◎</span><div><b>${s.total_fuel_cost > budget ? `${money(s.total_fuel_cost - budget)} over budget` : `${money(budget - s.total_fuel_cost)} under budget`}</b><small>budget ${money(budget, 0)} · ${Math.round((100 * s.total_fuel_cost) / budget)}% used</small><div class="meter"><i style="width:${Math.min(100, (100 * s.total_fuel_cost) / budget)}%"></i></div></div></div>` : ""}
      ${arrive ? `<div class="ins glass full"><span class="ins-ic cyan">⚑</span><div><b>${fmtClock(arrive)}</b><small>arrival incl. HOS rest · leaves ${fmtClock(depart)}</small></div></div>` : ""}
    </div>

    <div class="section-title">Price what-if <small>if pump prices move</small></div>
    <div class="glass whatif">
      <input type="range" id="whatif" min="-25" max="40" step="1" value="0" aria-label="Change in fuel prices, percent">
      <div class="whatif-out"><span id="whatif-pct">±0%</span><b id="whatif-cost">${money(s.total_fuel_cost)}</b></div>
    </div>

    <div class="section-title">Strategies <small>cost per stop vs. number of stops</small></div>
    <div id="strategies"><button class="btn btn-sm" type="button" id="compare">Compare 4 strategies</button></div>

    <div class="section-title">Map layers</div>
    <label class="toggle">Show every station within the corridor<input type="checkbox" id="layer-corridor"></label>
  `;

  annotateTimes(plan, depart);
  $("#whatif").addEventListener("input", (e) => {
    const pct = Number(e.target.value);
    $("#whatif-pct").textContent = `${pct > 0 ? "+" : pct < 0 ? "−" : "±"}${Math.abs(pct)}%`;
    const c = s.total_fuel_cost * (1 + pct / 100);
    $("#whatif-cost").textContent = money(c);
    $("#whatif-cost").className = pct > 0 ? "up" : pct < 0 ? "down" : "";
  });
  $("#compare").addEventListener("click", () => compareStrategies(params));
  $("#layer-corridor").addEventListener("change", (e) => toggleCorridor(e.target.checked, plan, params));

  // extra actions next to Copy link / Download JSON
  const actions = $("#actions");
  actions.querySelectorAll(".tool-action").forEach((el) => el.remove());
  actions.insertAdjacentHTML("afterbegin", `
    <button class="btn btn-sm btn-accent tool-action" type="button" id="save-trip">★ Save trip</button>
    <button class="btn btn-sm tool-action" type="button" id="return-trip">↩ Return trip</button>
    <button class="btn btn-sm tool-action" type="button" id="dl-gpx">GPX for GPS</button>
    ${navigator.share ? '<button class="btn btn-sm tool-action" type="button" id="share">Share…</button>' : ""}`);
  $("#save-trip").addEventListener("click", () => saveTrip(plan, params));
  $("#return-trip").addEventListener("click", () => store.planWith({ ...params, start: params.finish, finish: params.start }));
  $("#dl-gpx").addEventListener("click", () => downloadGpx(plan));
  $("#share")?.addEventListener("click", () => navigator.share({
    title: `FuelRoute: ${plan.route.start.label} → ${plan.route.finish.label}`,
    text: `${money(s.total_fuel_cost)} in fuel over ${s.number_of_stops} stops`,
    url: location.href,
  }).catch(() => {}));
}

// ---------------------------------------------------------------- strategies
async function compareStrategies(params) {
  try { localStorage.setItem("fr-compared", "1"); } catch (e) { /* ignore */ }
  const box = $("#strategies");
  box.innerHTML = `<div class="sk" style="height:120px"></div>`;
  const penalties = [0, 10, 25, 50];
  const base = { ...params, include_detour: params.include_detour === "true", history: false };
  for (const k of ["mpg", "max_range_miles", "corridor_miles", "start_fuel_fraction"]) base[k] = Number(base[k]);
  const runs = await Promise.all(penalties.map((p) => api("/api/v1/route/", { method: "POST", data: { ...base, stop_penalty: p } })));
  const rows = runs.map((r, i) => (r.ok ? { p: penalties[i], s: r.body.summary } : null)).filter(Boolean);
  if (!rows.length) { box.innerHTML = `<p class="hint">Couldn't compare strategies right now.</p>`; return; }
  const cheapest = Math.min(...rows.map((r) => r.s.total_fuel_cost));
  const current = Number(params.stop_penalty);
  box.innerHTML = `<table class="cheap strat"><thead><tr><th scope="col">Cost / stop</th><th scope="col" class="num">Stops</th><th scope="col" class="num">Fuel</th><th scope="col" class="num">vs. cheapest</th></tr></thead><tbody>
    ${rows.map((r) => `<tr data-p="${r.p}" tabindex="0" class="${r.p === current ? "current" : ""}"><td>${money(r.p, 0)}${r.p === current ? ' <span class="pill">current</span>' : ""}</td><td class="num">${r.s.number_of_stops}</td><td class="num">${money(r.s.total_fuel_cost)}</td><td class="num">${r.s.total_fuel_cost === cheapest ? '<span class="save">cheapest</span>' : "+" + money(r.s.total_fuel_cost - cheapest)}</td></tr>`).join("")}
    </tbody></table><p class="hint">Tap a row to re-plan with that strategy.</p>`;
  const pick = (tr) => tr && store.planWith({ ...params, stop_penalty: tr.dataset.p });
  box.querySelector("tbody").addEventListener("click", (e) => pick(e.target.closest("tr")));
  box.querySelector("tbody").addEventListener("keydown", (e) => { if (e.key === "Enter") pick(e.target.closest("tr")); });
}

// ---------------------------------------------------------------- corridor layer
let pointsPromise = null;
let corridorLayer = null;
async function toggleCorridor(onOff, plan, params) {
  if (corridorLayer) { store.map.removeLayer(corridorLayer); corridorLayer = null; }
  if (!onOff) return;
  pointsPromise ||= api("/api/v1/stations/points/").then((r) => (r.ok ? r.body : { rows: [] }));
  const { rows } = await pointsPromise;
  const radius = Number(params.corridor_miles) || 10;
  const coords = plan.route.geojson.geometry.coordinates;
  const pts = coords.filter((_, i) => i % 3 === 0).map(([lon, lat]) => [lat, lon]);
  const lats = pts.map((p) => p[0]);
  const lons = pts.map((p) => p[1]);
  const pad = radius / 50;
  const [minLat, maxLat, minLon, maxLon] = [Math.min(...lats) - pad, Math.max(...lats) + pad, Math.min(...lons) - pad, Math.max(...lons) + pad];
  const chosen = new Set(plan.fuel_stops.map((s) => s.station_id));
  const near = rows.filter(([id, lat, lon]) => {
    if (chosen.has(id) || lat < minLat || lat > maxLat || lon < minLon || lon > maxLon) return false;
    const k = Math.cos((lat * Math.PI) / 180);
    for (const [a, b] of pts) {
      const dy = (lat - a) * 69;
      const dx = (lon - b) * 69 * k;
      if (dx * dx + dy * dy <= radius * radius) return true;
    }
    return false;
  });
  const prices = near.map((r) => r[3]).sort((a, b) => a - b);
  const lo = prices[Math.floor(prices.length * 0.05)] ?? 0;
  const hi = prices[Math.floor(prices.length * 0.95)] ?? 1;
  const renderer = L.canvas({ padding: 0.3 });
  corridorLayer = L.layerGroup(near.map(([, lat, lon, price, name, city, state]) => L.circleMarker([lat, lon], {
    renderer, radius: 5, weight: 1, color: "rgba(0,0,0,.45)", fillColor: priceColor(price, lo, hi), fillOpacity: 0.9,
  }).bindPopup(`<b>${esc(name)}</b><br>${esc(city)}, ${esc(state)}<br>${money(price, 3)}/gal <span class="muted">(not chosen)</span>`))).addTo(store.map);
  toast(`${near.length} stations in the corridor`, "Colored dots are stations the optimizer passed over.", "info", 3000);
}

// ---------------------------------------------------------------- save / GPX
async function saveTrip(plan, params) {
  if (!(await requireLogin("Sign in to save trips."))) return;
  const s = plan.summary;
  const extra = Object.fromEntries(Object.entries(params).filter(([k]) => !["start", "finish"].includes(k)));
  const { ok, body } = await api("/api/v1/trips/", { method: "POST", data: {
    name: `${plan.route.start.label} → ${plan.route.finish.label}`, start: params.start, finish: params.finish, params: extra,
    distance_miles: plan.route.distance_miles, total_fuel_cost: s.total_fuel_cost, stops: s.number_of_stops, savings: Math.max(0, s.savings_vs_naive),
  } });
  if (!ok) return toast("Couldn't save", body.error?.message || "", "error");
  toast("Trip saved", "Find it in Trips & history.", "success", 2500);
  const btn = $("#save-trip");
  if (btn) { btn.textContent = "★ Saved"; btn.disabled = true; }
  window.dispatchEvent(new Event("fr:trips-changed"));
}

function downloadGpx(plan) {
  const x = (s) => esc(s);
  const coords = plan.route.geojson.geometry.coordinates;
  const step = Math.max(1, Math.ceil(coords.length / 3000));
  const trk = coords.filter((_, i) => i % step === 0).map(([lon, lat]) => `<trkpt lat="${lat}" lon="${lon}"/>`).join("");
  const wpts = plan.fuel_stops.map((s) => `<wpt lat="${s.lat}" lon="${s.lon}"><name>${s.order}. ${x(s.name)}</name><desc>${x(s.city)}, ${x(s.state)} · ${s.gallons_purchased} gal @ $${s.price_per_gallon}</desc><sym>Gas Station</sym></wpt>`).join("");
  const r = plan.route;
  const gpx = `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="FuelRoute" xmlns="http://www.topografix.com/GPX/1/1">
<metadata><name>${x(r.start.label)} to ${x(r.finish.label)}</name></metadata>
<wpt lat="${r.start.lat}" lon="${r.start.lon}"><name>Start: ${x(r.start.label)}</name></wpt>${wpts}
<wpt lat="${r.finish.lat}" lon="${r.finish.lon}"><name>Finish: ${x(r.finish.label)}</name></wpt>
<trk><name>FuelRoute</name><trkseg>${trk}</trkseg></trk>
</gpx>`;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([gpx], { type: "application/gpx+xml" }));
  a.download = `fuelroute-${r.start.label}-${r.finish.label}.gpx`.toLowerCase().replace(/[^a-z0-9.]+/g, "-");
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// ---------------------------------------------------------------- wiring
on("plan", ({ plan, params }) => {
  if (corridorLayer) { store.map.removeLayer(corridorLayer); corridorLayer = null; }
  renderTools(plan, params);
});
on("clear", () => {
  if (corridorLayer) { store.map.removeLayer(corridorLayer); corridorLayer = null; }
  $("#tools").innerHTML = "";
});
// insights depend on these client-only inputs: refresh without re-planning
["depart", "budget", "drivers"].forEach((id) => $("#" + id).addEventListener("change", () => {
  if (store.plan) renderTools(store.plan, store.params);
}));
renderVehicles();

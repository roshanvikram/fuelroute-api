// Live tab: real-time trip replay streamed from the server (SSE), plus the live activity feed.
import { $, api, esc, money, num, hours, toast, reducedMotion } from "./common.js";
import { store, on } from "./state.js";

const L = window.L;
const panel = $("#panel-live");
const SPEEDS = [10, 25, 60, 120];

let es = null;
let status = "idle"; // idle | live | paused | arrived | error
let lastMile = 0;
let speed = Number(localStorage.getItem("fr-live-speed")) || 25;
let follow = true;
let liveLayer = null;
let truck = null;
let trail = null;
let routePts = [];
let lowWarned = false;
let milestones = new Set();
let voice = (() => { try { return localStorage.getItem("fr-live-voice") === "1" && "speechSynthesis" in window; } catch (e) { return false; } })();
function say(text) {
  if (!voice) return;
  const u = new SpeechSynthesisUtterance(text);
  u.rate = 1.05;
  window.speechSynthesis.speak(u);
}

const TRUCK = `<div class="truck live"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#22d3ee" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/></svg></div>`;

function shell() {
  if (!store.plan) {
    panel.innerHTML = `<h2>Live trip</h2>
      <p class="muted" style="font-size:14px">Plan a route first, then watch it play out in real time: the truck drives the route while fuel, money spent, the next stop and your ETA update every half second, streamed from the server.</p>
      <button class="btn btn-sm" type="button" data-goto="plan">Go to the planner</button>
      ${feedHtml()}`;
    panel.querySelector("[data-goto]").addEventListener("click", () => window.dispatchEvent(new CustomEvent("fr:tab", { detail: "plan" })));
    loadFeed();
    return;
  }
  const r = store.plan.route;
  panel.innerHTML = `
    <div class="live-head"><h2>Live trip</h2><span class="status-pill" id="live-status">Ready</span></div>
    <p class="muted" style="margin:2px 0 14px;font-size:14px">${esc(r.start.label)} → ${esc(r.finish.label)} · ${num(r.distance_miles, 0)} mi</p>
    <div class="live-controls">
      <button class="btn btn-primary" type="button" id="live-play" data-magnetic>▶ Start live trip</button>
      <button class="btn" type="button" id="live-restart" title="Restart from the beginning" aria-label="Restart from the beginning">↺</button>
    </div>
    <div class="live-row">
      <div class="seg" role="radiogroup" aria-label="Simulation speed">${SPEEDS.map((v) => `<input type="radio" name="live-speed" id="ls-${v}" value="${v}" ${v === speed ? "checked" : ""}><label for="ls-${v}">${v}×</label>`).join("")}</div>
      <label class="toggle" style="padding:0;gap:8px">Follow<input type="checkbox" id="live-follow" ${follow ? "checked" : ""}></label>
      <label class="toggle" style="padding:0;gap:8px" title="Spoken announcements">Voice<input type="checkbox" id="live-voice" ${voice ? "checked" : ""}></label>
    </div>
    <p class="hint" style="margin-top:6px">${speed}× = ${speed} simulated miles every real second.</p>

    <div class="gauge-card glass">
      <svg viewBox="0 0 200 120" class="fuel-gauge" role="img" aria-labelledby="g-label">
        <defs><linearGradient id="gauge-grad" x1="0" x2="1"><stop offset="0" stop-color="#f43f5e"/><stop offset=".35" stop-color="#f59e0b"/><stop offset="1" stop-color="#34d399"/></linearGradient></defs>
        <path d="M20 105 A80 80 0 0 1 180 105" fill="none" stroke="var(--glass-border-hi)" stroke-width="12" stroke-linecap="round"/>
        <path id="g-arc" d="M20 105 A80 80 0 0 1 180 105" fill="none" stroke="url(#gauge-grad)" stroke-width="12" stroke-linecap="round" pathLength="100" stroke-dasharray="100" stroke-dashoffset="100" opacity="0"/>
        <text x="100" y="86" text-anchor="middle" class="g-big" id="g-gal">—</text>
        <text x="100" y="106" text-anchor="middle" class="g-small" id="g-label">gallons in tank</text>
      </svg>
      <div class="live-stats">
        <div><small>Mile</small><b id="l-mile">0</b><span>of ${num(r.distance_miles, 0)}</span></div>
        <div><small>Range left</small><b id="l-range">—</b><span>miles</span></div>
        <div><small>Spent</small><b id="l-spent" class="grad-text">$0.00</b><span>of ${money(store.plan.summary.total_fuel_cost)}</span></div>
        <div><small>Drive time</small><b id="l-elapsed">0 min</b><span id="l-eta">ETA —</span></div>
      </div>
    </div>

    <div class="progress" aria-hidden="true"><i id="l-bar"></i>${store.plan.fuel_stops.map((s) => `<em style="left:${(100 * s.mile_marker) / r.distance_miles}%"></em>`).join("")}</div>
    <div class="next-stop glass" id="l-next"><small>Next stop</small><b>—</b></div>

    <div class="section-title">Trip log <small>newest first</small></div>
    <ol class="live-log" id="live-log"><li class="muted">Press start to begin streaming.</li></ol>
    ${feedHtml()}`;

  $("#live-play").addEventListener("click", () => (status === "live" ? pause() : start(status === "paused" || status === "error" ? lastMile : 0)));
  $("#live-restart").addEventListener("click", () => { stop(); start(0); });
  panel.querySelectorAll('input[name="live-speed"]').forEach((i) => i.addEventListener("change", () => {
    speed = Number(i.value);
    try { localStorage.setItem("fr-live-speed", String(speed)); } catch (e) { /* ignore */ }
    panel.querySelector(".hint").textContent = `${speed}× = ${speed} simulated miles every real second.`;
    if (status === "live") { close(); start(lastMile); }
  }));
  $("#live-follow").addEventListener("change", (e) => { follow = e.target.checked; });
  $("#live-voice").addEventListener("change", (e) => {
    voice = e.target.checked && "speechSynthesis" in window;
    try { localStorage.setItem("fr-live-voice", voice ? "1" : "0"); } catch (err) { /* ignore */ }
    if (voice) say("Voice announcements on.");
    else window.speechSynthesis?.cancel();
  });
  loadFeed();
}

function setStatus(next, label) {
  status = next;
  const pill = $("#live-status");
  if (pill) { pill.textContent = label; pill.dataset.state = next; }
  const play = $("#live-play");
  if (play) play.textContent = next === "live" ? "❚❚ Pause" : next === "paused" || next === "error" ? "▶ Resume" : next === "arrived" ? "▶ Replay" : "▶ Start live trip";
  const dot = $("#live-dot");
  if (dot) dot.hidden = next !== "live";
}

function log(html, kind = "") {
  const ol = $("#live-log");
  if (!ol) return;
  ol.querySelector(".muted")?.remove();
  ol.insertAdjacentHTML("afterbegin", `<li class="${kind}"><span class="mono">${$("#l-elapsed")?.textContent || ""}</span> ${html}</li>`);
  while (ol.children.length > 40) ol.lastElementChild.remove();
}

function ensureMapLayers() {
  if (!liveLayer) liveLayer = L.layerGroup().addTo(store.map);
  routePts = store.plan.route.geojson.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
  if (!trail) trail = L.polyline([], { color: "#f59e0b", weight: 5, opacity: 0.95, lineCap: "round", interactive: false }).addTo(liveLayer);
  if (!truck) truck = L.marker(routePts[0], { icon: L.divIcon({ className: "", html: TRUCK, iconSize: [40, 40], iconAnchor: [20, 20] }), interactive: false, zIndexOffset: 3000, keyboard: false }).addTo(liveLayer);
}

function start(fromMile = 0) {
  try { localStorage.setItem("fr-live-used", "1"); } catch (e) { /* ignore */ }
  if (!store.plan || !store.params) return;
  store.cancelTruck?.();
  ensureMapLayers();
  if (fromMile === 0) { trail.setLatLngs([]); lowWarned = false; milestones = new Set(); $("#live-log").innerHTML = ""; }
  const q = new URLSearchParams({ ...store.params, speed: String(speed), from_mile: String(fromMile) });
  es = new EventSource(`/api/v1/live/trip/?${q}`);
  setStatus("live", "● Live");
  if (follow) store.map.setView(truck.getLatLng(), Math.max(store.map.getZoom(), 7), { animate: !reducedMotion() });
  es.addEventListener("start", (e) => {
    const d = JSON.parse(e.data);
    if (fromMile === 0) log(`Departed <b>${esc(d.start)}</b> for ${esc(d.finish)} · ${num(d.distance_miles, 0)} mi, ${d.stops} fuel stops planned`, "ok");
    else log(`Resumed at mile ${num(fromMile, 0)}`);
  });
  es.addEventListener("tick", (e) => onTick(JSON.parse(e.data)));
  es.addEventListener("refuel", (e) => {
    const s = JSON.parse(e.data);
    log(`⛽ Stop ${s.order}: <b>${esc(s.name)}</b>, ${esc(s.city)} ${esc(s.state)} · +${num(s.gallons_purchased, 1)} gal @ ${money(s.price_per_gallon, 3)} = <b>${money(s.cost)}</b>`, "fuel");
    say(`Fuel stop ${s.order}, ${s.city}. ${Math.round(s.gallons_purchased)} gallons for ${Math.round(s.cost)} dollars.`);
    toast(`Refueled at stop ${s.order}`, `${num(s.gallons_purchased, 1)} gal for ${money(s.cost)} · ${s.city}, ${s.state}`, "success", 2600);
  });
  es.addEventListener("arrive", (e) => {
    const d = JSON.parse(e.data);
    log(`🏁 Arrived. Total fuel spent <b>${money(d.spent)}</b> over ${num(d.distance_miles, 0)} miles.`, "ok");
    toast("Arrived!", `Fuel spent: ${money(d.spent)}`, "success", 4000);
    say(`Arrived. Total fuel spent ${Math.round(d.spent)} dollars.`);
    close();
    setStatus("arrived", "Arrived");
    lastMile = 0;
  });
  es.onerror = () => {
    if (status !== "live") return;
    close();
    setStatus("error", "Disconnected");
    log("Connection lost. Press resume to continue from here.", "warn");
  };
}

function onTick(t) {
  lastMile = t.mile;
  const ll = [t.lat, t.lon];
  truck.setLatLng(ll);
  const idx = Math.max(1, Math.round(t.progress * (routePts.length - 1)));
  trail.setLatLngs([...routePts.slice(0, idx), ll]);
  if (follow) store.map.panTo(ll, { animate: !reducedMotion(), duration: 0.45 });

  $("#g-arc").setAttribute("stroke-dashoffset", String(100 - Math.min(100, t.fuel_pct)));
  $("#g-arc").setAttribute("opacity", t.fuel_pct > 0.5 ? "1" : "0");
  $("#g-gal").textContent = `${num(t.fuel_gallons, 1)}`;
  $("#l-mile").textContent = num(t.mile, 0);
  $("#l-range").textContent = num(t.range_left_miles, 0);
  $("#l-spent").textContent = money(t.spent);
  $("#l-elapsed").textContent = hours(t.elapsed_hours);
  const depart = $("#depart")?.value ? new Date($("#depart").value) : null;
  $("#l-eta").textContent = depart
    ? `ETA ${new Date(depart.getTime() + (t.elapsed_hours + t.eta_hours) * 3600e3).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}`
    : `${hours(t.eta_hours)} to go`;
  $("#l-bar").style.width = `${100 * t.progress}%`;
  const n = t.next_stop;
  $("#l-next").innerHTML = n
    ? `<small>Next stop · ${num(n.miles_away, 0)} mi</small><b>${n.order}. ${esc(n.name)}</b><span>${esc(n.city)}, ${esc(n.state)} · ${money(n.price, 3)}/gal</span>`
    : `<small>Next stop</small><b>Destination</b><span>${num(store.plan.route.distance_miles - t.mile, 0)} mi to go</span>`;

  for (const m of [25, 50, 75]) {
    if (t.progress * 100 >= m && !milestones.has(m)) { milestones.add(m); log(`${m}% of the way · ${money(t.spent)} spent so far`); say(`${m} percent of the way.`); }
  }
  if (t.fuel_pct < 15 && t.fuel_pct > 0 && !lowWarned && (!n || n.miles_away > 5)) {
    lowWarned = true;
    log(`Low fuel: ${num(t.fuel_gallons, 1)} gal (${num(t.range_left_miles, 0)} mi of range)`, "warn");
    say(`Low fuel. ${Math.round(t.range_left_miles)} miles of range left.`);
  }
  if (t.fuel_pct >= 15) lowWarned = false;
}

function close() { if (es) { es.close(); es = null; } }
function pause() { close(); setStatus("paused", "Paused"); log(`Paused at mile ${num(lastMile, 0)}`); }
function stop() {
  close();
  lastMile = 0;
  if (liveLayer) { store.map.removeLayer(liveLayer); liveLayer = null; truck = null; trail = null; }
  setStatus("idle", "Ready");
}

// ---------------------------------------------------------------- activity feed
function feedHtml() {
  return `<div class="section-title">Happening now <small><span class="pulse-dot"></span> planned by everyone</small></div>
    <div class="feed-stats" id="feed-stats"></div><ol class="feed" id="feed"><li class="muted">Loading…</li></ol>`;
}
async function loadFeed() {
  const { ok, body } = await api("/api/v1/live/activity/");
  const list = $("#feed");
  if (!ok || !list) return;
  $("#feed-stats").innerHTML = `<span><b>${num(body.today.plans)}</b> plans today</span><span><b>${num(body.today.miles)}</b> mi planned</span><span><b class="save">${money(body.today.savings, 0)}</b> saved vs. naive</span>`;
  const ago = (t) => { const s = (Date.now() - new Date(t)) / 1000; return s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)} min ago` : `${Math.floor(s / 3600)} h ago`; };
  list.innerHTML = body.recent.length
    ? body.recent.map((r) => `<li><div><b>${esc(r.start_label)} → ${esc(r.finish_label)}</b><small>${num(r.distance_miles, 0)} mi · ${r.stops} stops · ${money(r.total_fuel_cost)}</small></div><time>${ago(r.created)}</time></li>`).join("")
    : `<li class="muted">No trips yet today. Be the first!</li>`;
}
setInterval(() => {
  if (!document.hidden && !panel.hidden) loadFeed();
}, 15000);

on("plan", () => { stop(); shell(); });
on("clear", () => { stop(); shell(); });
on("tab", (name) => { if (name === "live") loadFeed(); });
shell();

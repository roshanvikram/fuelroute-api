// Sidebar tabs and the Trips / Garage / Account panels.
import { $, $$, api, esc, money, num, toast } from "./common.js";
import { store, on, emit } from "./state.js";
import { onAuth, getMe, refreshMe, logout } from "./auth.js";
import { reveal } from "../fx/motion.js";

const tabs = $$('[role="tab"][data-tab]');
const RECENTS_KEY = "fr-recents";

// ---------------------------------------------------------------- tabs
export function showTab(name) {
  if (!tabs.some((t) => t.dataset.tab === name)) name = "plan";
  tabs.forEach((t) => {
    const on_ = t.dataset.tab === name;
    t.setAttribute("aria-selected", String(on_));
    t.tabIndex = on_ ? 0 : -1;
    $("#panel-" + t.dataset.tab).hidden = !on_;
  });
  $("#sidebar-scroll").scrollTop = 0;
  if (innerWidth <= 720) $("#sidebar").style.setProperty("--sheet-h", `${Math.round(innerHeight * 0.62)}px`);
  render(name);
  emit("tab", name);
  reveal($("#panel-" + name));
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => showTab(t.dataset.tab));
  t.addEventListener("keydown", (e) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const next = tabs[(i + d + tabs.length) % tabs.length];
    next.focus();
    showTab(next.dataset.tab);
  });
});
window.addEventListener("fr:tab", (e) => {
  $("#planner").scrollIntoView({ behavior: "smooth" });
  showTab(e.detail);
});

function render(name) {
  if (name === "trips") renderTrips();
  else if (name === "garage") renderGarage();
  else if (name === "account") renderAccount();
}
const current = () => tabs.find((t) => t.getAttribute("aria-selected") === "true")?.dataset.tab;
onAuth(() => render(current()));

const guestCta = (what) => `<div class="cta glass">
  <p>${what}</p>
  <div class="actions"><button class="btn btn-sm btn-accent" type="button" data-auth="signup">Create free account</button><button class="btn btn-sm" type="button" data-auth="login">Sign in</button></div></div>`;
function wireCta(root) {
  root.querySelectorAll("[data-auth]").forEach((b) => b.addEventListener("click", () => window.dispatchEvent(new CustomEvent("fr:open-auth", { detail: b.dataset.auth }))));
}
const ago = (t) => new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric" });

// ---------------------------------------------------------------- trips
function recents() { try { return JSON.parse(localStorage.getItem(RECENTS_KEY)) || []; } catch (e) { return []; } }
on("plan", ({ plan, params }) => {
  const item = { params, label: `${plan.route.start.label} → ${plan.route.finish.label}`, cost: plan.summary.total_fuel_cost, miles: plan.route.distance_miles, stops: plan.summary.number_of_stops, at: Date.now() };
  const list = [item, ...recents().filter((r) => r.label !== item.label)].slice(0, 10);
  try { localStorage.setItem(RECENTS_KEY, JSON.stringify(list)); } catch (e) { /* ignore */ }
  if (getMe().authenticated) refreshMe();
});

const tripRow = (t, extra = "") => `<li class="trip" data-start="${esc(t.start)}" data-finish="${esc(t.finish)}" data-params="${esc(JSON.stringify(t.params || {}))}" tabindex="0">
  <div><b>${esc(t.name)}</b><small>${num(t.distance_miles, 0)} mi · ${t.stops} stops · ${money(t.total_fuel_cost)}${t.savings ? ` · <span class="save">saved ${money(t.savings, 0)}</span>` : ""}</small></div>${extra}</li>`;

const searchBox = `<input type="search" class="trip-search" id="trip-search" placeholder="Search trips by city…" aria-label="Search trips">`;
function wireSearch(panel) {
  const box = panel.querySelector("#trip-search");
  box?.addEventListener("input", () => {
    const q = box.value.trim().toLowerCase();
    panel.querySelectorAll("li.trip").forEach((li) => { li.hidden = Boolean(q) && !li.textContent.toLowerCase().includes(q); });
  });
}

async function renderTrips() {
  const panel = $("#panel-trips");
  const me = getMe();
  if (!me.authenticated) {
    const r = recents();
    panel.innerHTML = `<h2>Trips</h2>${guestCta("Sign in to save trips and keep your planning history across devices.")}${searchBox}
      <div class="section-title">Recent on this device</div>
      <ol class="trips">${r.length ? r.map((x) => tripRow({ name: x.label, start: x.params.start, finish: x.params.finish, params: x.params, distance_miles: x.miles, stops: x.stops, total_fuel_cost: x.cost })).join("") : '<li class="muted">Nothing yet.</li>'}</ol>`;
    wireCta(panel);
    wireTrips(panel);
    wireSearch(panel);
    return;
  }
  panel.innerHTML = `<h2>Trips</h2><div class="sk" style="height:120px;margin-top:12px"></div>`;
  const [saved, hist] = await Promise.all([api("/api/v1/trips/"), api("/api/v1/history/")]);
  const savedRows = saved.ok ? saved.body : [];
  const histRows = hist.ok ? hist.body : [];
  panel.innerHTML = `<h2>Trips</h2>${searchBox}
    <div class="section-title">Saved <small>${savedRows.length}</small></div>
    <ol class="trips" id="saved-list">${savedRows.length ? savedRows.map((t) => tripRow(t, `<div class="row-actions">
        <button type="button" class="icon-sm ${t.pinned ? "on" : ""}" data-pin="${t.id}" aria-pressed="${t.pinned}" aria-label="${t.pinned ? "Unpin" : "Pin"} ${esc(t.name)}" title="Pin">★</button>
        <button type="button" class="icon-sm" data-del="${t.id}" aria-label="Delete ${esc(t.name)}" title="Delete">✕</button></div>`)).join("")
      : '<li class="muted">No saved trips. Plan a route and press “★ Save trip”.</li>'}</ol>
    <div class="section-title">History <small>${histRows.length ? `<button type="button" class="link" id="clear-hist">Clear</button>` : ""}</small></div>
    <ol class="trips">${histRows.length ? histRows.map((h) => tripRow({ name: `${h.start_label} → ${h.finish_label}`, start: h.start, finish: h.finish, distance_miles: h.distance_miles, stops: h.stops, total_fuel_cost: h.total_fuel_cost, savings: h.savings }, `<time>${ago(h.created)}</time>`)).join("") : '<li class="muted">Trips you plan while signed in appear here.</li>'}</ol>`;
  wireTrips(panel);
  wireSearch(panel);
  panel.querySelectorAll("[data-pin]").forEach((b) => b.addEventListener("click", async (e) => {
    e.stopPropagation();
    await api(`/api/v1/trips/${b.dataset.pin}/`, { method: "PATCH", data: { pinned: b.getAttribute("aria-pressed") !== "true" } });
    renderTrips();
  }));
  panel.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async (e) => {
    e.stopPropagation();
    if (!confirm("Delete this saved trip?")) return;
    await api(`/api/v1/trips/${b.dataset.del}/`, { method: "DELETE" });
    toast("Trip deleted", "", "info", 2000);
    renderTrips();
  }));
  $("#clear-hist")?.addEventListener("click", async () => {
    if (!confirm("Clear your planning history? Saved trips are kept.")) return;
    await api("/api/v1/history/", { method: "DELETE" });
    renderTrips();
  });
}
function wireTrips(panel) {
  const go = (li) => {
    if (!li?.dataset.start) return;
    showTab("plan");
    store.planWith({ ...JSON.parse(li.dataset.params || "{}"), start: li.dataset.start, finish: li.dataset.finish });
  };
  panel.querySelectorAll(".trip").forEach((li) => {
    li.addEventListener("click", () => go(li));
    li.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === li) go(li); });
  });
}
window.addEventListener("fr:trips-changed", () => { if (current() === "trips") renderTrips(); });

// ---------------------------------------------------------------- garage
async function renderGarage() {
  const panel = $("#panel-garage");
  if (!getMe().authenticated) {
    panel.innerHTML = `<h2>Garage</h2>${guestCta("Save your own vehicles (MPG and tank range) and pick them in one click when planning.")}`;
    wireCta(panel);
    return;
  }
  const { ok, body } = await api("/api/v1/vehicles/");
  const list = ok ? body : [];
  panel.innerHTML = `<h2>Garage</h2>
    <p class="muted" style="font-size:14px;margin:4px 0 14px">Vehicles appear in the planner's Vehicle menu.</p>
    <ol class="trips">${list.length ? list.map((v) => `<li class="vehicle"><span class="veh-ic" aria-hidden="true">🚚</span><div><b>${esc(v.name)}</b><small>${num(v.mpg, 1)} mpg · ${num(v.max_range_miles)} mi range · ${num(v.max_range_miles / v.mpg, 0)} gal tank</small></div>
      <div class="row-actions"><button type="button" class="btn btn-sm" data-use="${v.id}">Use</button><button type="button" class="icon-sm" data-del="${v.id}" aria-label="Delete ${esc(v.name)}">✕</button></div></li>`).join("") : '<li class="muted">No vehicles yet.</li>'}</ol>
    <form class="glass add-veh" id="add-veh" novalidate>
      <div class="section-title" style="margin-top:0">Add a vehicle</div>
      <div class="field"><label class="lbl-row" for="v-name"><span class="lbl">Name</span></label><input class="input" id="v-name" required maxlength="60" placeholder="e.g. Unit 42 · Freightliner"></div>
      <div class="adv-grid" style="padding:0">
        <div class="field"><label class="lbl-row" for="v-mpg"><span class="lbl">MPG</span></label><input class="input" id="v-mpg" type="number" min="1" max="150" step="0.1" value="7" required></div>
        <div class="field"><label class="lbl-row" for="v-range"><span class="lbl">Range (mi)</span></label><input class="input" id="v-range" type="number" min="50" max="3000" step="10" value="900" required></div>
      </div>
      <button class="btn btn-sm btn-accent" type="submit">Add to garage</button>
    </form>`;
  $("#add-veh").addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = { name: $("#v-name").value.trim(), mpg: Number($("#v-mpg").value), max_range_miles: Number($("#v-range").value) };
    if (!data.name) return $("#v-name").focus();
    const res = await api("/api/v1/vehicles/", { method: "POST", data });
    if (!res.ok) return toast("Couldn't add vehicle", Object.values(res.body.error?.details || {}).flat().join(" ") || res.body.error?.message, "error");
    toast("Vehicle added", data.name, "success", 2000);
    window.dispatchEvent(new Event("fr:garage-changed"));
    renderGarage();
  });
  panel.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Delete this vehicle?")) return;
    await api(`/api/v1/vehicles/${b.dataset.del}/`, { method: "DELETE" });
    window.dispatchEvent(new Event("fr:garage-changed"));
    renderGarage();
  }));
  panel.querySelectorAll("[data-use]").forEach((b) => b.addEventListener("click", () => {
    const sel = $("#vehicle");
    sel.value = `g-${b.dataset.use}`;
    sel.dispatchEvent(new Event("change"));
    showTab("plan");
    toast("Vehicle selected", "Plan a route to use it.", "info", 2000);
  }));
}

// ---------------------------------------------------------------- account
function renderAccount() {
  const panel = $("#panel-account");
  const me = getMe();
  if (!me.authenticated) {
    panel.innerHTML = `<h2>Account</h2>
      <ul class="perks"><li><b>★ Saved trips</b> re-plan any route in one tap</li><li><b>🚚 Garage</b> your own vehicles and ranges</li><li><b>🕘 History</b> every trip you plan, on any device</li><li><b>🔑 API token</b> call the API from scripts</li></ul>
      ${guestCta("It's free. Your email is only used to sign in.")}`;
    wireCta(panel);
    return;
  }
  const s = me.stats;
  panel.innerHTML = `
    <div class="profile glass"><span class="avatar lg" aria-hidden="true">${esc(me.name.slice(0, 1).toUpperCase())}</span><div><b>${esc(me.name)}</b><small>${esc(me.email)} · since ${ago(me.joined)}</small></div></div>
    <div class="section-title">Your stats</div>
    <div class="stat-grid">
      <div class="glass"><b>${num(s.trips_planned)}</b><small>trips planned</small></div>
      <div class="glass"><b>${num(s.miles_planned)}</b><small>miles planned</small></div>
      <div class="glass"><b>${money(s.fuel_cost, 0)}</b><small>fuel planned</small></div>
      <div class="glass"><b class="save">${money(s.savings_vs_naive, 0)}</b><small>saved vs. naive</small></div>
      <div class="glass"><b>${num(s.saved_trips)}</b><small>saved trips</small></div>
      <div class="glass"><b>${num(s.vehicles)}</b><small>vehicles</small></div>
    </div>
    <div class="section-title">API token <small>${me.has_token ? "active" : "none"}</small></div>
    <div class="glass token-box">
      <p class="hint" style="margin-top:0">Use the API from scripts with <code class="mono">Authorization: Token …</code>. The token is shown once.</p>
      <div id="token-out"></div>
      <div class="actions"><button class="btn btn-sm btn-accent" type="button" id="token-new">${me.has_token ? "Rotate token" : "Create token"}</button>${me.has_token ? '<button class="btn btn-sm" type="button" id="token-del">Revoke</button>' : ""}</div>
    </div>
    <div class="actions" style="margin-top:22px"><button class="btn btn-sm" type="button" id="sign-out">Sign out</button></div>`;
  $("#token-new").addEventListener("click", async () => {
    if (me.has_token && !confirm("Rotate the token? The old one stops working immediately.")) return;
    const { ok, body } = await api("/api/v1/auth/token/", { method: "POST", data: {} });
    if (!ok) return toast("Couldn't create token", body.error?.message || "", "error");
    me.has_token = true; // no refreshMe() here: re-rendering would hide the one-time token
    $("#token-new").textContent = "Rotate token";
    $("#token-out").innerHTML = `<div class="token"><code class="mono" id="token-val">${esc(body.token)}</code><button class="btn btn-sm" type="button" id="token-copy">Copy</button></div>
      <pre class="mono curl">curl -H "Authorization: Token ${esc(body.token)}" \\\n  "${location.origin}/api/v1/route/?start=Chicago,IL&amp;finish=Miami,FL"</pre>`;
    $("#token-copy").addEventListener("click", () => navigator.clipboard.writeText(body.token).then(() => toast("Token copied", "", "success", 1500)));
  });
  $("#token-del")?.addEventListener("click", async () => {
    if (!confirm("Revoke your API token?")) return;
    await api("/api/v1/auth/token/", { method: "DELETE" });
    await refreshMe();
    toast("Token revoked", "", "info", 2000);
  });
  $("#sign-out").addEventListener("click", logout);
}

const q = new URLSearchParams(location.search);
if (q.get("tab")) showTab(q.get("tab"));

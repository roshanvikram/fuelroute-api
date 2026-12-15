// Dashboard: KPIs, quick plan, getting-started checklist, spend chart, recent/pinned, market, live feed.
import { $, api, esc, money, num, PRESETS } from "./common.js";
import { ago, planUrl, barChart } from "./appkit.js";

const flag = (k) => { try { return localStorage.getItem(k) === "1"; } catch (e) { return false; } };
const hour = new Date().getHours();
const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

async function load() {
  const [me, hist, trips, veh, ins] = await Promise.all([
    api("/api/v1/auth/me/"), api("/api/v1/history/"), api("/api/v1/trips/"), api("/api/v1/vehicles/"), api("/api/v1/insights/"),
  ]);
  if (!me.ok || !me.body.authenticated) return;
  const m = me.body;
  const s = m.stats;
  document.querySelector(".app-head h1").textContent = `${greet}, ${m.name.split(" ")[0]}`;
  document.querySelector(".app-head p").textContent = m.demo
    ? "You're in the shared demo account: explore freely, then create your own account to keep trips private."
    : "Here's your planning at a glance.";
  $("#head-actions").innerHTML = `<a class="btn btn-primary" href="/app/plan/">+ New route</a><a class="btn" href="/app/plan/?tab=live">● Live trip</a>`;

  const avgPerMile = s.miles_planned ? s.fuel_cost / s.miles_planned : 0;
  $("#kpis").innerHTML = [
    ["Routes planned", num(s.trips_planned), `${num(s.saved_trips)} saved`, "violet"],
    ["Miles planned", num(s.miles_planned, 0), avgPerMile ? `${money(avgPerMile, 3)} fuel / mile` : "plan a route to start", "cyan"],
    ["Fuel priced", money(s.fuel_cost, 0), "across all your plans", "amber"],
    ["Saved vs. naive", money(s.savings_vs_naive, 0), "vs. filling up whenever low", "green"],
  ].map(([k, v, sub, c]) => `<div class="kpi glass ${c}"><small>${k}</small><b>${v}</b><span>${sub}</span></div>`).join("");

  // quick plan
  const vehicles = veh.ok ? veh.body : [];
  $("#qp-vehicle").insertAdjacentHTML("beforeend", vehicles.map((v) => `<option value="${v.id}">${esc(v.name)} · ${v.mpg} mpg · ${num(v.max_range_miles)} mi</option>`).join(""));
  $("#quick-plan").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = vehicles.find((x) => String(x.id) === $("#qp-vehicle").value);
    location.href = planUrl($("#qp-start").value.trim(), $("#qp-finish").value.trim(), v ? { mpg: v.mpg, max_range_miles: v.max_range_miles } : {});
  });
  $("#qp-chips").innerHTML = PRESETS.slice(0, 4).map(([a, b]) => `<a class="chip" href="${planUrl(a, b)}">${esc(a)} → ${esc(b)}</a>`).join("");

  // checklist
  const steps = [
    ["Plan your first route", s.trips_planned > 0, "/app/plan/"],
    ["Save a trip", s.saved_trips > 0, "/app/plan/"],
    ["Add a vehicle to your fleet", s.vehicles > 0, "/app/fleet/"],
    ["Watch a live trip", flag("fr-live-used"), "/app/plan/?tab=live"],
    ["Compare stop strategies", flag("fr-compared"), "/app/plan/"],
    ["Create an API token", m.has_token, "/app/developers/"],
  ];
  const done = steps.filter((x) => x[1]).length;
  $("#gs-count").textContent = `${done}/${steps.length}`;
  $("#checklist").innerHTML = steps.map(([t, ok, href]) => `<li class="${ok ? "done" : ""}"><span class="tick" aria-hidden="true">${ok ? "✓" : ""}</span>${ok ? `<s>${t}</s>` : `<a href="${href}">${t}</a>`}<span class="sr-only">${ok ? "(done)" : "(to do)"}</span></li>`).join("")
    + `<li class="progress-li"><div class="meter"><i style="width:${(100 * done) / steps.length}%"></i></div></li>`;

  // spend chart
  const h = hist.ok ? hist.body.slice(0, 20).reverse() : [];
  const st = (lbl) => (lbl.split(",").pop() || lbl).trim().slice(0, 2).toUpperCase();
  const city = (lbl) => lbl.split(",")[0].trim();
  if (h.length) {
    const total = h.reduce((a, x) => a + x.total_fuel_cost, 0);
    const miles = h.reduce((a, x) => a + x.distance_miles, 0);
    const hi = h.reduce((a, x) => (x.total_fuel_cost > a.total_fuel_cost ? x : a));
    $("#spark").insertAdjacentHTML("beforebegin", `<div class="cc-sum">
      <div><small>Total</small><b>${money(total, 0)}</b></div>
      <div><small>Average per route</small><b>${money(total / h.length, 0)}</b></div>
      <div><small>Fuel per mile</small><b>${money(total / miles, 3)}</b></div>
      <div><small>Most expensive</small><b>${esc(city(hi.start_label))} → ${esc(city(hi.finish_label))}</b></div></div>`);
  }
  barChart($("#spark"), h.map((x) => ({ ...x, value: x.total_fuel_cost })), {
    fmt: (v) => money(v, 0),
    tick: (v) => money(v, 0),
    x: (d) => `${st(d.start_label)}→${st(d.finish_label)}`,
    label: (d) => `${d.start_label} → ${d.finish_label} · ${num(d.distance_miles, 0)} mi · ${d.stops} stops · ${ago(d.created)}`,
    xEvery: h.length > 12 ? 2 : 1,
    highlightLast: true,
  });

  const row = (t, href, sub) => `<li><a href="${href}"><b>${esc(t)}</b><small>${sub}</small></a></li>`;
  $("#recent").innerHTML = (hist.ok ? hist.body.slice(0, 5) : []).map((x) => row(`${x.start_label} → ${x.finish_label}`, planUrl(x.start, x.finish), `${num(x.distance_miles, 0)} mi · ${money(x.total_fuel_cost)} · ${ago(x.created)}`)).join("")
    || '<li class="muted">No routes yet. Try a quick plan above.</li>';
  const pins = (trips.ok ? trips.body : []).filter((t) => t.pinned).slice(0, 5);
  $("#pinned").innerHTML = pins.map((t) => row(t.name, planUrl(t.start, t.finish, t.params), t.total_fuel_cost ? `${num(t.distance_miles, 0)} mi · ${money(t.total_fuel_cost)}` : "tap to plan")).join("")
    || '<li class="muted">Pin trips with ★ in Trips & history.</li>';

  if (ins.ok) {
    const st = ins.body.states;
    $("#market").innerHTML = `<div class="market-top"><div><small>National average</small><b>${money(ins.body.national.avg, 3)}</b></div><div><small>Median</small><b>${money(ins.body.national.median, 3)}</b></div></div>
      <ol class="rank">${st.slice(0, 3).map((x) => `<li><span>${x.state}</span><i style="width:${(100 * x.avg) / st.at(-1).avg}%"></i><b>${money(x.avg, 3)}</b></li>`).join("")}
      <li class="sep">…</li><li class="hi"><span>${st.at(-1).state}</span><i style="width:100%"></i><b>${money(st.at(-1).avg, 3)}</b></li></ol>`;
  }
}

async function feed() {
  const { ok, body } = await api("/api/v1/live/activity/");
  if (!ok) return;
  $("#feed").innerHTML = body.recent.slice(0, 6).map((r) => `<li><span><b>${esc(r.start_label)} → ${esc(r.finish_label)}</b><small>${num(r.distance_miles, 0)} mi · ${money(r.total_fuel_cost)} · ${ago(r.created)}</small></span></li>`).join("") || '<li class="muted">Quiet right now.</li>';
}

load();
feed();
setInterval(() => { if (!document.hidden) feed(); }, 15000);

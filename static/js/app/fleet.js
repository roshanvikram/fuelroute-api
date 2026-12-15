// Fleet: vehicles, annual fuel budget per vehicle, and a route comparison across the whole fleet.
import { $, api, esc, money, num, toast } from "./common.js";
import { planUrl } from "./appkit.js";

let vehicles = [];
let natAvg = 3.41;
const CO2 = 10.18;

function renderList() {
  $("#v-count").textContent = vehicles.length ? `${vehicles.length}` : "";
  $("#v-list").innerHTML = vehicles.map((v) => `<li class="v-row"><span class="v-ic" aria-hidden="true">🚚</span><span><b>${esc(v.name)}</b><small>${v.mpg} mpg · ${num(v.max_range_miles)} mi range · ${num(v.max_range_miles / v.mpg, 0)} gal tank</small></span>
    <button type="button" class="icon-sm" data-del="${v.id}" aria-label="Delete ${esc(v.name)}">✕</button></li>`).join("")
    || '<li class="muted">No vehicles yet. Add your first below.</li>';
  budget();
}
function budget() {
  const miles = Number($("#fa-miles").value);
  $("#fa-miles-out").textContent = num(miles);
  const list = vehicles.length ? vehicles : [{ name: "Default truck", mpg: 10 }];
  const rows = list.map((v) => ({ v, gal: miles / v.mpg })).sort((a, b) => a.gal - b.gal);
  $("#fa-out").innerHTML = `<table class="data compact"><thead><tr><th scope="col">Vehicle</th><th scope="col" class="num">Gallons</th><th scope="col" class="num">Fuel / yr</th><th scope="col" class="num">CO₂</th></tr></thead><tbody>
    ${rows.map(({ v, gal }) => `<tr><td>${esc(v.name)}</td><td class="num">${num(gal, 0)}</td><td class="num">${money(gal * natAvg, 0)}</td><td class="num">${num((gal * CO2) / 1000, 1)} t</td></tr>`).join("")}</tbody></table>
    <p class="hint">At the national average of ${money(natAvg, 3)}/gal. Smart stops typically cut this by buying below average.</p>`;
}

$("#v-list").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-del]");
  if (!b) return;
  const v = vehicles.find((x) => String(x.id) === b.dataset.del);
  if (!confirm(`Delete ${v.name}?`)) return;
  const r = await api(`/api/v1/vehicles/${v.id}/`, { method: "DELETE" });
  if (r.ok) { vehicles = vehicles.filter((x) => x !== v); renderList(); }
});
$("#v-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = { name: $("#v-name").value.trim(), mpg: Number($("#v-mpg").value), max_range_miles: Number($("#v-range").value) };
  const { ok, body } = await api("/api/v1/vehicles/", { method: "POST", data });
  if (!ok) { toast("Couldn't add vehicle", Object.values(body.error?.details || {}).flat().join(" ") || body.error?.message, "error"); return; }
  vehicles.push(body);
  e.target.reset();
  renderList();
  toast("Vehicle added", body.name, "success", 1800);
});
$("#fa-miles").addEventListener("input", budget);

$("#fc-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const start = $("#fc-start").value.trim();
  const finish = $("#fc-finish").value.trim();
  const list = vehicles.length ? vehicles : [{ name: "Default truck", mpg: 10, max_range_miles: 500 }];
  $("#fc-out").innerHTML = `<div class="sk" style="height:${50 + 40 * list.length}px"></div>`;
  const runs = await Promise.all(list.map((v) => api("/api/v1/route/", { method: "POST", data: { start, finish, mpg: v.mpg, max_range_miles: v.max_range_miles, history: false } })));
  const err = runs.find((r) => !r.ok);
  if (err && runs.every((r) => !r.ok)) { $("#fc-out").innerHTML = `<p class="form-error">${esc(err.body.error?.message || "Couldn't plan that route.")}</p>`; return; }
  const rows = runs.map((r, i) => ({ v: list[i], r })).filter((x) => x.r.ok).sort((a, b) => a.r.body.summary.total_fuel_cost - b.r.body.summary.total_fuel_cost);
  const best = rows[0].r.body.summary.total_fuel_cost;
  const miles = rows[0].r.body.route.distance_miles;
  $("#fc-out").innerHTML = `<p class="hint">${esc(rows[0].r.body.route.start.label)} → ${esc(rows[0].r.body.route.finish.label)} · ${num(miles, 0)} mi</p>
    <table class="data"><thead><tr><th scope="col">Vehicle</th><th scope="col" class="num">Stops</th><th scope="col" class="num">Fuel</th><th scope="col" class="num">Per mile</th><th scope="col" class="num">CO₂</th><th scope="col" class="num">vs. best</th><th scope="col"><span class="sr-only">Open</span></th></tr></thead><tbody>
    ${rows.map(({ v, r }, i) => { const s = r.body.summary; return `<tr class="${i === 0 ? "best-row" : ""}"><td><b>${esc(v.name)}</b>${i === 0 ? ' <span class="pill">cheapest</span>' : ""}</td><td class="num">${s.number_of_stops}</td><td class="num">${money(s.total_fuel_cost)}</td><td class="num">${money(s.total_fuel_cost / miles, 3)}</td><td class="num">${num((s.fuel_consumed_gallons * CO2) / 1000, 2)} t</td><td class="num">${i === 0 ? "—" : "+" + money(s.total_fuel_cost - best)}</td><td><a class="link" href="${planUrl(start, finish, { mpg: v.mpg, max_range_miles: v.max_range_miles })}">Open</a></td></tr>`; }).join("")}
    </tbody></table>${runs.some((r) => !r.ok) ? '<p class="hint">Some vehicles could not make the trip (range too short for a gap between stations).</p>' : ""}`;
});

$("#head-actions").innerHTML = `<a class="btn" href="/app/plan/">Open planner</a>`;
const [v, ins] = await Promise.all([api("/api/v1/vehicles/"), api("/api/v1/stats/")]);
vehicles = v.ok ? v.body : [];
if (ins.ok) natAvg = ins.body.avg_price;
renderList();

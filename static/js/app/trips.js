// Trips & history: saved trips and every planned route, with search, sort, pin, delete and CSV export.
import { $, api, esc, money, num, toast } from "./common.js";
import { ago, planUrl, download, toCsv } from "./appkit.js";

let saved = [];
let history = [];
const kind = () => document.querySelector('input[name="kind"]:checked').value;

const norm = (t, k) => (k === "saved"
  ? { id: t.id, name: t.name, start: t.start, finish: t.finish, params: t.params, miles: t.distance_miles, stops: t.stops, cost: t.total_fuel_cost, savings: t.savings, created: t.created, pinned: t.pinned }
  : { name: `${t.start_label} → ${t.finish_label}`, start: t.start, finish: t.finish, params: {}, miles: t.distance_miles, stops: t.stops, cost: t.total_fuel_cost, savings: t.savings, created: t.created });

function rows() {
  const k = kind();
  const q = $("#t-search").value.trim().toLowerCase();
  const by = $("#t-sort").value;
  const list = (k === "saved" ? saved : history).map((t) => norm(t, k)).filter((t) => !q || t.name.toLowerCase().includes(q));
  const key = { date: (t) => -new Date(t.created), cost: (t) => -t.cost, miles: (t) => -t.miles, savings: (t) => -t.savings }[by];
  list.sort((a, b) => (k === "saved" && by === "date" ? (b.pinned - a.pinned) : 0) || key(a) - key(b));
  return list;
}

function render() {
  const list = rows();
  const k = kind();
  $("#t-table tbody").innerHTML = list.map((t) => `<tr>
      <td><a href="${planUrl(t.start, t.finish, t.params)}"><b>${t.pinned ? "★ " : ""}${esc(t.name)}</b></a></td>
      <td class="num">${t.miles ? num(t.miles, 0) : "—"}</td><td class="num">${t.miles ? t.stops : "—"}</td>
      <td class="num">${t.cost ? money(t.cost) : "—"}</td><td class="num save">${t.savings ? money(t.savings) : "—"}</td>
      <td>${ago(t.created)}</td>
      <td class="row-actions">${k === "saved" ? `<button type="button" class="icon-sm ${t.pinned ? "on" : ""}" data-pin="${t.id}" aria-pressed="${t.pinned}" aria-label="${t.pinned ? "Unpin" : "Pin"} ${esc(t.name)}">★</button><button type="button" class="icon-sm" data-del="${t.id}" aria-label="Delete ${esc(t.name)}">✕</button>` : `<a class="link" href="${planUrl(t.start, t.finish)}">Plan again</a>`}</td>
    </tr>`).join("") || `<tr><td colspan="7" class="muted">${k === "saved" ? "No saved trips yet: plan a route and press ★ Save trip." : "Nothing here yet: every route you plan is logged."}</td></tr>`;
  const all = list.filter((t) => t.miles);
  const tot = (f) => all.reduce((a, t) => a + f(t), 0);
  $("#trip-summary").innerHTML = [
    ["Trips", num(list.length)], ["Miles", num(tot((t) => t.miles), 0)], ["Fuel", money(tot((t) => t.cost), 0)],
    ["Saved vs. naive", money(tot((t) => t.savings), 0)], ["Avg. fuel / mile", tot((t) => t.miles) ? money(tot((t) => t.cost) / tot((t) => t.miles), 3) : "—"],
  ].map(([k2, v]) => `<div class="kpi glass"><small>${k2}</small><b>${v}</b></div>`).join("");
}

$("#t-table").addEventListener("click", async (e) => {
  const pin = e.target.closest("[data-pin]");
  const del = e.target.closest("[data-del]");
  if (pin) {
    const t = saved.find((x) => String(x.id) === pin.dataset.pin);
    const r = await api(`/api/v1/trips/${t.id}/`, { method: "PATCH", data: { pinned: !t.pinned } });
    if (r.ok) { t.pinned = !t.pinned; render(); }
  } else if (del) {
    const t = saved.find((x) => String(x.id) === del.dataset.del);
    if (!confirm(`Delete “${t.name}”?`)) return;
    const r = await api(`/api/v1/trips/${t.id}/`, { method: "DELETE" });
    if (r.ok) { saved = saved.filter((x) => x !== t); render(); toast("Trip deleted", "", "info", 1800); }
  }
});
["t-search", "t-sort"].forEach((id) => $("#" + id).addEventListener("input", render));
document.querySelectorAll('input[name="kind"]').forEach((i) => i.addEventListener("change", render));
$("#t-csv").addEventListener("click", () => {
  const list = rows();
  download(`fuelroute-${kind()}.csv`, toCsv(["route", "start", "finish", "miles", "stops", "fuel_cost", "savings", "created"],
    list.map((t) => [t.name, t.start, t.finish, t.miles, t.stops, t.cost, t.savings, t.created])), "text/csv");
});
$("#head-actions").innerHTML = `<a class="btn btn-primary" href="/app/plan/">+ New route</a>`;

const [s, h] = await Promise.all([api("/api/v1/trips/"), api("/api/v1/history/")]);
saved = s.ok ? s.body : [];
history = h.ok ? h.body : [];
render();

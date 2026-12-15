// Landing page: live dataset numbers, savings estimate, activity feed, one-click demo.
import { $, api, esc, money, num, toast } from "./common.js";

async function demo(e) {
  const btn = e.currentTarget;
  btn.disabled = true;
  const { ok, body } = await api("/api/v1/auth/demo/", { method: "POST", data: {} });
  if (!ok) { btn.disabled = false; toast("Couldn't open the demo", body.error?.message || "Try again in a minute.", "error"); return; }
  location.href = "/app/";
}
$("#land-demo").addEventListener("click", demo);
$("#land-demo-2").addEventListener("click", demo);

// ---- numbers from the dataset
let avg = 3.41;
let p25 = 3.2;
Promise.all([api("/api/v1/stats/"), api("/api/v1/insights/")]).then(([st, ins]) => {
  if (st.ok) {
    $("#stat-stations").textContent = num(st.body.stations);
    $("#stat-states").textContent = num(st.body.states);
  }
  if (ins.ok) {
    const n = ins.body.national;
    avg = n.avg;
    $("#stat-spread").textContent = money(n.spread_cheapest_vs_priciest_state);
    // 25th percentile from the histogram (linear inside the bin)
    const h = ins.body.histogram;
    const total = h.reduce((a, b) => a + b.count, 0);
    let acc = 0;
    for (const b of h) {
      if (acc + b.count >= total / 4) { p25 = b.from + ((total / 4 - acc) / b.count) * (b.to - b.from); break; }
      acc += b.count;
    }
  }
  calc();
});

// ---- savings estimate
const ids = ["c-miles", "c-mpg", "c-trucks"];
function calc() {
  const miles = Number($("#c-miles").value);
  const mpg = Number($("#c-mpg").value);
  const trucks = Number($("#c-trucks").value);
  $("#c-miles-out").textContent = num(miles);
  $("#c-mpg-out").textContent = `${mpg} mpg`;
  $("#c-trucks-out").textContent = num(trucks);
  const gallons = (miles * 52 * trucks) / mpg;
  $("#c-save").textContent = money(gallons * Math.max(0, avg - p25), 0);
  $("#c-note").textContent = `${num(gallons, 0)} gallons a year × ${money(avg - p25, 3)}/gal: buying at the cheapest quarter of stations (≤ ${money(p25, 2)}) instead of the national average (${money(avg, 2)}). An estimate from the price data, not a guarantee.`;
}
ids.forEach((id) => $("#" + id).addEventListener("input", calc));
calc();

// ---- live feed
function ago(iso) {
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
async function feed() {
  const { ok, body } = await api("/api/v1/live/activity/");
  const el = $("#land-feed");
  if (!ok) return;
  const t = body.today;
  el.innerHTML = `<div class="feed-totals"><div><b>${num(t.plans)}</b><small>routes today</small></div><div><b>${num(t.miles, 0)}</b><small>miles planned</small></div><div><b>${money(t.savings, 0)}</b><small>saved vs. naive fill-ups</small></div></div>
    <ol class="feed-list">${body.recent.length ? body.recent.map((r) => `<li><span class="live-dot on"></span><b>${esc(r.start_label)} → ${esc(r.finish_label)}</b><span>${num(r.distance_miles, 0)} mi · ${r.stops} stops · ${money(r.total_fuel_cost)}</span><time>${ago(r.created)}</time></li>`).join("") : '<li class="muted">Quiet right now. Be the first: try the demo.</li>'}</ol>`;
}
feed();
setInterval(() => { if (!document.hidden) feed(); }, 15000);

$("#copy-curl").addEventListener("click", async (e) => {
  const b = e.currentTarget;
  try { await navigator.clipboard.writeText($("#curl").textContent); b.textContent = "Copied"; } catch (err) { /* blocked */ }
});

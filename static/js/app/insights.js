// Price insights: state ranking, histogram, state compare, cheapest stations.
import { $, api, esc, money, num } from "./common.js";
import { barChart, planUrl } from "./appkit.js";

const { ok, body } = await api("/api/v1/insights/");
if (!ok) throw new Error("insights unavailable");
const { national: n, states, histogram, cheapest } = body;

$("#ins-kpis").innerHTML = [
  ["National average", money(n.avg, 3), "per gallon", "violet"],
  ["Median", money(n.median, 3), "half the stops are cheaper", "cyan"],
  ["Cheapest state", `${states[0].state} · ${money(states[0].avg, 3)}`, `${num(states[0].stations)} stations`, "green"],
  ["State gap", money(n.spread_cheapest_vs_priciest_state, 3), `${states[0].state} vs. ${states.at(-1).state} per gallon`, "amber"],
].map(([k, v, s, c]) => `<div class="kpi glass ${c}"><small>${k}</small><b>${v}</b><span>${s}</span></div>`).join("");

// ---- state ranking (horizontal bars, one hue; axis starts at the cheapest state's minimum so differences read)
const lo = Math.floor(Math.min(...states.map((s) => s.avg)) * 10) / 10 - 0.1;
const hi = Math.max(...states.map((s) => s.avg));
function drawStates() {
  const q = $("#st-filter").value.trim().toUpperCase();
  const list = states.filter((s) => !q || q.split(/[\s,]+/).some((t) => t && s.state.startsWith(t)));
  $("#state-chart").innerHTML = list.map((s, i) => `<div class="hbar" tabindex="0" title="${s.state}: avg ${money(s.avg, 3)} · range ${money(s.min, 3)}–${money(s.max, 3)} · ${s.stations} stations">
      <span class="hb-k">${s.state}</span><span class="hb-track"><i style="width:${(100 * (s.avg - lo)) / (hi - lo)}%"></i></span><b>${money(s.avg, 3)}</b>${i === 0 && !q ? '<em>cheapest</em>' : ""}</div>`).join("")
    || '<p class="hint">No states match.</p>';
  $("#state-table").innerHTML = `<table class="data compact"><thead><tr><th scope="col">State</th><th scope="col" class="num">Avg</th><th scope="col" class="num">Min</th><th scope="col" class="num">Max</th><th scope="col" class="num">Stations</th></tr></thead><tbody>${list.map((s) => `<tr><td>${s.state}</td><td class="num">${money(s.avg, 3)}</td><td class="num">${money(s.min, 3)}</td><td class="num">${money(s.max, 3)}</td><td class="num">${s.stations}</td></tr>`).join("")}</tbody></table>`;
}
$("#st-filter").addEventListener("input", drawStates);
$("#st-table-toggle").addEventListener("click", (e) => {
  const show = $("#state-table").hidden;
  $("#state-table").hidden = !show;
  $("#state-chart").hidden = show;
  e.currentTarget.textContent = show ? "Show as chart" : "Show as table";
  e.currentTarget.setAttribute("aria-pressed", String(show));
});
drawStates();
$("#state-chart").insertAdjacentHTML("beforebegin", `<p class="hint">Bars start at ${money(lo, 2)}, not $0, so the differences between states are visible.</p>`);

// ---- histogram
barChart($("#histo"), histogram.map((b) => ({ value: b.count, label: `${money(b.from)}–${money(b.to)}` })), { fmt: (v) => `${num(v)} stations`, height: 150 });
$("#histo").insertAdjacentHTML("beforeend", `<div class="axis-row"><span>${money(histogram[0].from)}</span><span>${money(histogram.at(-1).to)}</span></div>`);

// ---- compare two states
const opts = states.map((s) => `<option value="${s.state}">${s.state} · ${money(s.avg, 3)}</option>`).join("");
$("#cmp-a").innerHTML = opts;
$("#cmp-b").innerHTML = opts;
$("#cmp-a").value = states[0].state;
$("#cmp-b").value = states.at(-1).state;
function compare() {
  const a = states.find((s) => s.state === $("#cmp-a").value);
  const b = states.find((s) => s.state === $("#cmp-b").value);
  const d = b.avg - a.avg;
  const cheaper = d >= 0 ? a : b;
  $("#cmp-out").innerHTML = `<div class="cmp-big"><b>${money(Math.abs(d), 3)}</b><span>per gallon cheaper in <strong>${cheaper.state}</strong></span></div>
    <ul class="cmp-list"><li>${money((Math.abs(d) * 1000) / 10)} per 1,000 miles at 10 mpg</li><li>${money((Math.abs(d) * 1000) / 6.5)} per 1,000 miles for a 6.5 mpg semi</li><li>${money(Math.abs(d) * 150)} on a 150-gallon fill-up</li></ul>`;
}
["cmp-a", "cmp-b"].forEach((id) => $("#" + id).addEventListener("change", compare));
compare();

// ---- cheapest stations
$("#cheap-table tbody").innerHTML = cheapest.map((s, i) => `<tr><td>${i + 1}</td><td>${esc(s.name)}</td><td>${esc(s.city)}, ${s.state}</td><td class="num save">${money(s.price, 3)}</td>
  <td><a class="link" href="${planUrl("", `${s.lat},${s.lon}`)}" title="Open the planner with this stop as the destination">Route here</a> · <a class="link" href="/app/stations/?state=${s.state}">Map</a></td></tr>`).join("");

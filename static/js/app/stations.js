// Station explorer: all stations on a clustered map, filters, top-20 cheapest table.
import { $, api, esc, money, num, priceColor, baseTiles, toast } from "./common.js";

const L = window.L;
const map = L.map("emap", { zoomControl: true, minZoom: 3 }).setView([38.5, -96], 4);
let tiles = baseTiles(L).addTo(map);
window.addEventListener("themechange", () => { map.removeLayer(tiles); tiles = baseTiles(L).addTo(map); });

let all = [];
let lo = 0, hi = 1;
// percentile bounds keep a few outliers from washing out the color scale
const pct = (sorted, p) => sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];

const clusters = L.markerClusterGroup({
  showCoverageOnHover: false,
  maxClusterRadius: 50,
  chunkedLoading: true,
  iconCreateFunction(c) {
    const kids = c.getAllChildMarkers();
    const avg = kids.reduce((s, m) => s + m.options.price, 0) / kids.length;
    const n = kids.length;
    const size = n < 20 ? 34 : n < 200 ? 42 : 52;
    return L.divIcon({
      className: "",
      html: `<div class="cluster" style="width:${size}px;height:${size}px;background:${priceColor(avg, lo, hi)}" title="${n} stations, avg ${money(avg, 3)}">${n}</div>`,
      iconSize: [size, size],
    });
  },
}).addTo(map);

function render() {
  const state = $("#f-state").value;
  const maxPrice = Number($("#f-price").value);
  const anyPrice = maxPrice >= 6;
  $("#f-price-out").textContent = anyPrice ? "any" : money(maxPrice, 2);
  const rows = all.filter((r) => (!state || r.state === state) && (anyPrice || r.price <= maxPrice));

  clusters.clearLayers();
  clusters.addLayers(rows.map((r) => L.marker([r.lat, r.lon], {
    price: r.price,
    icon: L.divIcon({ className: "", html: `<div class="st-dot" style="background:${priceColor(r.price, lo, hi)}"></div>`, iconSize: [10, 10] }),
  }).bindPopup(`<b>${esc(r.name)}</b><br>${esc(r.city)}, ${esc(r.state)}<br><span style="color:${priceColor(r.price, lo, hi)}">●</span> ${money(r.price, 3)}/gal`)));

  $("#f-count").textContent = `${num(rows.length)} of ${num(all.length)} stations`;
  $("#s-n").textContent = num(rows.length);
  $("#s-avg").textContent = rows.length ? money(rows.reduce((s, r) => s + r.price, 0) / rows.length, 3) : "—";
  $("#cheap-scope").textContent = state ? `in ${state}` : "nationwide";

  const cheapest = [...rows].sort((a, b) => a.price - b.price).slice(0, 20);
  $("#cheap").innerHTML = cheapest.map((r, i) => `<tr data-id="${r.id}" tabindex="0">
      <td class="muted">${i + 1}</td><td>${esc(r.name)}</td><td class="muted">${esc(r.city)}, ${esc(r.state)}</td>
      <td class="num"><span style="color:${priceColor(r.price, lo, hi)}">●</span> <b>${money(r.price, 3)}</b></td></tr>`).join("")
    || `<tr><td colspan="4" class="muted">No stations match these filters.</td></tr>`;

  if (rows.length && state) map.fitBounds(L.latLngBounds(rows.map((r) => [r.lat, r.lon])), { padding: [30, 30], maxZoom: 9 });
}

function zoomTo(id) {
  const r = all.find((x) => x.id === Number(id));
  if (!r) return;
  const m = clusters.getLayers().find((x) => x.getLatLng().lat === r.lat && x.getLatLng().lng === r.lon);
  if (m) clusters.zoomToShowLayer(m, () => m.openPopup());
  $("#emap").scrollIntoView({ behavior: "smooth", block: "center" });
}

async function init() {
  const { ok, body } = await api("/api/v1/stations/points/");
  if (!ok) { toast("Couldn't load stations", body.error?.message || "", "error"); return; }
  const f = body.fields;
  all = body.rows.map((row) => Object.fromEntries(f.map((k, i) => [k, row[i]])));
  const sorted = all.map((r) => r.price).sort((a, b) => a - b);
  lo = pct(sorted, 0.05);
  hi = pct(sorted, 0.95);
  $("#lg-lo").textContent = money(lo, 2);
  $("#lg-hi").textContent = money(hi, 2);
  const states = [...new Set(all.map((r) => r.state))].sort();
  $("#f-state").insertAdjacentHTML("beforeend", states.map((s) => `<option>${s}</option>`).join(""));
  const q = new URLSearchParams(location.search);
  if (q.get("state")) $("#f-state").value = q.get("state").toUpperCase();
  render();
}

$("#f-state").addEventListener("change", () => {
  const s = $("#f-state").value;
  history.replaceState(null, "", s ? `?state=${s}` : location.pathname);
  if (!s) map.setView([38.5, -96], 4);
  render();
});
let t = 0;
$("#f-price").addEventListener("input", () => { clearTimeout(t); t = setTimeout(render, 120); });
$("#filters").addEventListener("submit", (e) => e.preventDefault());
$("#cheap").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) zoomTo(tr.dataset.id); });
$("#cheap").addEventListener("keydown", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr && e.key === "Enter") zoomTo(tr.dataset.id); });
init();

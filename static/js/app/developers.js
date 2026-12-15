// Developers: API token, endpoint list, code samples and a live request playground.
import { $, api, esc } from "./common.js";

const origin = location.origin;
let token = null;
const me = (await api("/api/v1/auth/me/")).body;

function tokenBox() {
  if (me.demo) {
    $("#token-box").innerHTML = `<p class="muted">The shared demo account can't create API tokens. <a class="link" href="/signup/">Create your own free account</a> to get one. The public endpoints below work without a token.</p>`;
    return;
  }
  $("#token-box").innerHTML = `${token ? `<p class="hint">Copy it now: it won't be shown again.</p><div class="token"><code id="tk">${esc(token)}</code><button type="button" class="btn btn-sm" id="tk-copy">Copy</button></div>` : `<p class="muted">${me.has_token ? "You have an active token. Rotating it invalidates the old one immediately." : "No token yet."}</p>`}
    <div class="actions"><button type="button" class="btn btn-sm btn-accent" id="tk-new">${me.has_token ? "Rotate token" : "Create token"}</button>${me.has_token ? '<button type="button" class="btn btn-sm" id="tk-del">Revoke</button>' : ""}</div>`;
  $("#tk-new").addEventListener("click", async () => {
    if (me.has_token && !confirm("Rotate the token? Scripts using the old one stop working.")) return;
    const { ok, body } = await api("/api/v1/auth/token/", { method: "POST", data: {} });
    if (ok) { token = body.token; me.has_token = true; tokenBox(); snippet(); }
  });
  $("#tk-del")?.addEventListener("click", async () => {
    if (!confirm("Revoke your token?")) return;
    await api("/api/v1/auth/token/", { method: "DELETE" });
    token = null; me.has_token = false; tokenBox(); snippet();
  });
  $("#tk-copy")?.addEventListener("click", () => navigator.clipboard?.writeText(token));
}

const ENDPOINTS = [
  ["GET/POST", "/api/v1/route/", "Plan a route with optimal fuel stops"],
  ["GET", "/api/v1/route/map/", "Printable HTML map of a plan"],
  ["GET", "/api/v1/live/trip/", "Server-Sent Events replay of a trip"],
  ["GET", "/api/v1/stations/", "Stations, filter by state / price"],
  ["GET", "/api/v1/insights/", "Prices by state, histogram, cheapest"],
  ["GET", "/api/v1/places/", "US place autocomplete"],
  ["GET", "/api/v1/trips/", "Your saved trips (token)"],
  ["GET", "/api/v1/vehicles/", "Your fleet (token)"],
  ["GET", "/api/v1/history/", "Your planning history (token)"],
];
$("#endpoints").innerHTML = `<tbody>${ENDPOINTS.map(([m, p, d]) => `<tr><td><span class="pill">${m}</span></td><td><code>${p}</code></td><td class="muted">${d}</td></tr>`).join("")}</tbody>`;

function snippet() {
  const lang = document.querySelector('input[name="lang"]:checked').value;
  const tk = token || "YOUR_TOKEN";
  const auth = me.demo ? "" : tk;
  const s = {
    curl: `curl -X POST ${origin}/api/v1/route/ \\\n  -H "Content-Type: application/json" \\\n${auth ? `  -H "Authorization: Token ${auth}" \\\n` : ""}  -d '{"start": "Chicago, IL", "finish": "Miami, FL", "mpg": 7}'`,
    python: `import requests\n\nr = requests.post(\n    "${origin}/api/v1/route/",\n    json={"start": "Chicago, IL", "finish": "Miami, FL", "mpg": 7},\n${auth ? `    headers={"Authorization": "Token ${auth}"},\n` : ""}    timeout=30,\n)\nplan = r.json()\nprint(plan["summary"]["total_fuel_cost"])\nfor stop in plan["fuel_stops"]:\n    print(stop["order"], stop["name"], stop["price_per_gallon"])`,
    js: `const r = await fetch("${origin}/api/v1/route/", {\n  method: "POST",\n  headers: { "Content-Type": "application/json"${auth ? `, Authorization: "Token ${auth}"` : ""} },\n  body: JSON.stringify({ start: "Chicago, IL", finish: "Miami, FL", mpg: 7 }),\n});\nconst plan = await r.json();\nconsole.log(plan.summary.total_fuel_cost, plan.fuel_stops.length);`,
  }[lang];
  $("#snippet").textContent = s;
  $("#snip-lang").textContent = { curl: "curl", python: "Python (requests)", js: "JavaScript (fetch)" }[lang];
}
document.querySelectorAll('input[name="lang"]').forEach((i) => i.addEventListener("change", snippet));
$("#snip-copy").addEventListener("click", async (e) => {
  const b = e.currentTarget;
  try { await navigator.clipboard.writeText($("#snippet").textContent); b.textContent = "Copied"; setTimeout(() => { b.textContent = "Copy"; }, 1200); } catch (err) { /* blocked */ }
});

$("#pg-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const start = $("#pg-start").value.trim();
  const finish = $("#pg-finish").value.trim();
  const method = $("#pg-method").value;
  $("#pg-out").textContent = "…";
  const t0 = performance.now();
  const r = method === "GET"
    ? await api(`/api/v1/route/?${new URLSearchParams({ start, finish, history: "false" })}`)
    : await api("/api/v1/route/", { method: "POST", data: { start, finish, history: false } });
  const ms = performance.now() - t0;
  const body = { ...r.body };
  if (body.route?.polyline) body.route = { ...body.route, polyline: body.route.polyline.slice(0, 60) + "…", geojson: "(trimmed for display)" };
  $("#pg-meta").innerHTML = `<span class="pill ${r.ok ? "ok" : "bad"}">${r.ok ? "200 OK" : "error"}</span><span>${method} /api/v1/route/</span><span>${Math.round(ms)} ms round trip</span>${r.body.meta ? `<span>server ${r.body.meta.compute_ms ?? "?"} ms</span>` : ""}`;
  $("#pg-out").textContent = JSON.stringify(body, null, 2);
});

tokenBox();
snippet();

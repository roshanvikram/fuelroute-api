// Small helpers shared by the app pages.
import { esc } from "./common.js";

export function ago(iso) {
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)} d ago`;
  return new Date(iso).toLocaleDateString();
}

/** Planner URL for a route, with optional planner parameters. */
export function planUrl(start, finish, params = {}) {
  const q = new URLSearchParams({ start, finish });
  for (const [k, v] of Object.entries(params || {})) if (v !== "" && v != null && !["start", "finish", "history"].includes(k)) q.set(k, v);
  return `/app/plan/?${q}`;
}

export function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function toCsv(head, rows) {
  const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  return [head.map(q).join(","), ...rows.map((r) => r.map(q).join(","))].join("\n");
}

/** Single-series vertical bar chart (SVG) with per-bar hover tooltip via <title> and a floating label. */
export function barChart(el, data, { fmt = String, height = 160, label = (d) => d.label } = {}) {
  if (!data.length) { el.innerHTML = '<p class="hint">Nothing to chart yet.</p>'; return; }
  const max = Math.max(...data.map((d) => d.value)) || 1;
  const w = 100 / data.length;
  el.innerHTML = `<svg viewBox="0 0 100 ${height}" preserveAspectRatio="none" class="vbars" role="img" aria-label="Bar chart">
    ${[0.25, 0.5, 0.75].map((g) => `<line x1="0" x2="100" y1="${height - g * (height - 8)}" y2="${height - g * (height - 8)}" class="grid"/>`).join("")}
    ${data.map((d, i) => {
      const h = Math.max(1.5, (d.value / max) * (height - 8));
      return `<rect class="bar" x="${i * w + w * 0.14}" width="${w * 0.72}" y="${height - h}" height="${h}" rx="0.8" data-i="${i}"><title>${esc(label(d))}: ${esc(fmt(d.value))}</title></rect>`;
    }).join("")}
  </svg><div class="chart-tip" hidden></div>`;
  const tip = el.querySelector(".chart-tip");
  el.querySelector("svg").addEventListener("mousemove", (e) => {
    const r = e.target.closest("rect.bar");
    if (!r) { tip.hidden = true; return; }
    const d = data[r.dataset.i];
    tip.innerHTML = `<b>${esc(fmt(d.value))}</b><span>${esc(label(d))}</span>`;
    const box = el.getBoundingClientRect();
    tip.style.left = `${Math.min(box.width - 160, Math.max(0, e.clientX - box.left - 80))}px`;
    tip.hidden = false;
  });
  el.querySelector("svg").addEventListener("mouseleave", () => { tip.hidden = true; });
}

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

/** A "nice" axis maximum: the next 1 / 2 / 2.5 / 5 × 10^k at or above v. */
function niceMax(v) {
  if (v <= 0) return 1;
  const k = 10 ** Math.floor(Math.log10(v));
  return [1, 2, 2.5, 5, 10].map((m) => m * k).find((m) => m >= v);
}

/**
 * Single-series column chart in plain HTML (crisp at any width): a y-axis with 4 gridlines,
 * columns capped at `maxBar` px wide so a few data points don't turn into slabs, value labels
 * when there are few columns (otherwise only the highest), x labels, and a hover tooltip.
 * Options: fmt(value) for values, tick(value) for the axis, x(d) short label, label(d) tooltip,
 * xEvery (label every nth column), highlightLast (accent the most recent column).
 */
export function barChart(el, data, { fmt = String, tick = fmt, x = () => "", label = (d) => d.label, height = 180, maxBar = 44, xEvery = 1, highlightLast = false } = {}) {
  if (!data.length) { el.innerHTML = '<p class="hint cc-empty">Nothing to chart yet.</p>'; return; }
  const top = niceMax(Math.max(...data.map((d) => d.value)));
  const maxV = Math.max(...data.map((d) => d.value));
  const showAll = data.length <= 10;
  const ticks = [1, 0.75, 0.5, 0.25, 0];
  el.innerHTML = `<div class="cc" style="--h:${height}px;--max-bar:${maxBar}px">
    <div class="cc-y" aria-hidden="true">${ticks.map((t) => `<span>${esc(tick(top * t))}</span>`).join("")}</div>
    <div class="cc-plot">
      <div class="cc-grid" aria-hidden="true">${ticks.map(() => "<i></i>").join("")}</div>
      <div class="cc-cols" role="list">${data.map((d, i) => {
        const pct = (100 * d.value) / top;
        const cls = [highlightLast && i === data.length - 1 ? "last" : "", d.value === maxV ? "max" : ""].join(" ");
        const val = showAll || d.value === maxV ? `<b class="cc-val">${esc(fmt(d.value))}</b>` : "";
        return `<div class="cc-col ${cls}" role="listitem" tabindex="0" data-i="${i}" aria-label="${esc(label(d))}: ${esc(fmt(d.value))}">
          <div class="cc-bar" style="height:${Math.max(pct, 1.5)}%">${val}</div></div>`;
      }).join("")}</div>
    </div>
    <div></div>
    <div class="cc-x" aria-hidden="true">${data.map((d, i) => `<span>${i % xEvery === 0 ? esc(x(d, i)) : ""}</span>`).join("")}</div>
  </div><div class="chart-tip" hidden></div>`;
  const tip = el.querySelector(".chart-tip");
  const show = (col) => {
    if (!col) { tip.hidden = true; return; }
    const d = data[col.dataset.i];
    tip.innerHTML = `<b>${esc(fmt(d.value))}</b><span>${esc(label(d))}</span>`;
    const box = el.getBoundingClientRect();
    const c = col.getBoundingClientRect();
    tip.style.left = `${Math.min(box.width - 190, Math.max(0, c.left - box.left + c.width / 2 - 95))}px`;
    tip.hidden = false;
  };
  const cols = el.querySelector(".cc-cols");
  cols.addEventListener("mouseover", (e) => show(e.target.closest(".cc-col")));
  cols.addEventListener("focusin", (e) => show(e.target.closest(".cc-col")));
  cols.addEventListener("mouseleave", () => { tip.hidden = true; });
  cols.addEventListener("focusout", () => { tip.hidden = true; });
}

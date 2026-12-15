// Animated "highway network" background: real station positions as a constellation,
// joined to their nearest neighbours, with light pulses travelling along the links.
// 30 fps cap, paused when the tab is hidden, static under prefers-reduced-motion.

const canvas = document.getElementById("bg-net");
const blobs = document.querySelector(".bg-blobs");
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

// Continental US bounds for an equirectangular projection.
const BOUNDS = { w: -125, e: -66.5, s: 24, n: 49.5 };
const FRAME_MS = 1000 / 30;

let pts = [];
let edges = [];
let pulses = [];
let W = 0, H = 0, dpr = 1;
let raf = 0, last = 0;

function project([lat, lon]) {
  // Fit the US into the viewport, leaving room on the left for the UI.
  const pad = Math.min(W, H) * 0.08;
  const sx = (W - pad * 2) / (BOUNDS.e - BOUNDS.w);
  const sy = (H - pad * 2) / (BOUNDS.n - BOUNDS.s);
  const s = Math.min(sx, sy * 1.25);
  const ox = (W - s * (BOUNDS.e - BOUNDS.w)) / 2;
  const oy = (H - (s / 1.25) * (BOUNDS.n - BOUNDS.s)) / 2;
  return [ox + (lon - BOUNDS.w) * s, oy + (BOUNDS.n - lat) * (s / 1.25)];
}

function buildEdges(raw) {
  // Each point links to its 2 nearest neighbours (O(n^2) once, n ≈ 400).
  const out = new Set();
  raw.forEach((a, i) => {
    const near = raw
      .map((b, j) => [j, (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2])
      .filter(([j]) => j !== i)
      .sort((x, y) => x[1] - y[1])
      .slice(0, 2);
    near.forEach(([j, d]) => { if (d < 12) out.add(i < j ? `${i}-${j}` : `${j}-${i}`); });
  });
  return [...out].map((k) => k.split("-").map(Number));
}

function resize() {
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  W = canvas.clientWidth;
  H = canvas.clientHeight;
  canvas.width = W * dpr;
  canvas.height = H * dpr;
}

function color(alpha) {
  const light = document.documentElement.dataset.theme === "light";
  return light ? `rgba(14,116,144,${alpha})` : `rgba(34,211,238,${alpha})`;
}

function draw(now) {
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const xy = pts.map(project);
  ctx.lineWidth = 0.6;
  ctx.strokeStyle = color(0.12);
  ctx.beginPath();
  for (const [a, b] of edges) { ctx.moveTo(...xy[a]); ctx.lineTo(...xy[b]); }
  ctx.stroke();
  ctx.fillStyle = color(0.45);
  for (const [x, y] of xy) { ctx.fillRect(x - 0.9, y - 0.9, 1.8, 1.8); }
  if (!now) return;
  // pulses: amber "cars" moving along random links
  for (const p of pulses) {
    p.t += p.v;
    if (p.t >= 1) Object.assign(p, newPulse());
    const [a, b] = edges[p.e];
    const x = xy[a][0] + (xy[b][0] - xy[a][0]) * p.t;
    const y = xy[a][1] + (xy[b][1] - xy[a][1]) * p.t;
    const g = ctx.createRadialGradient(x, y, 0, x, y, 6);
    g.addColorStop(0, "rgba(251,191,36,0.9)");
    g.addColorStop(1, "rgba(251,191,36,0)");
    ctx.fillStyle = g;
    ctx.fillRect(x - 6, y - 6, 12, 12);
  }
}

const newPulse = () => ({ e: Math.floor(Math.random() * edges.length), t: 0, v: 0.006 + Math.random() * 0.012 });

function loop(now) {
  raf = requestAnimationFrame(loop);
  if (now - last < FRAME_MS) return;
  last = now;
  draw(now);
}

function start() {
  cancelAnimationFrame(raf);
  if (!pts.length) return;
  if (reduced.matches || document.hidden) { draw(0); return; }
  raf = requestAnimationFrame(loop);
}

async function init() {
  if (!canvas) return;
  resize();
  try {
    const resp = await fetch("/api/v1/stations/points/?sample=400");
    const data = await resp.json();
    pts = data.rows.map((r) => [r[1], r[2]]).filter(([lat, lon]) => lon > BOUNDS.w && lat > BOUNDS.s && lat < BOUNDS.n);
  } catch (e) {
    return; // decorative only
  }
  edges = buildEdges(pts);
  pulses = Array.from({ length: Math.min(28, edges.length) }, newPulse);
  start();
}

window.addEventListener("resize", () => { resize(); if (!raf || reduced.matches) draw(0); });
document.addEventListener("visibilitychange", () => (document.hidden ? cancelAnimationFrame(raf) : start()));
reduced.addEventListener?.("change", start);
window.addEventListener("themechange", () => draw(0));

// Slow parallax of the gradient blobs on pointer move (GPU transform only).
if (blobs && !reduced.matches) {
  let pending = false;
  window.addEventListener("pointermove", (e) => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      blobs.style.setProperty("--px", (e.clientX / innerWidth - 0.5).toFixed(3));
      blobs.style.setProperty("--py", (e.clientY / innerHeight - 0.5).toFixed(3));
      pending = false;
    });
  }, { passive: true });
}

// Defer: decorative work must not compete with first paint.
("requestIdleCallback" in window ? requestIdleCallback : (fn) => setTimeout(fn, 200))(init);

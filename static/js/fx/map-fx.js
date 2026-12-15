// Map effects for Leaflet: self-drawing route with glow, glass pins that pop in,
// and a truck that drives the route once, pausing at each fuel stop.

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Glass pin divIcon. `delay` staggers the pop-in; `best` adds the "Best price" badge. */
export function pinIcon(L, label, { color = "var(--amber)", delay = 0, best = false, cls = "", title = "" } = {}) {
  const badge = best ? `<span class="best">Best price</span>` : "";
  return L.divIcon({
    className: "",
    html: `<div class="pin ${cls}" style="background:${color};--c:${color};--d:${delay}s" role="img" aria-label="${title || label}">${label}${badge}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -14],
  });
}

/** Add the route (glow halo + crisp line) and animate it drawing itself. */
export function drawRoute(L, layer, latlngs, { color = "#22d3ee", duration = 1500 } = {}) {
  const renderer = L.svg({ padding: 0.5 });
  const glow = L.polyline(latlngs, { renderer, color, weight: 12, opacity: 0.22, className: "route-glow", interactive: false }).addTo(layer);
  const line = L.polyline(latlngs, { renderer, color, weight: 4, opacity: 0.95, lineCap: "round", interactive: false }).addTo(layer);
  if (!reduced()) {
    for (const pl of [glow, line]) {
      const path = pl.getElement();
      if (!path?.getTotalLength) continue;
      const len = path.getTotalLength();
      path.style.strokeDasharray = `${len}`;
      path.style.strokeDashoffset = `${len}`;
      const anim = path.animate([{ strokeDashoffset: len }, { strokeDashoffset: 0 }], {
        duration, easing: "cubic-bezier(0.65, 0, 0.35, 1)", fill: "forwards",
      });
      // dasharray must go once done, or zooming (which redraws the path) would clip it
      anim.onfinish = () => { path.style.strokeDasharray = ""; path.style.strokeDashoffset = ""; anim.cancel(); };
    }
  }
  return { line, glow };
}

const TRUCK_SVG = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#22d3ee" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/></svg>`;

/**
 * Drive a truck marker along the route once. `stopFractions` (0..1 of route length)
 * are where it pauses. Returns a cancel function.
 */
export function animateTruck(L, layer, latlngs, stopFractions = [], { duration = 7000, pause = 450 } = {}) {
  if (reduced() || latlngs.length < 2) return () => {};
  const step = Math.max(1, Math.floor(latlngs.length / 700));
  const pts = latlngs.filter((_, i) => i % step === 0).concat([latlngs[latlngs.length - 1]]);
  const marker = L.marker(pts[0], {
    icon: L.divIcon({ className: "", html: `<div class="truck">${TRUCK_SVG}</div>`, iconSize: [34, 34], iconAnchor: [17, 17] }),
    interactive: false, keyboard: false, zIndexOffset: 2000,
  }).addTo(layer);
  const stops = stopFractions.map((f) => Math.round(f * (pts.length - 1))).sort((a, b) => a - b);
  const msPerPt = duration / pts.length;
  let i = 0, nextStop = 0, raf = 0, waitUntil = 0, lastT = 0, cancelled = false;
  const tick = (now) => {
    if (cancelled) return;
    if (!lastT) lastT = now;
    if (now < waitUntil) { raf = requestAnimationFrame(tick); return; }
    const adv = Math.max(1, Math.floor((now - lastT) / msPerPt));
    lastT = now;
    for (let k = 0; k < adv && i < pts.length - 1; k++) {
      i++;
      if (nextStop < stops.length && i >= stops[nextStop]) { nextStop++; waitUntil = now + pause; break; }
    }
    marker.setLatLng(pts[i]);
    if (i < pts.length - 1) raf = requestAnimationFrame(tick);
    else setTimeout(() => layer.hasLayer(marker) && layer.removeLayer(marker), 900);
  };
  // start once the route has finished drawing
  const timer = setTimeout(() => { raf = requestAnimationFrame(tick); }, 1500);
  return () => { cancelled = true; clearTimeout(timer); cancelAnimationFrame(raf); if (layer.hasLayer(marker)) layer.removeLayer(marker); };
}

// Motion & micro-interactions: staggered reveals, letter-by-letter titles, count-ups,
// cursor spotlight on glass cards, magnetic + ripple buttons. All no-ops under reduced motion.

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Fade-up elements marked [data-reveal] as they enter the viewport, staggered by order. */
export function reveal(root = document) {
  const els = [...root.querySelectorAll("[data-reveal]:not(.revealed)")];
  if (reduced() || !("IntersectionObserver" in window)) { els.forEach((el) => el.classList.add("revealed")); return; }
  const io = new IntersectionObserver((entries) => {
    entries.filter((e) => e.isIntersecting).forEach((e, i) => {
      e.target.style.transitionDelay = `${Math.min(i, 8) * 80}ms`;
      e.target.classList.add("revealed");
      io.unobserve(e.target);
    });
  }, { threshold: 0.12 });
  els.forEach((el) => io.observe(el));
}

/** Split an element's text into per-letter spans that animate in. */
export function splitReveal(el, step = 28) {
  if (!el || reduced()) return;
  const text = el.textContent;
  el.setAttribute("aria-label", text);
  el.innerHTML = "";
  let i = 0;
  for (const word of text.split(/(\s+)/)) {
    if (/^\s+$/.test(word)) { el.append(" "); continue; }
    const w = document.createElement("span");
    w.style.display = "inline-block";
    w.setAttribute("aria-hidden", "true");
    for (const ch of word) {
      const s = document.createElement("span");
      s.className = "split-char";
      s.textContent = ch;
      s.style.animationDelay = `${(i++ * step) / 1000}s`;
      w.append(s);
    }
    el.append(w);
  }
}

/** Animate a number from 0 to `to`, formatted by `fmt`. */
export function countUp(el, to, fmt = (v) => Math.round(v).toLocaleString("en-US"), ms = 1100) {
  if (!el) return;
  if (reduced()) { el.textContent = fmt(to); return; }
  const t0 = performance.now();
  const ease = (t) => 1 - Math.pow(1 - t, 3);
  const tick = (now) => {
    const t = Math.min(1, (now - t0) / ms);
    el.textContent = fmt(to * ease(t));
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

// Cursor-following spotlight on .spot elements (sets --mx/--my).
document.addEventListener("pointermove", (e) => {
  const el = e.target.closest?.(".spot");
  if (!el) return;
  const r = el.getBoundingClientRect();
  el.style.setProperty("--mx", `${e.clientX - r.left}px`);
  el.style.setProperty("--my", `${e.clientY - r.top}px`);
}, { passive: true });

// Magnetic hover on [data-magnetic] buttons.
document.addEventListener("pointermove", (e) => {
  if (reduced()) return;
  const btn = e.target.closest?.("[data-magnetic]");
  document.querySelectorAll("[data-magnetic]").forEach((b) => { if (b !== btn) { b.style.removeProperty("--tx"); b.style.removeProperty("--ty"); } });
  if (!btn) return;
  const r = btn.getBoundingClientRect();
  btn.style.setProperty("--tx", `${((e.clientX - r.left) / r.width - 0.5) * 8}px`);
  btn.style.setProperty("--ty", `${((e.clientY - r.top) / r.height - 0.5) * 8}px`);
}, { passive: true });

// Ripple on .btn click.
document.addEventListener("click", (e) => {
  const btn = e.target.closest?.(".btn");
  if (!btn || reduced()) return;
  const r = btn.getBoundingClientRect();
  const size = Math.max(r.width, r.height);
  const s = document.createElement("span");
  s.className = "ripple";
  s.style.cssText = `width:${size}px;height:${size}px;left:${e.clientX - r.left - size / 2}px;top:${e.clientY - r.top - size / 2}px`;
  btn.append(s);
  s.addEventListener("animationend", () => s.remove(), { once: true });
});

reveal();

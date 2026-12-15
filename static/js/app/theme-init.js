// Loaded synchronously in <head>: apply the saved theme before first paint (no flash).
// Light is the default (set on <html>); a saved choice from the toggle wins.
try {
  const t = localStorage.getItem("fr-theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
} catch (e) { /* storage unavailable */ }

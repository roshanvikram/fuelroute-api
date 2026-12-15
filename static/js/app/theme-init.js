// Loaded synchronously in <head>: apply the saved theme before first paint (no flash).
try {
  const t = localStorage.getItem("fr-theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
} catch (e) { /* storage unavailable */ }

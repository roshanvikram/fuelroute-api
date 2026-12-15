// Sign-in / sign-up page: own account or the one-click demo account, then into the app.
import { $, api, toast } from "./common.js";

const form = $("#auth-page-form");
const mode = form.dataset.mode;
const next = form.dataset.next || "/app/";
const err = $("#ap-error");

function errorText(body) {
  const d = body.error?.details;
  if (d && typeof d === "object") {
    const msgs = Object.values(d).flat().filter((x) => typeof x === "string");
    if (msgs.length) return msgs.join(" ");
  }
  return body.error?.message || "Something went wrong. Try again.";
}
function go(body) {
  toast(`Welcome${mode === "login" ? " back" : ""}, ${body.name}`, "Opening your workspace…", "success", 1500);
  location.href = next;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  err.hidden = true;
  const data = { email: $("#ap-email").value.trim(), password: $("#ap-password").value };
  if (!data.email || !data.password) { err.textContent = "Enter your email and password."; err.hidden = false; return; }
  if (mode === "signup") data.name = $("#ap-name").value.trim();
  const btn = $("#ap-submit");
  btn.disabled = true;
  const { ok, body } = await api(`/api/v1/auth/${mode}/`, { method: "POST", data });
  btn.disabled = false;
  if (!ok) { err.textContent = errorText(body); err.hidden = false; return; }
  go(body);
});

$("#demo-go").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  const { ok, body } = await api("/api/v1/auth/demo/", { method: "POST", data: {} });
  btn.disabled = false;
  if (!ok) { err.textContent = errorText(body); err.hidden = false; return; }
  go(body);
});
$("#demo-fill").addEventListener("click", () => {
  if (mode === "signup") { location.href = `/login/?next=${encodeURIComponent(next)}#demo`; return; }
  $("#ap-email").value = $("#demo-email").textContent;
  $("#ap-password").value = $("#demo-password").textContent;
  $("#ap-submit").focus();
});
if (location.hash === "#demo" && mode === "login") $("#demo-fill").click();

document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("#" + b.dataset.copy).textContent); b.textContent = "Copied"; setTimeout(() => { b.textContent = "Copy"; }, 1200); }
  catch (e) { /* clipboard blocked */ }
}));

$("#pw-toggle").addEventListener("click", (e) => {
  const pw = $("#ap-password");
  const show = pw.type === "password";
  pw.type = show ? "text" : "password";
  e.currentTarget.textContent = show ? "Hide" : "Show";
  e.currentTarget.setAttribute("aria-pressed", String(show));
});

// password strength (signup): length + variety; the server enforces Django's validators
$("#ap-password").addEventListener("input", (e) => {
  const bar = $("#pw-bar");
  if (!bar) return;
  const v = e.target.value;
  const score = Math.min(4, (v.length >= 8) + (v.length >= 12) + (/[A-Z]/.test(v) && /[a-z]/.test(v)) + /[^A-Za-z0-9]/.test(v) + /\d/.test(v) - (v.length < 8 ? 1 : 0));
  bar.style.width = `${Math.max(0, score) * 25}%`;
  bar.dataset.score = String(Math.max(0, score));
  $("#pw-hint").textContent = ["Too short: use 8+ characters.", "Weak", "Okay", "Good", "Strong"][Math.max(0, score)];
});

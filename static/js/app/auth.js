// Accounts: current user, sign-in / sign-up modal, navbar chip. Session auth + CSRF.
import { $, api, esc, toast } from "./common.js";

let me = { authenticated: false };
const listeners = new Set();

export const getMe = () => me;
/** Subscribe to auth changes; called immediately with the current state. */
export function onAuth(fn) { listeners.add(fn); fn(me); return () => listeners.delete(fn); }

function setMe(next) {
  me = next;
  renderChip();
  // the app needs a session: if it expired, go back to sign-in
  if (!me.authenticated && document.body.classList.contains("app") && authChecked) location.href = `/login/?next=${encodeURIComponent(location.pathname + location.search)}`;
  listeners.forEach((fn) => fn(me));
}

let authChecked = false;
export async function refreshMe() {
  const { ok, body } = await api("/api/v1/auth/me/");
  authChecked = true;
  if (ok) setMe(body);
  return me;
}

export async function logout() {
  await api("/api/v1/auth/logout/", { method: "POST", data: {} });
  authChecked = false;
  setMe({ authenticated: false });
  location.href = "/";
}

/** Open the modal; resolves true once the user is signed in. */
let pending = null;
export function requireLogin(reason = "") {
  if (me.authenticated) return Promise.resolve(true);
  openModal("login", reason);
  return new Promise((resolve) => { pending = resolve; });
}

// ---------------------------------------------------------------- navbar chip
function initials(name) { return (name || "?").trim().slice(0, 1).toUpperCase(); }
function renderChip() {
  const btn = $("#account-btn");
  if (!btn || btn.classList.contains("rail-user")) return; // app shell renders its own user card
  if (me.authenticated) {
    btn.innerHTML = `<span class="avatar" aria-hidden="true">${esc(initials(me.name))}</span><span class="label">Open app</span>`;
    btn.setAttribute("aria-label", `Account: ${me.name}`);
  } else {
    btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg><span class="label">Sign in</span>`;
    btn.setAttribute("aria-label", "Sign in");
  }
}

// ---------------------------------------------------------------- modal
const modal = $("#auth-modal");
let mode = "login";
let lastFocus = null;

function openModal(m = "login", reason = "") {
  if (!modal) return;
  lastFocus = document.activeElement;
  setMode(m);
  $("#auth-reason").textContent = reason;
  $("#auth-reason").hidden = !reason;
  $("#auth-error").hidden = true;
  modal.classList.add("open");
  setTimeout(() => $("#auth-email").focus(), 30);
}
function closeModal() {
  modal.classList.remove("open");
  if (pending) { pending(me.authenticated); pending = null; }
  lastFocus?.focus?.();
}
function setMode(m) {
  mode = m;
  $("#auth-title").textContent = m === "login" ? "Welcome back" : "Create your account";
  $("#auth-name-row").hidden = m === "login";
  $("#auth-submit").textContent = m === "login" ? "Sign in" : "Create account";
  $("#auth-password").autocomplete = m === "login" ? "current-password" : "new-password";
  $("#auth-switch").innerHTML = m === "login"
    ? `New here? <button type="button" class="link" data-mode="signup">Create an account</button>`
    : `Already have an account? <button type="button" class="link" data-mode="login">Sign in</button>`;
}

function errorText(body) {
  const err = body.error || {};
  const d = err.details;
  if (d && typeof d === "object") {
    const msgs = Object.values(d).flat().filter((x) => typeof x === "string");
    if (msgs.length) return msgs.join(" ");
  }
  return err.message || "Something went wrong.";
}

if (modal) {
  $("#auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = { email: $("#auth-email").value.trim(), password: $("#auth-password").value };
    if (mode === "signup") data.name = $("#auth-name").value.trim();
    const btn = $("#auth-submit");
    btn.disabled = true;
    const { ok, body } = await api(`/api/v1/auth/${mode}/`, { method: "POST", data });
    btn.disabled = false;
    if (!ok) {
      $("#auth-error").textContent = errorText(body);
      $("#auth-error").hidden = false;
      return;
    }
    $("#auth-password").value = "";
    setMe(body);
    toast(mode === "login" ? `Welcome back, ${body.name}` : `Welcome, ${body.name}!`, "Trips you plan are now saved to your history.", "success", 3500);
    closeModal();
  });
  $("#auth-switch").addEventListener("click", (e) => { const b = e.target.closest("[data-mode]"); if (b) setMode(b.dataset.mode); });
  $("#auth-close").addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => { if (e.target === modal) closeModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && modal.classList.contains("open")) closeModal(); });
}

$("#account-btn")?.addEventListener("click", (e) => {
  if (e.currentTarget.tagName === "A") return; // app shell: a plain link to settings
  if (!me.authenticated) { location.href = `/login/?next=${encodeURIComponent(location.pathname)}`; return; }
  location.href = "/app/";
});

window.addEventListener("fr:open-auth", (e) => openModal(e.detail || "login"));
renderChip();
refreshMe();

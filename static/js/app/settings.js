// Settings: profile, password, preferences, data export, account deletion.
import { $, api, toast, MAP_STYLES, mapStyle } from "./common.js";

const me = (await api("/api/v1/auth/me/")).body;
const errText = (b) => Object.values(b.error?.details || {}).flat().join(" ") || b.error?.message || "Something went wrong.";

$("#pf-name").value = me.name;
$("#pf-email").value = me.email;
if (me.demo) {
  document.querySelectorAll("#pf-form input, #pf-form button, #pw-form input, #pw-form button, #del-form input, #del-form button").forEach((el) => { el.disabled = true; });
  $("#pf-form").insertAdjacentHTML("beforebegin", '<p class="hint">The shared demo account is read-only here. <a class="link" href="/signup/">Create your own account</a> to change these.</p>');
}

$("#pf-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const { ok, body } = await api("/api/v1/auth/me/", { method: "PATCH", data: { name: $("#pf-name").value.trim() } });
  if (!ok) return toast("Couldn't save", errText(body), "error");
  toast("Profile saved", "", "success", 1800);
  document.querySelector(".rail-user b").textContent = body.name;
  document.querySelector(".rail-user .avatar").textContent = body.name.slice(0, 1).toUpperCase();
});

$("#pw-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const { ok, body } = await api("/api/v1/auth/password/", { method: "POST", data: { old_password: $("#pw-old").value, new_password: $("#pw-new").value } });
  if (!ok) return toast("Password not changed", errText(body), "error");
  e.target.reset();
  toast("Password changed", "Other devices have been signed out.", "success");
});

// ---- preferences (this browser)
const get = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
const set = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } };
const sel = (id, label, options, value) => `<label class="pref"><span>${label}</span><select class="input" id="${id}">${Object.entries(options).map(([k, v]) => `<option value="${k}" ${k === value ? "selected" : ""}>${v}</option>`).join("")}</select></label>`;
$("#prefs").innerHTML = [
  sel("pr-theme", "Theme", { light: "Light", dark: "Dark" }, document.documentElement.dataset.theme),
  sel("pr-map", "Map style", MAP_STYLES, mapStyle()),
  sel("pr-speed", "Live trip speed", { 10: "10×", 25: "25×", 60: "60×", 120: "120×" }, get("fr-live-speed", "25")),
  sel("pr-voice", "Live voice announcements", { 0: "Off", 1: "On" }, get("fr-live-voice", "0")),
].join("");
$("#pr-theme").addEventListener("change", (e) => { if (e.target.value !== document.documentElement.dataset.theme) $("#theme-btn").click(); });
$("#pr-map").addEventListener("change", (e) => set("fr-map-style", e.target.value));
$("#pr-speed").addEventListener("change", (e) => set("fr-live-speed", e.target.value));
$("#pr-voice").addEventListener("change", (e) => set("fr-live-voice", e.target.value));
$("#prefs").addEventListener("change", () => toast("Preference saved", "", "success", 1200));

// ---- data export
$("#export-all").addEventListener("click", async () => {
  const [v, t, h] = await Promise.all([api("/api/v1/vehicles/"), api("/api/v1/trips/"), api("/api/v1/history/")]);
  const data = { exported: new Date().toISOString(), account: { email: me.email, name: me.name, joined: me.joined, stats: me.stats }, vehicles: v.body, saved_trips: t.body, history: h.body };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = "fuelroute-my-data.json";
  a.click();
});

// ---- delete account
$("#del-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!confirm("Permanently delete your account and all its data? This cannot be undone.")) return;
  const { ok, body } = await api("/api/v1/auth/me/", { method: "DELETE", data: { password: $("#del-pw").value } });
  if (!ok) return toast("Account not deleted", errText(body), "error");
  location.href = "/";
});

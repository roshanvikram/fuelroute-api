// App shell: navigation rail (drawer on phones), sign out, and shared small helpers for app pages.
import { $ } from "./common.js";
import { logout } from "./auth.js";

const rail = $("#rail");
const scrim = $("#rail-scrim");
const openBtn = $("#rail-open");
function setOpen(open) {
  rail.classList.toggle("open", open);
  scrim.hidden = !open;
  openBtn.setAttribute("aria-expanded", String(open));
  if (open) rail.querySelector("a[aria-current], a")?.focus();
}
openBtn?.addEventListener("click", () => setOpen(!rail.classList.contains("open")));
scrim?.addEventListener("click", () => setOpen(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && rail?.classList.contains("open")) setOpen(false); });

$("#signout-btn")?.addEventListener("click", () => logout());

// "Live trip" link is current when the planner is showing its Live tab
const live = rail?.querySelector("[data-live]");
if (live && location.pathname === "/app/plan/" && new URLSearchParams(location.search).get("tab") === "live") {
  rail.querySelector('[aria-current="page"]')?.removeAttribute("aria-current");
  live.setAttribute("aria-current", "page");
}

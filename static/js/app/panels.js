// Planner modes: Plan and Live share the map. Trips, fleet and account have their own app pages.
import { $, $$ } from "./common.js";
import { emit } from "./state.js";
import { reveal } from "../fx/motion.js";

const tabs = $$('[role="tab"][data-tab]');

export function showTab(name) {
  if (!tabs.some((t) => t.dataset.tab === name)) name = "plan";
  tabs.forEach((t) => {
    const on = t.dataset.tab === name;
    t.setAttribute("aria-selected", String(on));
    t.tabIndex = on ? 0 : -1;
    $("#panel-" + t.dataset.tab).hidden = !on;
  });
  $("#sidebar-scroll").scrollTop = 0;
  if (innerWidth <= 720) $("#sidebar").style.setProperty("--sheet-h", `${Math.round(innerHeight * 0.62)}px`);
  emit("tab", name);
  reveal($("#panel-" + name));
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => showTab(t.dataset.tab));
  t.addEventListener("keydown", (e) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const next = tabs[(i + d + tabs.length) % tabs.length];
    next.focus();
    showTab(next.dataset.tab);
  });
});
window.addEventListener("fr:tab", (e) => showTab(e.detail));

const q = new URLSearchParams(location.search);
if (q.get("tab")) showTab(q.get("tab"));

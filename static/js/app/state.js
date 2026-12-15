// Shared state + event bus between the planner modules (planner, tools, live, panels).
//   events: "plan" {plan, params} · "clear" · "tab" (name)
export const store = {
  plan: null, // last successful API response
  params: null, // form params that produced it
  map: null, // Leaflet map
  layer: null, // route layer group (cleared on each plan)
  planWith: null, // (params) => Promise: fill the form and plan
  fitRoute: null,
};
const bus = new EventTarget();
export const on = (name, fn) => bus.addEventListener(name, (e) => fn(e.detail));
export const emit = (name, detail) => bus.dispatchEvent(new CustomEvent(name, { detail }));

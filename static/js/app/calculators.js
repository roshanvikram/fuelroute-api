// Calculators: trip cost, detour break-even, tank range, unit converter, idle cost. All client-side.
import { $, money, num } from "./common.js";

const CALCS = [
  {
    id: "trip", title: "Trip fuel cost", icon: "⛽",
    fields: [["miles", "Distance (mi)", 1200], ["mpg", "Fuel economy (mpg)", 7], ["price", "Price ($/gal)", 3.41]],
    out: ({ miles, mpg, price }) => [[money((miles / mpg) * price), "fuel cost"], [`${num(miles / mpg, 1)} gal`, "needed"], [money(price / mpg, 3), "per mile"]],
  },
  {
    id: "detour", title: "Is the detour worth it?", icon: "↪",
    fields: [["save", "Cheaper by (¢/gal)", 20], ["gal", "Gallons you'll buy", 120], ["extra", "Extra miles (round trip)", 8], ["mpg", "Fuel economy (mpg)", 7], ["price", "Price ($/gal)", 3.41], ["wage", "Driver cost ($/h)", 30], ["mph", "Detour speed (mph)", 35]],
    out: ({ save, gal, extra, mpg, price, wage, mph }) => {
      const gain = (save / 100) * gal;
      const cost = (extra / mpg) * price + (extra / mph) * wage;
      const net = gain - cost;
      return [[money(net), net >= 0 ? "net gain ✓ worth it" : "net loss ✗ skip it"], [money(gain), "saved on fuel"], [money(cost), "detour cost (fuel + time)"]];
    },
  },
  {
    id: "range", title: "Tank range", icon: "🛢",
    fields: [["tank", "Tank size (gal)", 150], ["mpg", "Fuel economy (mpg)", 6.5], ["reserve", "Reserve to keep (%)", 10]],
    out: ({ tank, mpg, reserve }) => [[`${num(tank * mpg * (1 - reserve / 100), 0)} mi`, "usable range"], [`${num(tank * mpg, 0)} mi`, "full tank to empty"], [`${num((tank * reserve) / 100, 0)} gal`, "reserve"]],
  },
  {
    id: "units", title: "Fuel economy converter", icon: "⇄",
    fields: [["mpg", "US mpg", 10]],
    out: ({ mpg }) => [[`${num(235.215 / mpg, 2)}`, "L/100 km"], [`${num(mpg * 0.425144, 2)}`, "km/L"], [`${num(mpg * 1.20095, 2)}`, "UK mpg"]],
  },
  {
    id: "idle", title: "Idling cost", icon: "⏱",
    fields: [["hours", "Idle hours per day", 6], ["gph", "Idle burn (gal/h)", 0.8], ["days", "Days per year", 250], ["price", "Price ($/gal)", 3.41]],
    out: ({ hours, gph, days, price }) => [[money(hours * gph * days * price, 0), "per year"], [`${num(hours * gph * days, 0)} gal`, "burned idling"], [`${num((hours * gph * days * 10.18) / 1000, 1)} t`, "CO₂"]],
  },
  {
    id: "split", title: "Cost per load", icon: "📦",
    fields: [["fuel", "Fuel for the trip ($)", 393], ["other", "Tolls + other ($)", 60], ["rate", "Rate you charge ($)", 2400], ["miles", "Loaded miles", 1344]],
    out: ({ fuel, other, rate, miles }) => [[money(rate - fuel - other), "left after fuel + tolls"], [`${num((100 * fuel) / rate, 1)}%`, "fuel share of the rate"], [money(rate / miles, 2), "revenue per mile"]],
  },
];

$("#calcs").innerHTML = CALCS.map((c) => `<section class="glass box calc-card" id="c-${c.id}" aria-labelledby="c-${c.id}-h">
  <h2 id="c-${c.id}-h"><span class="ci" aria-hidden="true">${c.icon}</span>${c.title}</h2>
  <div class="calc-fields">${c.fields.map(([k, label, v]) => `<label><span>${label}</span><input class="input" type="number" step="any" min="0" data-k="${k}" value="${v}"></label>`).join("")}</div>
  <div class="calc-res" aria-live="polite"></div></section>`).join("");

for (const c of CALCS) {
  const root = $(`#c-${c.id}`);
  const run = () => {
    const vals = Object.fromEntries([...root.querySelectorAll("input")].map((i) => [i.dataset.k, Number(i.value) || 0]));
    const zeroDiv = ["mpg", "mph", "rate", "miles"].some((k) => k in vals && vals[k] === 0);
    root.querySelector(".calc-res").innerHTML = zeroDiv ? '<p class="hint">Enter values above zero.</p>'
      : c.out(vals).map(([v, l], i) => `<div class="${i === 0 ? "main" : ""}"><b>${v}</b><small>${l}</small></div>`).join("");
  };
  root.addEventListener("input", run);
  run();
}

// Hash router for the single-page app.
import { errorBox } from "./ui.js";

const ROUTES = {
  "": ["Dashboard", () => import("./pages/dashboard.js")],
  predict: ["Alloy predictor", () => import("./pages/predictor.js")],
  compare: ["Compare alloys", () => import("./pages/compare.js")],
  design: ["Inverse design", () => import("./pages/design.js")],
  applications: ["Application suitability", () => import("./pages/applications.js")],
  literature: ["Literature explorer", () => import("./pages/literature.js")],
  experiment: ["Next experiment", () => import("./pages/experiment.js")],
  models: ["Model performance", () => import("./pages/models.js")],
  data: ["Dataset & sources", () => import("./pages/data.js")],
  report: ["Alloy report", () => import("./pages/report.js")],
};

const main = document.getElementById("main");
const rail = document.getElementById("rail");
const menuBtn = document.getElementById("menuBtn");
menuBtn.addEventListener("click", () => { const o = rail.classList.toggle("open"); menuBtn.setAttribute("aria-expanded", String(o)); });

async function route() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, query] = raw.split("?");
  const key = ROUTES[path] ? path : "";
  const [title, loader] = ROUTES[key];
  document.title = `${title} — HEA Discovery AI`;
  document.querySelectorAll(".nav a").forEach((a) => { if (a.getAttribute("href") === `#/${key}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  rail.classList.remove("open");
  main.replaceChildren();
  window.scrollTo(0, 0);
  try {
    const mod = await loader();
    await mod.render(main, new URLSearchParams(query || ""));
  } catch (e) {
    console.error(e);
    main.append(errorBox(`This page could not load: ${e.message}. Check that the API server is running and the models are trained.`));
  }
  main.focus({ preventScroll: true });
}

window.addEventListener("hashchange", route);
route();

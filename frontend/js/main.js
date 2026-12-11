import { api } from "./api.js";
import { initTheme } from "./theme.js";
import { $, $$, esc } from "./util.js";
import * as analyze from "./pages/analyze.js";
import * as run from "./pages/run.js";
import * as history from "./pages/history.js";
import * as samples from "./pages/samples.js";
import * as compare from "./pages/compare.js";
import * as report from "./pages/report.js";

export const app = { health: null, models: [], defaultModel: null };

const routes = [
  { re: /^\/?$/, page: analyze, nav: "analyze" },
  { re: /^\/runs\/([\w-]+)\/report(?:\?(.*))?$/, page: report, nav: "history" },
  { re: /^\/runs\/([\w-]+)$/, page: run, nav: "history" },
  { re: /^\/history$/, page: history, nav: "history" },
  { re: /^\/samples$/, page: samples, nav: "samples" },
  { re: /^\/compare\/([\w-]+)\/report(?:\?(.*))?$/, page: { render: report.renderCompare }, nav: "compare" },
  { re: /^\/compare(?:\/([\w-]+))?$/, page: compare, nav: "compare" },
];

let cleanup = null;

export function setCrumbs(items) {
  $("#crumbs").innerHTML = items.map((it, i) => {
    const last = i === items.length - 1;
    const inner = last ? `<b>${esc(it.label)}</b>` : `<a href="${it.href}">${esc(it.label)}</a>`;
    return (i ? '<span class="sep">/</span>' : "") + inner;
  }).join("");
}

export function go(path) { location.hash = "#" + path; }

async function route() {
  const path = location.hash.replace(/^#/, "") || "/";
  const r = routes.find((x) => x.re.test(path)) || routes[0];
  const params = path.match(r.re)?.slice(1) || [];
  $$(".nav-links a").forEach((a) => a.classList.toggle("active", a.dataset.route === r.nav));
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
  const view = $("#view");
  view.innerHTML = "";
  window.scrollTo(0, 0);
  cleanup = (await r.page.render(view, params)) || null;
}

async function refreshStatus() {
  try { app.health = await api.get("/api/health"); } catch { /* giữ giá trị cũ */ }
}

export async function loadModels() {
  const m = await api.get("/api/models");
  app.models = m.models;
  app.defaultModel = m.default;
  return m;
}

async function init() {
  initTheme($("#btn-theme"));
  $("#btn-tour").addEventListener("click", () => import("./components/tour.js").then((t) => t.startTour(true)));
  await Promise.allSettled([refreshStatus(), loadModels()]);
  setInterval(refreshStatus, 8000);
  window.addEventListener("hashchange", route);
  const bar = $(".topbar");
  window.addEventListener("scroll", () => bar.classList.toggle("scrolled", window.scrollY > 4), { passive: true });
  await route();
  import("./components/tour.js").then((t) => t.startTour(false)).catch(() => {});
}

init();

export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function fmtTime(s, decimals = 1) {
  if (s == null || !isFinite(s)) return "--:--";
  const m = Math.floor(s / 60), r = s - m * 60;
  const sec = decimals ? r.toFixed(decimals).padStart(3 + decimals, "0") : String(Math.floor(r)).padStart(2, "0");
  return `${String(m).padStart(2, "0")}:${sec}`;
}
export const pct = (x, d = 1) => (x == null ? "—" : `${(x * 100).toFixed(d)}%`);
export const num = (x, d = 2) => (x == null ? "—" : Number(x).toFixed(d));
export function fmtDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso), p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function debounce(fn, ms = 200) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

export function toast(msg, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  $("#toasts").append(el);
  setTimeout(() => el.remove(), kind === "error" ? 6000 : 3000);
}

export const tip = (text) => `<span class="tip" data-tip="${esc(text)}"><i class="ic ic-info"></i></span>`;

export function labelPill(label, labelVi) {
  if (!label) return "";
  return `<span class="status ${label === "Normal" ? "" : "danger"}">${esc(labelVi || label)}</span>`;
}

export function download(name, content, type = "application/json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/** Dải thời gian của video: đoạn bất thường thật (ground truth) tô xanh theo tỉ lệ thời lượng.
 *  gt = null: chưa có nhãn, gt = []: video bình thường. */
export function gtStrip(gt, duration) {
  if (gt == null) return `<div class="strip none" title="Chưa có ground truth"></div>`;
  const d = Math.max(duration || 0, 1e-6);
  const segs = gt.map(([s, e]) => `<b style="left:${(s / d) * 100}%;width:${Math.max(((e - s) / d) * 100, 0.6)}%"></b>`).join("");
  const title = gt.length ? gt.map(([s, e]) => `${fmtTime(s, 0)}–${fmtTime(e, 0)}`).join(", ") : "Bình thường toàn video";
  return `<div class="strip" title="${esc(title)}">${segs}</div>`;
}

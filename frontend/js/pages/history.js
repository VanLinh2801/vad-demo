import { api } from "../api.js";
import { app, go, setCrumbs } from "../main.js";
import { Dropdown } from "../components/dropdown.js";
import { renderPager } from "../components/pager.js";
import { $, $$, debounce, esc, fmtDate, fmtTime, gtStrip, labelPill, num, pct, toast } from "../util.js";

const STATUS = { done: ["ok", "Xong"], running: ["warn", "Đang chạy"], queued: ["warn", "Đang chờ"], error: ["danger", "Lỗi"] };
const COLS = 9;

export async function render(view) {
  setCrumbs([{ label: "Lịch sử" }]);
  const f = { q: "", model: "", status: "", gt: "", sort: "-created", page: 0, size: 10 };
  const sel = new Map();   // run_id -> video_id
  let total = 0;
  view.innerHTML = `
    <div class="page-head">
      <div><h1>Lịch sử phân tích</h1><p>Các lần chạy mô hình trên video. Chọn từ hai lần chạy trên cùng video để so sánh.</p></div>
      <div class="row"><button class="btn secondary hidden" id="btn-cmp"><i class="ic ic-compare"></i><span></span></button>
      <a class="btn primary" href="#/">Phân tích video mới</a></div>
    </div>
    <div class="card">
      <div class="toolbar">
        <div class="search"><i class="ic ic-search"></i><input type="text" id="f-q" placeholder="Tìm theo tên video" /></div>
        <div id="f-model" style="width:210px"></div>
        <div id="f-status" style="width:160px"></div>
        <div id="f-gt" style="width:190px"></div>
        <div class="grow"></div>
        <div id="f-sort" style="width:170px"></div>
      </div>
      <div class="card-body flush table-wrap"><table class="table">
        <thead><tr><th style="width:40px"></th><th>Video</th><th>Mô hình</th><th>Trạng thái</th><th class="num">AUC (C)</th><th class="num">AP (C)</th>
          <th class="num">Đoạn cảnh báo</th><th class="num">Xử lý</th><th>Thời điểm</th><th></th></tr></thead>
        <tbody id="rows"><tr><td colspan="${COLS + 1}" class="empty-row">Đang tải…</td></tr></tbody></table></div>
      <div id="pager"></div>
    </div>`;

  async function load() {
    const qs = new URLSearchParams({ sort: f.sort, limit: f.size, offset: f.page * f.size });
    if (f.q) qs.set("q", f.q);
    if (f.model) qs.set("model", f.model);
    if (f.status) qs.set("status", f.status);
    if (f.gt) qs.set("has_gt", f.gt);
    let runs = [];
    try { const r = await api.get(`/api/runs?${qs}`); runs = r.runs; total = r.total ?? runs.length; }
    catch (e) { toast(e.message, "error"); }
    if (!runs.length && f.page > 0 && total) { f.page = Math.ceil(total / f.size) - 1; return load(); }
    const body = $("#rows", view);
    renderPager($("#pager", view), { page: f.page, size: f.size, total }, (p, s) => { f.page = p; f.size = s; load(); },
      { unit: "lần chạy" });
    if (!runs.length) {
      const filtered = f.q || f.model || f.status || f.gt;
      body.innerHTML = `<tr><td colspan="${COLS + 1}" class="empty-row">${filtered
        ? "Không có lần chạy nào khớp bộ lọc." : 'Chưa có lần chạy nào. <a class="link" href="#/">Phân tích một video</a> để bắt đầu.'}</td></tr>`;
      return;
    }
    body.innerHTML = runs.map((r) => {
      const [cls, txt] = STATUS[r.status] || ["", r.status];
      const m = r.metrics || {};
      return `<tr class="click" data-id="${r.id}">
        <td><input type="checkbox" class="chk" data-sel="${r.id}" data-video="${r.video.id}" ${r.status === "done" ? "" : "disabled"} ${sel.has(r.id) ? "checked" : ""} aria-label="Chọn để so sánh"/></td>
        <td class="vcell">
          <div class="vname">${esc(r.video.filename)}</div>
          <div class="vsub">${fmtTime(r.video.duration, 0)} ${labelPill(r.video.label, r.video.label_vi)}</div>
          ${gtStrip(r.video.gt, r.video.duration)}
        </td>
        <td>${esc(r.model.name)}</td>
        <td><span class="status ${cls}" title="${esc(r.error || "")}">${txt}</span></td>
        <td class="num strong">${m.has_gt ? pct(m.auc_c) : "—"}</td>
        <td class="num">${m.has_gt ? pct(m.ap_c) : "—"}</td>
        <td class="num">${r.status === "done" ? m.n_segments ?? "—" : "—"}</td>
        <td class="num">${r.total_s != null ? num(r.total_s, 1) + "s" : "—"}</td>
        <td class="faint nowrap">${fmtDate(r.created_at)}</td>
        <td><button class="icon-btn" data-del="${r.id}" title="Xoá lần chạy" aria-label="Xoá lần chạy"><i class="ic ic-trash"></i></button></td>
      </tr>`;
    }).join("");
    $$("tr.click", body).forEach((tr) => (tr.onclick = (e) => { if (!e.target.closest("[data-del],[data-sel]")) go(`/runs/${tr.dataset.id}`); }));
    $$("[data-sel]", body).forEach((cb) => (cb.onchange = () => {
      cb.checked ? sel.set(cb.dataset.sel, +cb.dataset.video) : sel.delete(cb.dataset.sel);
      updateCmp();
    }));
    $$("[data-del]", body).forEach((b) => (b.onclick = async () => {
      if (!confirm("Xoá lần chạy này? Kết quả và chỉ số sẽ bị xoá.")) return;
      try { await api.del(`/api/runs/${b.dataset.del}`); sel.delete(b.dataset.del); updateCmp(); load(); }
      catch (e) { toast(e.message, "error"); }
    }));
  }

  function updateCmp() {
    const b = $("#btn-cmp", view);
    b.classList.toggle("hidden", sel.size < 2);
    $("span", b).textContent = `So sánh ${sel.size} lần chạy`;
  }
  $("#btn-cmp", view).onclick = async () => {
    const vids = new Set(sel.values());
    if (vids.size > 1) return toast("Chỉ so sánh được các lần chạy trên cùng một video", "error");
    try {
      const c = await api.post("/api/comparisons", { video_id: [...vids][0], run_ids: [...sel.keys()] });
      go(`/compare/${c.id}`);
    } catch (e) { toast(e.message, "error"); }
  };

  const refilter = () => { f.page = 0; load(); };
  $("#f-q", view).oninput = debounce((e) => { f.q = e.target.value.trim(); refilter(); }, 250);
  const dd = (id, key, options) => new Dropdown($(id, view), { options, value: f[key], block: true,
    onChange: (v) => { f[key] = v; refilter(); } });
  dd("#f-model", "model", [{ value: "", label: "Mọi mô hình" }, ...app.models.map((m) => ({ value: m.key, label: m.name }))]);
  dd("#f-status", "status", [{ value: "", label: "Mọi trạng thái" }, { value: "done", label: "Xong" },
    { value: "running", label: "Đang chạy" }, { value: "queued", label: "Đang chờ" }, { value: "error", label: "Lỗi" }]);
  dd("#f-gt", "gt", [{ value: "", label: "Có hoặc không GT" }, { value: "true", label: "Có ground truth" }, { value: "false", label: "Không có ground truth" }]);
  dd("#f-sort", "sort", [{ value: "-created", label: "Mới nhất" }, { value: "-auc", label: "AUC cao nhất" },
    { value: "auc", label: "AUC thấp nhất" }, { value: "-time", label: "Xử lý lâu nhất" }]);
  await load();
  const t = setInterval(() => $$(".status.warn", view).length && load(), 3000);
  return () => clearInterval(t);
}

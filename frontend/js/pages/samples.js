import { api } from "../api.js";
import { app, go, setCrumbs } from "../main.js";
import { Dropdown, modelOptions } from "../components/dropdown.js";
import { renderPager } from "../components/pager.js";
import { $, $$, debounce, esc, fmtTime, gtStrip, labelPill, toast } from "../util.js";

export async function render(view) {
  setCrumbs([{ label: "Video mẫu" }]);
  const st = { q: "", page: 0, size: 8, total: 0 };
  view.innerHTML = `
    <div class="page-head">
      <div><h1>Video mẫu</h1><p>Video từ UCF-Crime. Video tập test có ground truth để đối chiếu, video tập train chỉ có nhãn lớp.</p></div>
    </div>
    <div class="card">
      <div class="toolbar">
        <div class="search"><i class="ic ic-search"></i><input type="text" id="q" placeholder="Tìm theo tên hoặc lớp" /></div>
        <div class="grow"></div>
        <div class="legend-inline"><span><i class="sw gt"></i>Đoạn bất thường thật</span><span><i class="sw none"></i>Chưa có ground truth</span></div>
        <div class="row" style="gap:8px"><span class="muted" style="font-size:13px">Mô hình</span><div id="model-dd" style="width:250px"></div></div>
      </div>
      <div class="card-body"><div class="sample-grid" id="grid"><div class="placeholder">Đang tải…</div></div></div>
      <div id="pager"></div>
    </div>`;
  const modelDd = new Dropdown($("#model-dd", view), { options: modelOptions(app.models), value: app.defaultModel, block: true, align: "right" });
  const grid = $("#grid", view);

  async function load() {
    const qs = new URLSearchParams({ source: "sample", limit: st.size, offset: st.page * st.size });
    if (st.q) qs.set("q", st.q);
    let vids = [];
    try { const r = await api.get(`/api/videos?${qs}`); vids = r.videos; st.total = r.total ?? vids.length; }
    catch (e) { toast(e.message, "error"); }
    renderPager($("#pager", view), st, (p, s) => { st.page = p; st.size = s; load(); }, { unit: "video", sizes: [8, 16, 32] });
    if (!vids.length) {
      grid.innerHTML = `<div class="placeholder">${st.q ? "Không có video nào khớp từ khoá."
        : 'Chưa có video mẫu. Chạy <span class="mono">scripts/prepare_samples.py</span> để thêm.'}</div>`;
      return;
    }
    grid.innerHTML = vids.map((v) => {
      const gtText = v.gt == null ? "Chưa có ground truth" : v.gt.length
        ? v.gt.map(([s, e]) => `${fmtTime(s, 0)}–${fmtTime(e, 0)}`).join(", ") : "Bình thường toàn video";
      return `
      <article class="sample">
        <div class="thumb">
          <video src="${esc(api.url(v.url))}#t=${Math.min(3, (v.duration || 6) / 2).toFixed(1)}" muted preload="metadata" playsinline></video>
          <span class="dur">${fmtTime(v.duration, 0)}</span>
        </div>
        ${gtStrip(v.gt, v.duration)}
        <div class="sample-body">
          <div class="vname" title="${esc(v.filename)}">${esc(v.filename)}</div>
          <div class="vsub">${labelPill(v.label, v.label_vi)}</div>
          <div class="vsub faint">${esc(gtText)}</div>
        </div>
        <div class="sample-foot">
          <span class="faint">${v.n_runs ? `${v.n_runs} lần chạy` : "Chưa chạy"}</span>
          <button class="btn secondary sm" data-id="${v.id}">Phân tích</button>
        </div>
      </article>`;
    }).join("");
    $$(".thumb video", grid).forEach((el) => {
      const box = el.parentElement;
      box.onmouseenter = () => el.play().catch(() => {});
      box.onmouseleave = () => el.pause();
    });
    $$("button[data-id]", grid).forEach((b) => (b.onclick = async () => {
      b.disabled = true;
      try {
        const r = await api.post("/api/runs", { video_id: +b.dataset.id, model: modelDd.value });
        go(`/runs/${r.id}`);
      } catch (e) { toast(e.message, "error"); b.disabled = false; }
    }));
  }

  $("#q", view).oninput = debounce((e) => { st.q = e.target.value.trim(); st.page = 0; load(); }, 250);
  await load();
}

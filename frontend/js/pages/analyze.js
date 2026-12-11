import { api } from "../api.js";
import { app, go, setCrumbs } from "../main.js";
import { Dropdown, modelOptions } from "../components/dropdown.js";
import { $, $$, esc, fmtTime, labelPill, toast } from "../util.js";

const SRC_TABS = [["upload", "Tải lên"], ["sample", "Video mẫu"], ["library", "Đã tải lên"]];

export async function render(view) {
  setCrumbs([{ label: "Phân tích" }]);
  const h = app.health || {};
  const st = { tab: "upload", file: null, video: null, objectUrl: null };

  view.innerHTML = `
    <div class="page-head">
      <div><h1>Phân tích video</h1><p>Chọn video và mô hình, rồi bấm Phân tích.</p></div>
    </div>
    <div class="analyze-grid">
      <section class="card" data-tour="source">
        <div class="card-head">
          <h2>Nguồn video</h2>
          <div class="seg" id="src-tabs">${SRC_TABS.map(([k, l]) => `<button data-tab="${k}">${l}</button>`).join("")}</div>
        </div>
        <div class="card-body" id="src-body"></div>
      </section>
      <section class="card" data-tour="config">
        <div class="card-head"><h2>Video đã chọn</h2><span id="sel-tags" class="row"></span></div>
        <div class="card-body stack">
          <div class="preview" id="preview"><div class="placeholder">Chưa chọn video</div></div>
          <dl class="kv" id="sel-info"></dl>
          <div class="field" data-tour="model"><span>Mô hình</span><div id="model-dd"></div></div>
          <div id="up-progress" class="hidden stack sm">
            <div class="row" style="justify-content:space-between;font-size:12.5px"><span class="muted">Đang tải lên…</span><span class="mono" id="up-pct">0%</span></div>
            <div class="bar"><i id="up-bar"></i></div>
          </div>
          <button class="btn primary lg block" id="btn-run" disabled>Phân tích</button>
        </div>
      </section>
    </div>`;

  const body = $("#src-body", view);
  const modelDd = new Dropdown($("#model-dd", view), { options: modelOptions(app.models), value: app.defaultModel, block: true, label: "Mô hình" });

  function setTab(k) {
    st.tab = k;
    $$("#src-tabs button", view).forEach((b) => b.classList.toggle("active", b.dataset.tab === k));
    if (k === "upload") renderUpload(); else renderList(k === "sample" ? "sample" : "upload");
  }
  $$("#src-tabs button", view).forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));

  function renderUpload() {
    body.innerHTML = `
      <label class="dropzone" id="drop">
        <input type="file" id="file" accept="video/*,.avi,.mkv" hidden />
        <i class="ic ic-upload"></i>
        <b>Kéo thả video vào đây</b>
        <span>hoặc bấm để chọn tệp</span>
        <span class="faint">mp4, avi, mov, mkv, webm. Tối đa ${h.max_upload_mb || 300} MB và ${Math.round((h.max_duration_s || 900) / 60)} phút.</span>
      </label>`;
    const drop = $("#drop", body), input = $("#file", body);
    ["dragenter", "dragover"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.add("drag"); }));
    ["dragleave", "drop"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.remove("drag"); }));
    drop.addEventListener("drop", (e) => e.dataTransfer.files[0] && pickFile(e.dataTransfer.files[0]));
    input.onchange = () => input.files[0] && pickFile(input.files[0]);
  }

  async function renderList(source) {
    body.innerHTML = `<div class="placeholder">Đang tải…</div>`;
    let vids = [];
    try { vids = (await api.get(`/api/videos?source=${source}`)).videos; } catch (e) { toast(e.message, "error"); }
    if (!vids.length) {
      body.innerHTML = `<div class="placeholder">${source === "sample"
        ? "Chưa có video mẫu. Chạy scripts/prepare_samples.py để thêm."
        : "Chưa có video nào được tải lên."}</div>`;
      return;
    }
    body.innerHTML = `<div class="vlist">${vids.map((v) => `
      <div class="vitem ${st.video && st.video.id === v.id ? "active" : ""} ${v.has_file ? "" : "faint"}" data-id="${v.id}">
        <span class="name" title="${esc(v.filename)}">${esc(v.filename)}</span>
        <span class="tags">${labelPill(v.label, v.label_vi)}</span>
        <span class="sub">${[fmtTime(v.duration, 0), `${v.width}×${v.height}`, v.gt && v.source !== "sample" ? "có ground truth" : "",
          v.n_runs ? `${v.n_runs} lần chạy` : "", v.has_file ? "" : "file đã bị xoá"].filter(Boolean).join(", ")}</span>
      </div>`).join("")}</div>`;
    $$(".vitem", body).forEach((el) => (el.onclick = () => {
      const v = vids.find((x) => x.id === +el.dataset.id);
      if (!v.has_file) return toast("File video không còn trên server, hãy tải lên lại.", "error");
      $$(".vitem", body).forEach((x) => x.classList.toggle("active", x === el));
      pickVideo(v);
    }));
  }

  function showPreview(src, info, tags = "") {
    const pv = $("#preview", view);
    pv.innerHTML = `<video src="${esc(src)}" muted controls preload="metadata"></video>`;
    $("#sel-info", view).innerHTML = info.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
    $("#sel-tags", view).innerHTML = tags;
    $("#btn-run", view).disabled = false;
  }

  function pickFile(f) {
    st.file = f; st.video = null;
    if (st.objectUrl) URL.revokeObjectURL(st.objectUrl);
    st.objectUrl = URL.createObjectURL(f);
    showPreview(st.objectUrl, [["Tên file", f.name], ["Dung lượng", `${(f.size / 1048576).toFixed(1)} MB`]]);
    const vEl = $("#preview video", view);
    vEl.addEventListener("loadedmetadata", () => {
      $("#sel-info", view).insertAdjacentHTML("beforeend",
        `<dt>Thời lượng</dt><dd>${fmtTime(vEl.duration)}</dd><dt>Độ phân giải</dt><dd>${vEl.videoWidth}×${vEl.videoHeight}</dd>`);
    }, { once: true });
  }

  function pickVideo(v) {
    st.video = v; st.file = null;
    const gt = v.gt == null ? "Không có" : v.gt.length ? `${v.gt.length} đoạn` : "Video bình thường";
    showPreview(api.url(v.url), [["Tên file", v.filename], ["Thời lượng", fmtTime(v.duration)],
      ["Độ phân giải", `${v.width}×${v.height}`], ["FPS", v.fps.toFixed(2)], ["Ground truth", gt]],
      labelPill(v.label, v.label_vi));
  }

  $("#btn-run", view).onclick = async () => {
    const btn = $("#btn-run", view);
    btn.disabled = true;
    try {
      let video = st.video;
      if (!video && st.file) {
        $("#up-progress", view).classList.remove("hidden");
        video = await api.upload(st.file, (p) => {
          $("#up-bar", view).style.width = `${p * 100}%`;
          $("#up-pct", view).textContent = `${Math.round(p * 100)}%`;
        });
      }
      if (!video) return;
      const run = await api.post("/api/runs", { video_id: video.id, model: modelDd.value });
      go(`/runs/${run.id}`);
    } catch (e) {
      toast(e.message, "error");
      btn.disabled = false;
      $("#up-progress", view).classList.add("hidden");
    }
  };

  setTab("upload");
  return () => st.objectUrl && URL.revokeObjectURL(st.objectUrl);
}

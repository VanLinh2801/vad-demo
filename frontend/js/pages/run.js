import { api } from "../api.js";
import { go, setCrumbs } from "../main.js";
import { Player } from "../components/player.js";
import { ScoreChart, findSegments } from "../components/scorechart.js";
import { $, $$, debounce, download, esc, fmtDate, fmtTime, labelPill, num, pct, tip, toast } from "../util.js";

const STAGES = [["loading", "Nạp mô hình"], ["extract", "Trích đặc trưng"], ["model", "Chạy VadCLIP"], ["done", "Hoàn tất"]];

export async function render(view, [id]) {
  setCrumbs([{ label: "Lịch sử", href: "#/history" }, { label: id }]);
  let alive = true, timer = null, cleanup = null;
  view.innerHTML = `<div class="placeholder">Đang tải…</div>`;

  async function poll() {
    if (!alive) return;
    let run;
    try { run = await api.get(`/api/runs/${id}`); } catch (e) {
      view.innerHTML = `<div class="callout danger"><i class="ic ic-alert"></i><div>${esc(e.message)}</div></div>`;
      return;
    }
    setCrumbs([{ label: "Lịch sử", href: "#/history" }, { label: run.video.filename }]);
    if (run.status === "queued" || run.status === "running") {
      renderProgress(view, run);
      timer = setTimeout(poll, 700);
    } else if (run.status === "error") {
      renderError(view, run);
    } else {
      cleanup = await renderDone(view, run);
    }
  }
  await poll();
  return () => { alive = false; clearTimeout(timer); cleanup && cleanup(); };
}

function renderProgress(view, run) {
  const order = STAGES.map((s) => s[0]);
  const si = Math.max(0, order.indexOf(run.stage));
  const base = { queued: [0, 0], loading: [0, 8], extract: [8, 95], model: [95, 100] }[run.stage] || [0, 0];
  const p = base[0] + (base[1] - base[0]) * (run.progress || 0);
  const msg = run.status === "queued" && run.queue_position ? `Đang chờ — vị trí ${run.queue_position} trong hàng đợi` : (run.message || "Đang xử lý…");
  view.innerHTML = `
    <div class="card progress-card">
      <div class="card-body stack">
        <div><h2>${esc(run.video.filename)}</h2><p class="muted" style="margin:4px 0 0">${esc(run.model.name)}</p></div>
        <div class="row" style="justify-content:space-between"><span>${esc(msg)}</span><span class="muted">${Math.round(p)}%</span></div>
        <div class="bar"><i style="width:${p}%"></i></div>
        <div class="steps">${STAGES.map(([k, l], i) =>
          `<div class="${i < si ? "done" : i === si && run.status === "running" ? "active" : ""}">${l}</div>`).join("")}</div>
      </div>
    </div>`;
}

function renderError(view, run) {
  view.innerHTML = `
    <div class="card progress-card"><div class="card-body stack">
      <h2>${esc(run.video.filename)}</h2>
      <div class="callout danger"><i class="ic ic-alert"></i><div>${esc(run.error || "Lỗi không xác định")}</div></div>
      <div class="row"><button class="btn primary" id="retry">Chạy lại</button>
      <a class="btn ghost" href="#/">Về trang phân tích</a></div>
    </div></div>`;
  $("#retry", view).onclick = async () => {
    try {
      const r = await api.post("/api/runs", { video_id: run.video.id, model: run.model.key, force: true });
      go(`/runs/${r.id}`);
    } catch (e) { toast(e.message, "error"); }
  };
}

async function renderDone(view, run) {
  const res = await api.get(`/api/runs/${run.id}/result`);
  const video = run.video;
  const st = { threshold: run.threshold ?? 0.5, branch: "c", showGt: true, tab: "overview",
               gt: video.gt || [], hasGt: video.gt != null, segments: [], analysis: null };

  const created = fmtDate(run.created_at);
  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>${esc(video.filename)}</h1>
        <div class="meta">
          <span>${esc(run.model.name)}</span>
          ${labelPill(video.label, video.label_vi)}
          ${st.hasGt ? '<span class="status ok">Có ground truth</span>' : '<span class="faint">Chưa có ground truth</span>'}
          <span>${fmtTime(video.duration, 0)}, ${video.width}×${video.height}</span>
          <span class="faint">Chạy lúc ${created}</span>
        </div>
      </div>
      <div class="row">
        <a class="btn secondary" href="#/compare" id="btn-compare">So sánh với mô hình khác</a>
        <button class="btn ghost" id="btn-rerun">Chạy lại</button>
      </div>
    </div>
    <div class="tabs" id="tabs">
      <button data-tab="overview" class="active">Tổng quan</button>
      <button data-tab="metrics">Chỉ số</button>
      <button data-tab="export">Xuất</button>
    </div>
    <div class="row wrap" style="justify-content:flex-end;margin:-8px 0 16px" data-tour="controls">
      <div class="chart-tools">
        <div class="row" style="gap:6px">
          <div class="seg" id="branch">
            <button data-b="c" class="active">Nhánh C</button>
            <button data-b="a" ${res.scores.a ? "" : "disabled"}>Nhánh A</button>
          </div>
          ${tip("Nhánh C: sigmoid(logits1) từ bộ phân loại nhị phân (ứng với AUC1). Nhánh A: 1 − P(Normal) từ nhánh căn chỉnh video–văn bản (ứng với AUC2).")}
        </div>
        <label class="thr">Ngưỡng <input type="range" id="thr" min="0.05" max="0.95" step="0.01" value="${st.threshold}" />
          <span class="thr-val" id="thr-val">${st.threshold.toFixed(2)}</span></label>
        ${st.hasGt && st.gt.length ? '<label class="thr"><input type="checkbox" id="gt-toggle" checked /> Ground truth</label>' : ""}
      </div>
    </div>
    <div id="tab-overview"></div>
    <div id="tab-metrics" class="hidden"></div>
    <div id="tab-export" class="hidden"></div>`;

  // ------------------------------------------------------------ overview
  $("#tab-overview", view).innerHTML = `
    <div class="stack">
      <div class="overview">
        <div class="card"><div class="card-body" id="player-host" data-tour="player"></div></div>
        <div class="card"><div class="card-body now">
          <div class="label-sm">Thời điểm</div>
          <div class="mono muted" id="now-time" style="font-size:16px;margin-top:-6px">00:00.0</div>
          <div><div class="now-score" id="now-score">0.00</div><div class="faint" style="font-size:12px;margin-top:4px">điểm bất thường</div></div>
          <div class="gauge"><i id="now-fill"></i><b id="now-thr"></b></div>
          <div class="label-sm" style="margin-top:6px">Loại có khả năng nhất</div>
          <ul class="bars" id="now-classes"></ul>
        </div></div>
      </div>
      <div class="card" data-tour="chart">
        <div class="card-head"><h2>Điểm bất thường theo thời gian</h2></div>
        <div class="card-body" style="padding-bottom:8px"><div class="chart-box" title="Bấm để tua video tới thời điểm này"><canvas id="chart"></canvas></div></div>
        <div class="legend">
          <span><i class="sw line"></i>Điểm</span><span><i class="sw thr"></i>Ngưỡng</span><span><i class="sw pred"></i>Đoạn cảnh báo</span>
          ${st.hasGt && st.gt.length ? '<span><i class="sw gt"></i>Ground truth</span>' : ""}
        </div>
      </div>
      <div class="card" data-tour="segments">
        <div class="card-head"><h2>Các đoạn cảnh báo <span class="faint" id="seg-count"></span></h2></div>
        <div class="card-body flush"><table class="table">
          <thead><tr><th>#</th><th>Thời gian</th><th class="num">Độ dài</th><th class="num">Điểm max</th><th>Loại dự đoán</th>${st.hasGt ? "<th>Đối chiếu GT</th>" : ""}</tr></thead>
          <tbody id="seg-body"></tbody></table></div>
      </div>
    </div>`;

  let player = null;
  const chart = new ScoreChart($("#chart", view), { onSeek: (t) => player && player.seek(t), getTime: () => (player ? player.time : 0) });
  player = new Player($("#player-host", view), {
    src: api.url(video.url), result: res, mode: "side",
    getState: () => ({ threshold: st.threshold, branch: st.branch }),
    onTime: (t) => updateNow(t),
  });

  function scores() { return res.scores[st.branch] || res.scores.c; }

  function segClass(a, b) {
    if (!res.class_probs) return null;
    const C = res.labels.length, avg = new Array(C).fill(0);
    for (let i = a; i <= b; i++) res.class_probs[i].forEach((p, c) => (avg[c] += p));
    const rest = avg.slice(1), tot = rest.reduce((x, y) => x + y, 0) || 1, k = rest.indexOf(Math.max(...rest));
    return { label_vi: res.labels_vi[k + 1], prob: rest[k] / tot };
  }

  function recompute() {
    st.segments = findSegments(scores(), res.times, res.snippet_sec, st.threshold)
      .map((s) => ({ ...s, cls: segClass(s.a, s.b), hit: st.gt.some(([gs, ge]) => Math.min(ge, s.end) > Math.max(gs, s.start)) }));
    chart.set({ series: [{ label: "Điểm", times: res.times, scores: scores(), snippetSec: res.snippet_sec }],
                threshold: st.threshold, segments: st.segments, gt: st.gt, showGt: st.showGt,
                duration: Math.max(video.duration, res.times.at(-1) + res.snippet_sec) });
    $("#seg-count", view).textContent = `(${st.segments.length})`;
    $("#seg-body", view).innerHTML = st.segments.length ? st.segments.map((s, i) => `
      <tr class="click" data-t="${s.start}">
        <td>${i + 1}</td><td class="time">${fmtTime(s.start)} – ${fmtTime(s.end)}</td>
        <td class="num">${(s.end - s.start).toFixed(1)}s</td><td class="num">${s.max.toFixed(2)}</td>
        <td>${s.cls ? `${esc(s.cls.label_vi)} <span class="faint">${pct(s.cls.prob, 0)}</span>` : "—"}</td>
        ${st.hasGt ? `<td>${s.hit ? '<span class="status ok">Đúng</span>' : '<span class="status danger">Cảnh báo sai</span>'}</td>` : ""}
      </tr>`).join("") : `<tr><td colspan="6" class="empty-row">Không có đoạn nào vượt ngưỡng ${st.threshold.toFixed(2)}</td></tr>`;
    $$("#seg-body tr.click", view).forEach((tr) => (tr.onclick = () => player.seek(+tr.dataset.t)));
    updateNow(player.time);
    updateExport();
    loadAnalysis();
  }

  function updateNow(t) {
    if (!view.isConnected || !$("#now-time", view)) return;
    const i = Math.min(res.times.length - 1, Math.max(0, Math.floor(t / res.snippet_sec)));
    const s = scores()[i], hot = s >= st.threshold;
    $("#now-time", view).textContent = fmtTime(t);
    $("#now-score", view).textContent = s.toFixed(2);
    $("#now-score", view).classList.toggle("hot", hot);
    $("#now-fill", view).style.width = `${s * 100}%`;
    $("#now-fill", view).classList.toggle("hot", hot);
    $("#now-thr", view).style.left = `${st.threshold * 100}%`;
    if (res.class_probs) {
      const items = res.class_probs[i].map((p, c) => ({ c, p })).sort((a, b) => b.p - a.p).slice(0, 3);
      $("#now-classes", view).innerHTML = items.map(({ c, p }) => `
        <li class="${c === 0 ? "normal" : ""}"><span>${esc(res.labels_vi[c])}</span><span class="faint">${pct(p, 0)}</span>
        <span class="b"><i style="width:${p * 100}%"></i></span></li>`).join("");
    }
    $$("#seg-body tr.click", view).forEach((tr, k) => {
      const sg = st.segments[k];
      tr.classList.toggle("current", !!sg && t >= sg.start && t < sg.end);
    });
    chart.redraw();
  }

  // ------------------------------------------------------------ analysis (metrics)
  const loadAnalysis = debounce(async () => {
    try {
      st.analysis = await api.get(`/api/runs/${run.id}/analysis?threshold=${st.threshold}&branch=${st.branch}`);
    } catch (e) { toast(e.message, "error"); return; }
    renderMetrics();
  }, 150);

  function metric(k, v, s = "", t = "") {
    return `<div class="metric"><div class="k">${esc(k)}${t ? tip(t) : ""}</div><div class="v">${v}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`;
  }

  function renderMetrics() {
    const a = st.analysis, el = $("#tab-metrics", view), timing = run.timing;
    const info = [["Mô hình", run.model.name], ["Thiết bị", (run.device || "—").toUpperCase()],
      ["Số snippet", `${res.times.length} × ${res.snippet_len} khung`], ["FPS video", video.fps.toFixed(2)],
      ["Trích đặc trưng", `${num(timing.extract_s)} s`], ["Chạy mô hình", `${num(timing.model_s, 3)} s`],
      ["Tổng thời gian", `${num(timing.total_s)} s`],
      ["Giây xử lý / phút video", num(timing.total_s / Math.max(video.duration / 60, 1e-6))]];
    const gtBlock = a.has_gt ? `
      <div class="metric-grid">
        ${metric("AUC nhánh C", pct(a.auc_c), "", "ROC-AUC trên nhãn mức khung, điểm snippet lặp 16 lần như ucf_test.py. Không xác định với video chỉ có một lớp (Normal).")}
        ${metric("AP nhánh C", pct(a.ap_c))}
        ${metric("AUC nhánh A", pct(a.auc_a))}
        ${metric("AP nhánh A", pct(a.ap_a))}
        ${metric("IoU thời gian", pct(a.iou), `tại ngưỡng ${st.threshold.toFixed(2)}`, "Giao / hợp giữa vùng cảnh báo và vùng bất thường thật, tính theo khung.")}
        ${metric("Tỉ lệ cảnh báo sai", pct(a.false_alarm_rate), "", "Tỉ lệ khung bình thường bị cảnh báo.")}
        ${metric("Độ trễ phát hiện", a.delay_s == null ? "—" : `${a.delay_s > 0 ? "+" : ""}${a.delay_s.toFixed(1)}s`, "", "Âm nghĩa là cảnh báo sớm hơn đoạn thật. Trung bình (điểm bắt đầu cảnh báo đầu tiên − điểm bắt đầu đoạn thật) trên các đoạn được phát hiện.")}
        ${metric("Đoạn cảnh báo", a.n_segments, `${a.n_false_alarm} sai · ${a.n_missed} bỏ sót`)}
      </div>` : `
      <div class="callout"><i class="ic ic-info"></i><div>Video chưa có ground truth nên chưa tính được AUC và AP.
      ${video.source === "upload" ? "Nhập các đoạn bất thường thật ở bên dưới để tính." : ""}</div></div>
      <div class="metric-grid" style="margin-top:12px">
        ${metric("Điểm cao nhất", num(a.max_score))}${metric("Điểm trung bình", num(a.mean_score))}
        ${metric("Đoạn cảnh báo", a.n_segments)}${metric("Thời gian cảnh báo", `${a.alarm_seconds}s`)}
      </div>`;
    el.innerHTML = `
      <div class="stack">
        ${gtBlock}
        <div class="two-col">
          <div class="card"><div class="card-head"><h2>Loại bất thường dự đoán</h2>
            ${tip("Trung bình xác suất nhánh A trên top-k snippet có điểm cao nhất (k = ⌊T/16⌋ + 1), bỏ lớp Normal.")}</div>
            <div class="card-body"><ul class="bars">${(res.top_classes || []).map((c) => `
              <li><span>${esc(c.label_vi)} <span class="faint">${esc(c.label)}</span></span><span class="faint">${pct(c.prob)}</span>
              <span class="b"><i style="width:${c.prob * 100}%"></i></span></li>`).join("")}</ul></div></div>
          <div class="card"><div class="card-head"><h2>Thông tin xử lý</h2></div>
            <div class="card-body"><dl class="kv">${info.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl></div></div>
        </div>
        ${video.source === "upload" ? gtEditor() : ""}
      </div>`;
    if (video.source === "upload") bindGtEditor(el);
  }

  function gtEditor() {
    const rows = (st.gt.length ? st.gt : []).map(([s, e]) => gtRow(s, e)).join("");
    return `<div class="card"><div class="card-head"><h2>Ground truth</h2>
      <div class="row"><button class="btn ghost sm" id="gt-from-pred">Lấy từ các đoạn cảnh báo</button>
      <button class="btn ghost sm" id="gt-add">+ Thêm đoạn</button></div></div>
      <div class="card-body stack sm">
        <div class="gt-row faint" style="font-size:12px"><span>Bắt đầu (giây)</span><span>Kết thúc (giây)</span><span></span></div>
        <div id="gt-rows" class="stack sm">${rows}</div>
        <div class="row" style="margin-top:8px">
          <button class="btn primary sm" id="gt-save">Lưu ground truth</button>
          <button class="btn ghost sm" id="gt-normal" title="Đánh dấu video không có bất thường">Video bình thường</button>
          ${st.hasGt ? '<button class="btn danger sm" id="gt-clear">Xoá ground truth</button>' : ""}
        </div>
      </div></div>`;
  }
  const gtRow = (s = "", e = "") => `<div class="gt-row"><input type="number" step="0.1" min="0" value="${s}" />
    <input type="number" step="0.1" min="0" value="${e}" /><button class="icon-btn" title="Xoá đoạn"><i class="ic ic-trash"></i></button></div>`;

  function bindGtEditor(el) {
    const rowsEl = $("#gt-rows", el);
    const bindRows = () => $$(".gt-row button", rowsEl).forEach((b) => (b.onclick = () => b.parentElement.remove()));
    bindRows();
    $("#gt-add", el).onclick = () => { rowsEl.insertAdjacentHTML("beforeend", gtRow()); bindRows(); };
    $("#gt-from-pred", el).onclick = () => {
      rowsEl.innerHTML = st.segments.map((s) => gtRow(s.start.toFixed(1), s.end.toFixed(1))).join(""); bindRows();
    };
    const save = async (segments) => {
      try {
        const v = await api.put(`/api/videos/${video.id}/gt`, { segments });
        toast("Đã lưu ground truth, đang tính lại chỉ số…");
        video.gt = v.gt;
        setTimeout(() => location.reload(), 300);
      } catch (e) { toast(e.message, "error"); }
    };
    $("#gt-save", el).onclick = () => {
      const segs = $$(".gt-row", rowsEl).map((r) => $$("input", r).map((i) => parseFloat(i.value)))
        .filter(([s, e]) => !isNaN(s) && !isNaN(e));
      save(segs);
    };
    $("#gt-normal", el).onclick = () => save([]);
    const clr = $("#gt-clear", el);
    if (clr) clr.onclick = () => save(null);
  }

  // ------------------------------------------------------------ export
  $("#tab-export", view).innerHTML = `
    <div class="card" style="max-width:720px"><div class="card-body stack">
      <div><h2>Xuất kết quả</h2><p class="muted" style="margin:4px 0 0" id="exp-note"></p></div>
      <div class="exp-grid">
        <a class="exp" id="exp-report"><i class="ic ic-film"></i><b>Báo cáo HTML</b><span>Xem ngay trong web, có nút tải file .html: đồ thị, chỉ số, các đoạn cảnh báo</span></a>
        <a class="exp" id="exp-pdf"><i class="ic ic-download"></i><b>Báo cáo PDF</b><span>Tải file PDF khổ A4 cùng nội dung với báo cáo HTML</span></a>
        <a class="exp" id="exp-csv"><i class="ic ic-list"></i><b>CSV theo snippet</b><span>Điểm hai nhánh, cảnh báo, GT, xác suất 14 lớp</span></a>
        <button class="exp" id="exp-json"><i class="ic ic-download"></i><b>JSON đầy đủ</b><span>Toàn bộ kết quả thô của lần chạy</span></button>
      </div>
    </div></div>`;
  function updateExport() {
    const q = `threshold=${st.threshold}&branch=${st.branch}`;
    const rq = `t=${st.threshold}&b=${st.branch}`;
    $("#exp-report", view).href = `#/runs/${run.id}/report?${rq}`;
    $("#exp-pdf", view).href = `#/runs/${run.id}/report?${rq}&pdf=1`;
    $("#exp-csv", view).href = api.url(`/api/runs/${run.id}/export.csv?${q}`);
    $("#exp-note", view).textContent = `Theo nhánh ${st.branch.toUpperCase()} và ngưỡng ${st.threshold.toFixed(2)} đang chọn.`;
  }
  $("#exp-json", view).onclick = () => download(`vadclip_${run.id}.json`, JSON.stringify(res, null, 2));

  // ------------------------------------------------------------ controls
  function setTab(t) {
    st.tab = t;
    $$("#tabs button", view).forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
    ["overview", "metrics", "export"].forEach((k) => $(`#tab-${k}`, view).classList.toggle("hidden", k !== t));
    if (t === "overview") setTimeout(() => chart.build(), 0);
  }
  $$("#tabs button", view).forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));
  $("#thr", view).oninput = (e) => {
    st.threshold = +e.target.value;
    $("#thr-val", view).textContent = st.threshold.toFixed(2);
    recompute();
  };
  $$("#branch button", view).forEach((b) => (b.onclick = () => {
    if (b.disabled) return;
    st.branch = b.dataset.b;
    $$("#branch button", view).forEach((x) => x.classList.toggle("active", x === b));
    recompute();
  }));
  const gtT = $("#gt-toggle", view);
  if (gtT) gtT.onchange = () => { st.showGt = gtT.checked; chart.set({ showGt: st.showGt }); };
  $("#btn-rerun", view).onclick = async () => {
    try { const r = await api.post("/api/runs", { video_id: video.id, model: run.model.key, force: true }); go(`/runs/${r.id}`); }
    catch (e) { toast(e.message, "error"); }
  };
  $("#btn-compare", view).onclick = () => { sessionStorage.setItem("vad-compare-video", video.id); };

  recompute();
  setTimeout(() => view.isConnected && import("../components/tour.js").then((t) => t.startTour(false, "run")), 600);
  return () => { player.destroy(); chart.destroy(); };
}

import { api } from "../api.js";
import { app, go, setCrumbs } from "../main.js";
import { Player } from "../components/player.js";
import { ScoreChart, findSegments } from "../components/scorechart.js";
import { Dropdown, modelOptions } from "../components/dropdown.js";
import { renderPager } from "../components/pager.js";
import { $, $$, cssVar, debounce, esc, fmtDate, fmtTime, gtStrip, labelPill, num, pct, tip, toast } from "../util.js";

export async function render(view, [id]) {
  return id ? renderDetail(view, id) : renderHome(view);
}

/* ======================================================================= home */
const SERIES = ["--series-1", "--series-2", "--series-3", "--series-4"];

async function renderHome(view) {
  setCrumbs([{ label: "So sánh" }]);
  const preset = sessionStorage.getItem("vad-compare-video");
  sessionStorage.removeItem("vad-compare-video");
  view.innerHTML = `
    <div class="page-head"><div><h1>So sánh mô hình</h1><p>Chạy nhiều mô hình trên cùng một video để xem điểm số, đoạn cảnh báo và chỉ số cạnh nhau.</p></div></div>
    <div class="cmp-home">
      <section class="card" data-tour="cmp-new">
        <div class="card-head"><h2>Phiên so sánh mới</h2></div>
        <div class="card-body">
          <ol class="form-steps">
            <li><div class="step-k"><b>Video</b><span>Nên chọn video có ground truth để có AUC, AP</span></div>
              <div id="c-video"></div><div id="c-vprev"></div></li>
            <li><div class="step-k"><b>Mô hình</b><span id="c-mcount"></span></div>
              <div class="mpick" id="c-models">${app.models.map((m, i) => `
                <label class="mtile">
                  <input type="checkbox" value="${esc(m.key)}" ${i < 2 ? "checked" : ""} ${m.available === false ? "disabled" : ""}/>
                  <i class="mtile-sw"></i>
                  <span class="mtile-txt"><b>${esc(m.name)}</b><small>${esc(m.error ? `Lỗi: ${m.error}` : m.description || m.key)}</small></span>
                  <span class="mtile-check"><i class="ic ic-check"></i></span>
                </label>`).join("")}</div></li>
            <li><div class="step-k"><b>Tên phiên</b><span>Không bắt buộc</span></div>
              <input type="text" id="c-name" placeholder="vd: Gốc vs P5" style="width:100%" /></li>
          </ol>
          <button class="btn primary lg block" id="c-go">So sánh</button>
          <p class="faint" style="margin:10px 0 0;font-size:12.5px">Mô hình nào đã chạy trên video này sẽ dùng lại kết quả cũ, không chạy lại.</p>
        </div>
      </section>
      <section class="card">
        <div class="card-head"><h2>Các phiên đã so sánh <span class="faint" id="c-total" style="font-weight:400"></span></h2></div>
        <div class="card-body"><div class="cmp-list" id="c-list"><div class="placeholder">Đang tải…</div></div></div>
        <div id="c-pager"></div>
      </section>
    </div>`;

  const [vids, comps] = await Promise.all([
    api.get("/api/videos").then((d) => d.videos.filter((v) => v.has_file)).catch(() => []),
    api.get("/api/comparisons").then((d) => d.comparisons).catch(() => []),
  ]);

  // ---- bước 1: video + xem trước
  const gtText = (v) => v.gt == null ? "chưa có ground truth" : v.gt.length ? "có ground truth" : "bình thường toàn video";
  const videoDd = new Dropdown($("#c-video", view), {
    block: true, placeholder: vids.length ? "Chọn video" : "Chưa có video",
    options: vids.map((v) => ({ value: String(v.id), label: v.filename,
      hint: [v.source === "sample" ? "Video mẫu" : "Đã tải lên", fmtTime(v.duration, 0), gtText(v)].join(", ") })),
    value: preset || undefined,
    onChange: () => showVideo(),
  });
  function showVideo() {
    const v = vids.find((x) => String(x.id) === String(videoDd.value));
    $("#c-vprev", view).innerHTML = v ? `
      <div class="vprev">
        <div class="vprev-thumb"><video src="${esc(api.url(v.url))}#t=${Math.min(3, v.duration / 2).toFixed(1)}" muted preload="metadata"></video></div>
        <div class="vprev-info">
          <div class="vsub">${labelPill(v.label, v.label_vi)}<span>${fmtTime(v.duration, 0)}</span><span>${v.width}×${v.height}</span></div>
          <div class="vsub faint">${v.gt && v.gt.length ? "Bất thường thật: " + v.gt.map(([a, b]) => `${fmtTime(a, 0)}–${fmtTime(b, 0)}`).join(", ") : gtText(v)}</div>
          ${gtStrip(v.gt, v.duration)}
        </div>
      </div>` : "";
  }
  showVideo();

  // ---- bước 2: mô hình, màu theo thứ tự sẽ dùng trên đồ thị
  function syncModels() {
    const checked = $$("#c-models input", view).filter((x) => x.checked);
    $$("#c-models .mtile", view).forEach((tile) => {
      const inp = $("input", tile), k = checked.indexOf(inp);
      tile.classList.toggle("on", inp.checked);
      $(".mtile-sw", tile).style.background = k >= 0 ? cssVar(SERIES[k % SERIES.length]) : "transparent";
    });
    $("#c-mcount", view).textContent = checked.length < 2 ? "Chọn ít nhất 2" : `Đã chọn ${checked.length}`;
    $("#c-go", view).textContent = checked.length < 2 ? "So sánh" : `So sánh ${checked.length} mô hình`;
  }
  $$("#c-models input", view).forEach((x) => (x.onchange = syncModels));
  syncModels();

  // ---- danh sách phiên cũ, phân trang phía client
  const pg = { page: 0, size: 6, total: comps.length };
  $("#c-total", view).textContent = comps.length ? `(${comps.length})` : "";
  function renderList() {
    const list = $("#c-list", view);
    if (!comps.length) {
      list.innerHTML = `<div class="placeholder">Chưa có phiên so sánh nào. Chọn video và mô hình ở bên trái để bắt đầu.</div>`;
      $("#c-pager", view).innerHTML = "";
      return;
    }
    const items = comps.slice(pg.page * pg.size, (pg.page + 1) * pg.size);
    list.innerHTML = items.map((c) => {
      const vd = c.video || {};
      const runs = c.runs || c.models.map((n) => ({ name: n }));
      const best = Math.max(...runs.map((r) => r.auc_c ?? -1));
      return `
      <article class="cmp-item" data-id="${c.id}" tabindex="0">
        <div class="ci-top"><b>${esc(c.name || vd.filename)}</b><span class="faint">${fmtDate(c.created_at)}</span>
          <button class="icon-btn" data-del="${c.id}" title="Xoá phiên" aria-label="Xoá phiên"><i class="ic ic-trash"></i></button></div>
        <div class="vsub">${esc(vd.filename || "")} ${labelPill(vd.label, vd.label_vi)}</div>
        ${vd.duration ? gtStrip(vd.gt, vd.duration) : ""}
        <div class="ci-models">${runs.map((r, k) => `
          <span class="mchip"><i style="background:${cssVar(SERIES[k % SERIES.length])}"></i>${esc(r.name)}
            ${r.auc_c != null ? `<b class="${r.auc_c === best && runs.length > 1 ? "best" : ""}">${pct(r.auc_c)}</b>` : ""}</span>`).join("")}</div>
      </article>`;
    }).join("");
    $$(".cmp-item", list).forEach((el) => {
      el.onclick = (e) => { if (!e.target.closest("[data-del]")) go(`/compare/${el.dataset.id}`); };
      el.onkeydown = (e) => { if (e.key === "Enter") go(`/compare/${el.dataset.id}`); };
    });
    $$("[data-del]", list).forEach((b) => (b.onclick = async () => {
      if (!confirm("Xoá phiên so sánh này? Các lần chạy vẫn được giữ trong Lịch sử.")) return;
      try { await api.del(`/api/comparisons/${b.dataset.del}`); renderHome(view); } catch (e) { toast(e.message, "error"); }
    }));
    renderPager($("#c-pager", view), pg, (p, sz) => { pg.page = p; pg.size = sz; renderList(); }, { unit: "phiên", sizes: [6, 12, 24] });
  }
  renderList();

  $("#c-go", view).onclick = async () => {
    const models = $$("#c-models input:checked", view).map((i) => i.value);
    const video_id = +videoDd.value;
    if (!video_id) return toast("Chọn một video", "error");
    if (models.length < 2) return toast("Chọn ít nhất 2 mô hình", "error");
    try {
      const c = await api.post("/api/comparisons", { video_id, models, name: $("#c-name", view).value.trim() });
      go(`/compare/${c.id}`);
    } catch (e) { toast(e.message, "error"); }
  };
}

/* ===================================================================== detail */
const METRICS = [
  // key, nhãn, định dạng, hướng tốt (1 = cao hơn tốt, -1 = thấp hơn tốt, 0 = trung tính), cần GT
  ["auc_c", "AUC nhánh C", "pct", 1, true],
  ["ap_c", "AP nhánh C", "pct", 1, true],
  ["auc_a", "AUC nhánh A", "pct", 1, true],
  ["ap_a", "AP nhánh A", "pct", 1, true],
  ["iou", "IoU thời gian", "pct", 1, true],
  ["false_alarm_rate", "Tỉ lệ cảnh báo sai", "pct", -1, true],
  ["delay_s", "Độ trễ phát hiện", "sec", -1, true],
  ["n_false_alarm", "Số đoạn cảnh báo sai", "int", -1, true],
  ["n_missed", "Số đoạn bỏ sót", "int", -1, true],
  ["n_segments", "Số đoạn cảnh báo", "int", 0, false],
  ["alarm_seconds", "Thời gian cảnh báo", "sec", 0, false],
  ["max_score", "Điểm cao nhất", "num", 0, false],
  ["total_s", "Thời gian xử lý", "sec", -1, false],
];
const fmtVal = (v, f) => v == null ? "—" : f === "pct" ? pct(v) : f === "sec" ? `${num(v, 1)}s` : f === "int" ? String(v) : num(v);

async function renderDetail(view, id) {
  setCrumbs([{ label: "So sánh", href: "#/compare" }, { label: id }]);
  let alive = true, timer = null, cleanup = null;
  view.innerHTML = `<div class="placeholder">Đang tải…</div>`;

  async function poll() {
    if (!alive) return;
    let c;
    try { c = await api.get(`/api/comparisons/${id}`); } catch (e) {
      view.innerHTML = `<div class="callout danger"><i class="ic ic-alert"></i><div>${esc(e.message)}</div></div>`; return;
    }
    setCrumbs([{ label: "So sánh", href: "#/compare" }, { label: c.name || c.video.filename }]);
    if (c.runs.some((r) => r.status === "queued" || r.status === "running")) {
      view.innerHTML = `<div class="card progress-card"><div class="card-body stack">
        <div><h2>Đang chạy ${c.runs.length} mô hình</h2><p class="muted" style="margin:4px 0 0">${esc(c.video.filename)}. Các mô hình chạy lần lượt, trang tự chuyển khi xong.</p></div>
        ${c.runs.map((r, k) => {
          const p = r.status === "done" ? 100 : r.status === "running" ? Math.round((r.stage === "extract" ? 0.08 + 0.87 * r.progress : r.stage === "model" ? 0.97 : 0.04) * 100) : 0;
          const txt = r.status === "done" ? "Xong" : r.status === "queued" ? "Đang chờ" : r.status === "error" ? "Lỗi" : `${r.message || "Đang chạy"} ${p}%`;
          return `<div class="stack sm"><div class="row" style="justify-content:space-between">
              <span class="row" style="gap:8px"><i class="dot" style="background:${cssVar(SERIES[k % SERIES.length])}"></i>${esc(r.model.name)}</span>
              <span class="faint" style="font-size:12.5px">${esc(txt)}</span></div>
            <div class="bar"><i style="width:${p}%;background:${cssVar(SERIES[k % SERIES.length])}"></i></div></div>`;
        }).join("")}
      </div></div>`;
      timer = setTimeout(poll, 900);
      return;
    }
    cleanup = await renderCompare(view, c);
  }
  await poll();
  return () => { alive = false; clearTimeout(timer); cleanup && cleanup(); };
}

async function renderCompare(view, c) {
  const runs = c.runs.filter((r) => r.status === "done");
  const failed = c.runs.filter((r) => r.status === "error");
  const video = c.video;
  if (!runs.length) {
    view.innerHTML = `<div class="callout danger"><i class="ic ic-alert"></i><div>Không mô hình nào chạy thành công: ${failed.map((r) => esc(r.model.name + ": " + (r.error || ""))).join("; ")}</div></div>`;
    return null;
  }
  const results = await Promise.all(runs.map((r) => api.get(`/api/runs/${r.id}/result`)));
  const colorOf = (k) => cssVar(SERIES[k % SERIES.length]);
  const st = { threshold: 0.5, branch: "c", baseline: 0, analyses: [], gt: video.gt || [], hasGt: video.gt != null };

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>${esc(c.name || "So sánh mô hình")}</h1>
        <div class="meta"><span>${esc(video.filename)}</span>${labelPill(video.label, video.label_vi)}
          ${st.hasGt ? '<span class="status ok">Có ground truth</span>' : '<span class="faint">Chưa có ground truth</span>'}
          <span>${fmtTime(video.duration, 0)}</span><span class="faint">Tạo lúc ${fmtDate(c.created_at)}</span></div>
      </div>
      <div class="row"><button class="btn primary" id="exp-report"><i class="ic ic-download"></i>Xuất báo cáo</button></div>
    </div>
    ${failed.length ? `<div class="callout danger" style="margin-bottom:16px"><i class="ic ic-alert"></i><div>Lỗi khi chạy: ${failed.map((r) => esc(r.model.name)).join(", ")}</div></div>` : ""}
    <div class="stack">
      <div class="board" id="board" style="--n:${Math.min(runs.length, 4)}"></div>
      <div class="card">
        <div class="card-head"><h2>Video</h2><span class="faint" style="font-size:12.5px">Bấm một khung để xem riêng mô hình đó, bấm đồ thị hoặc làn bên dưới để tua</span></div>
        <div class="card-body" id="player-host"></div>
        <div class="now-strip">
          <span class="now-time"><span class="faint">Tại</span> <b class="mono" id="now-time">00:00.0</b></span>
          <div class="now-list" id="now-models"></div><div id="now-gt"></div>
        </div>
      </div>
      <div class="card">
        <div class="card-head">
          <h2>Điểm bất thường theo thời gian</h2>
          <div class="chart-tools">
            <div class="row" style="gap:6px"><div class="seg" id="branch"><button data-b="c" class="active">Nhánh C</button><button data-b="a">Nhánh A</button></div>
              ${tip("Nhánh C: sigmoid(logits1), ứng với AUC1. Nhánh A: 1 − P(Normal), ứng với AUC2.")}</div>
            <label class="thr">Ngưỡng <input type="range" id="thr" min="0.05" max="0.95" step="0.01" value="0.5" /><span class="thr-val" id="thr-val">0.50</span></label>
          </div>
        </div>
        <div class="card-body" style="padding-bottom:4px"><div class="chart-box" style="height:260px" title="Bấm để tua video tới thời điểm này"><canvas id="chart"></canvas></div></div>
        <div class="lanes" id="lanes"></div>
      </div>
      <div class="card">
        <div class="card-head"><h2>Chỉ số chi tiết</h2>
          <span class="faint" style="font-size:12.5px">Theo nhánh <b id="mt-branch">C</b>, ngưỡng <b id="mt-thr">0.50</b>. Giá trị tốt nhất in đậm.</span></div>
        <div class="card-body flush table-wrap"><table class="table mtable" id="mt"></table></div>
      </div>
    </div>`;

  let player = null;
  const chart = new ScoreChart($("#chart", view), { onSeek: (t) => player && player.seek(t), getTime: () => (player ? player.time : 0) });
  const duration = Math.max(video.duration, ...results.map((r) => r.times.at(-1) + r.snippet_sec));

  function mountPlayer() {
    player = new Player($("#player-host", view), {
      src: api.url(video.url), mode: "grid", active: st.baseline,
      models: results.map((r, k) => ({ result: r, name: esc(runs[k].model.name), color: colorOf(k) })),
      getState: () => ({ threshold: st.threshold, branch: st.branch }), onTime: (t) => updateNow(t),
    });
  }

  const scoresOf = (k) => results[k].scores[st.branch] || results[k].scores.c;
  const segsOf = (k) => findSegments(scoresOf(k), results[k].times, results[k].snippet_sec, st.threshold);

  function drawChart() {
    chart.set({ series: results.map((r, k) => ({ label: runs[k].model.name, times: r.times, scores: scoresOf(k), snippetSec: r.snippet_sec, color: colorOf(k) })),
                threshold: st.threshold, segments: [], gt: st.gt, showGt: false, duration });
    const lane = (label, color, segs, cls = "") => `
      <div class="lane"><span class="lane-name"><i style="background:${color}"></i>${esc(label)}</span>
        <div class="lane-track ${cls}">${segs.map(([s, e]) => `<b style="left:${(s / duration) * 100}%;width:${Math.max(((e - s) / duration) * 100, 0.4)}%;${cls ? "" : `background:${color}`}" data-t="${s}" title="${fmtTime(s)} – ${fmtTime(e)}"></b>`).join("")}<u class="lane-head"></u></div></div>`;
    $("#lanes", view).innerHTML = `<div class="lanes-title">Đoạn vượt ngưỡng</div>`
      + results.map((r, k) => lane(runs[k].model.name, colorOf(k), segsOf(k).map((sg) => [sg.start, sg.end]))).join("")
      + (st.hasGt ? lane("Bất thường thật", cssVar("--gt"), st.gt, "gt") : "");
    $$("#lanes b", view).forEach((b) => (b.onclick = () => player.seek(+b.dataset.t)));
  }

  function updateNow(t) {
    if (!view.isConnected || !$("#now-time", view)) return;
    $("#now-time", view).textContent = fmtTime(t);
    $("#now-models", view).innerHTML = results.map((r, k) => {
      const i = Math.min(r.times.length - 1, Math.floor(t / r.snippet_sec)), s = scoresOf(k)[i], hot = s >= st.threshold;
      return `<div class="now-row">
        <span class="now-name"><i style="background:${colorOf(k)}"></i>${esc(runs[k].model.name)}</span>
        <span class="now-val ${hot ? "hot" : ""}">${s.toFixed(2)}</span>
        <span class="now-bar"><i style="width:${s * 100}%;background:${hot ? "var(--alarm)" : colorOf(k)}"></i><b style="left:${st.threshold * 100}%"></b></span>
        <span class="now-state ${hot ? "hot" : ""}">${hot ? "Cảnh báo" : "Bình thường"}</span>
      </div>`;
    }).join("");
    if (st.hasGt) {
      const inGt = st.gt.some(([a, b]) => t >= a && t < b);
      $("#now-gt", view).innerHTML = `<div class="now-truth ${inGt ? "on" : ""}">Thực tế: <b>${inGt ? "đang trong đoạn bất thường" : "bình thường"}</b></div>`;
    }
    $$(".lane-head", view).forEach((u) => (u.style.left = `${(t / duration) * 100}%`));
    chart.redraw();
  }

  const loadAnalyses = debounce(async () => {
    try {
      st.analyses = await Promise.all(runs.map((r) => api.get(`/api/runs/${r.id}/analysis?threshold=${st.threshold}&branch=${st.branch}`)));
    } catch (e) { toast(e.message, "error"); return; }
    st.analyses.forEach((a, k) => (a.total_s = runs[k].timing.total_s));
    renderBoard();
    renderTable();
  }, 150);

  // ---- thẻ điểm: mỗi mô hình một thẻ, so với mốc
  function renderBoard() {
    const A = st.analyses, b = st.baseline, br = st.branch;
    const main = st.hasGt ? [`auc_${br}`, `AUC nhánh ${br.toUpperCase()}`, "pct", 1] : ["n_segments", "Số đoạn cảnh báo", "int", 0];
    const subs = st.hasGt
      ? [[`ap_${br}`, "AP", "pct", 1], ["iou", "IoU", "pct", 1], ["false_alarm_rate", "Cảnh báo sai", "pct", -1], ["n_segments", "Số đoạn", "int", 0]]
      : [["alarm_seconds", "Thời gian cảnh báo", "sec", 0], ["max_score", "Điểm cao nhất", "num", 0], ["mean_score", "Điểm trung bình", "num", 0]];
    const vals = A.map((a) => a[main[0]]);
    const best = main[3] ? Math.max(...vals.filter((x) => x != null)) : null;
    $("#board", view).innerHTML = runs.map((r, k) => {
      const a = A[k], isBase = k === b;
      const d = (key, f, dir) => (isBase || a[key] == null || A[b][key] == null) ? "" : chip(a[key] - A[b][key], f, dir);
      return `<div class="score-card ${isBase ? "base" : ""}" style="--c:${colorOf(k)}">
        <div class="sc-head"><span class="sc-name"><i></i>${esc(r.model.name)}</span>
          ${isBase ? '<span class="sc-tag">Mốc so sánh</span>' : `<button class="btn ghost sm" data-base="${k}">Đặt làm mốc</button>`}</div>
        <div class="sc-main"><span class="k">${main[1]}</span>
          <span class="v">${fmtVal(a[main[0]], main[2])}${best != null && a[main[0]] === best && runs.length > 1 ? '<small class="sc-best">cao nhất</small>' : ""}</span>
          <span class="d">${d(main[0], main[2], main[3]) || (isBase ? '<span class="faint">các thẻ khác so với mô hình này</span>' : "")}</span></div>
        <dl class="sc-sub">${subs.map(([key, label, f, dir]) => `<div><dt>${label}</dt><dd>${fmtVal(a[key], f)} ${d(key, f, dir)}</dd></div>`).join("")}</dl>
      </div>`;
    }).join("");
    $$("[data-base]", view).forEach((bt) => (bt.onclick = () => { st.baseline = +bt.dataset.base; renderBoard(); renderTable(); }));
  }

  function chip(dv, f, dir) {
    const small = Math.abs(dv) < (f === "pct" ? 0.005 : f === "sec" ? 0.05 : f === "num" ? 0.005 : 0.5);
    const cls = dir === 0 || small ? "flat" : (dv > 0) === (dir > 0) ? "up" : "down";
    const txt = `${dv > 0 ? "+" : dv < 0 ? "−" : "±"}${f === "pct" ? Math.abs(dv * 100).toFixed(1) : f === "sec" ? Math.abs(dv).toFixed(1) + "s" : f === "int" ? Math.abs(dv) : Math.abs(dv).toFixed(2)}`;
    return `<span class="delta ${cls}" title="${f === "pct" ? "điểm phần trăm so với mốc" : "so với mốc"}">${txt}</span>`;
  }

  function renderTable() {
    const b = st.baseline, A = st.analyses;
    $("#mt-branch", view).textContent = st.branch.toUpperCase();
    $("#mt-thr", view).textContent = st.threshold.toFixed(2);
    const order = [b, ...runs.map((_, k) => k).filter((k) => k !== b)];
    const groups = [["Theo ground truth", METRICS.filter((m) => m[4])], ["Chung", METRICS.filter((m) => !m[4])]]
      .filter(([, rows]) => rows.length && (rows[0][4] ? st.hasGt : true));
    $("#mt", view).innerHTML = `
      <thead><tr><th>Chỉ số</th>${order.map((k) => `<th class="num"><span class="th-model"><i style="background:${colorOf(k)}"></i>${esc(runs[k].model.name)}</span>${k === b ? '<div class="faint" style="font-weight:400">mốc</div>' : ""}</th>`).join("")}</tr></thead>
      ${groups.map(([title, rows]) => `<tbody><tr class="group"><td colspan="${order.length + 1}">${title}</td></tr>${rows.map(([key, label, f, dir]) => {
        const vals = order.map((k) => A[k][key]).filter((x) => x != null);
        const best = dir === 0 || vals.length < 2 ? null : dir > 0 ? Math.max(...vals) : Math.min(...vals);
        const allSame = vals.every((x) => x === vals[0]);
        return `<tr><td>${esc(label)}</td>${order.map((k) => {
          const v = A[k][key], base = A[b][key];
          const isBest = best != null && !allSame && v === best;
          return `<td class="num"><span class="${isBest ? "best" : ""}">${fmtVal(v, f)}</span>${k !== b && v != null && base != null ? " " + chip(v - base, f, dir) : ""}</td>`;
        }).join("")}</tr>`;
      }).join("")}</tbody>`).join("")}`;
  }

  // trang báo cáo: xem trước rồi chọn tải PDF, Excel, CSV hoặc HTML, theo nhánh/ngưỡng/mốc đang chọn
  $("#exp-report", view).onclick = () =>
    go(`/compare/${c.id}/report?t=${st.threshold}&b=${st.branch}&base=${runs[st.baseline].id}`);
  $("#thr", view).oninput = (e) => { st.threshold = +e.target.value; $("#thr-val", view).textContent = st.threshold.toFixed(2); drawChart(); updateNow(player.time); loadAnalyses(); };
  $$("#branch button", view).forEach((bt) => (bt.onclick = () => {
    st.branch = bt.dataset.b;
    $$("#branch button", view).forEach((x) => x.classList.toggle("active", x === bt));
    drawChart(); updateNow(player.time); loadAnalyses();
  }));
  const onTheme = () => { drawChart(); updateNow(player.time); if (st.analyses.length) renderBoard(); };
  window.addEventListener("themechange", onTheme);

  drawChart();
  mountPlayer();
  loadAnalyses();
  return () => { window.removeEventListener("themechange", onTheme); player && player.destroy(); chart.destroy(); };
}

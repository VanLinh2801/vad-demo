/* Trình phát video có 3 chế độ: Gốc · Overlay · Song song.
 * Overlay vẽ bằng canvas ngay trên trình duyệt từ chính <video>, nên luôn đồng bộ với video gốc. */
import { $, $$, fmtTime } from "../util.js";

const MODES = [["orig", "Gốc"], ["overlay", "Overlay"], ["side", "Song song"]];
// Trang so sánh: mỗi mô hình một khung (Cạnh nhau) hoặc một khung lớn chọn mô hình (Từng mô hình)
const CMP_MODES = [["grid", "Cạnh nhau"], ["overlay", "Từng mô hình"], ["orig", "Gốc"]];

export class Player {
  /** models (tuỳ chọn): [{result, name, color}] để bật chế độ so sánh nhiều mô hình */
  constructor(host, { src, result, getState, onTime, mode = "side", models = null, active = 0 }) {
    this.models = models;
    this.active = active;
    this.result = models ? models[active].result : result;
    this.getState = getState;          // () => ({threshold, branch})
    this.onTime = onTime || (() => {});
    this.mode = mode;
    const modes = models ? CMP_MODES : MODES;
    host.innerHTML = `
      <div class="player${models ? " cmp" : ""}">
        <div class="player-head">
          <div class="seg" data-role="modes">${modes.map(([k, l]) =>
            `<button data-mode="${k}" class="${k === mode ? "active" : ""}">${l}</button>`).join("")}</div>
          ${models ? `<div class="model-tabs" data-role="mtabs">${models.map((m, k) =>
            `<button data-k="${k}" class="${k === active ? "active" : ""}" style="--c:${m.color}"><i></i>${m.name}</button>`).join("")}</div>` : ""}
          <div class="row faint" style="font-size:12px" data-role="hint"></div>
        </div>
        ${models ? `<div class="grid-panes" data-role="grid" style="--n:${Math.min(models.length, 4)}">${models.map((m, k) => `
          <div class="pane" data-k="${k}" title="Bấm để xem riêng mô hình này">
            <span class="tag mtag" style="--c:${m.color}"><i></i>${m.name}</span><canvas></canvas></div>`).join("")}</div>` : ""}
        <div class="panes">
          <div class="pane" data-role="orig">
            <span class="tag" data-role="orig-tag">Video gốc</span>
            <video playsinline preload="auto" muted></video>
            <canvas data-role="hud"></canvas>
            <div class="pane-note hidden" data-role="note">Trình duyệt không phát được định dạng này. Đồ thị và chỉ số vẫn hiển thị.</div>
          </div>
          <div class="pane" data-role="ovl"><span class="tag">Overlay</span><canvas data-role="frame"></canvas></div>
        </div>
        <div class="transport">
          <button class="icon-btn" data-role="play" aria-label="Phát">▶</button>
          <input type="range" class="scrub" min="0" step="0.01" value="0" data-role="scrub" />
          <span class="time" data-role="time">00:00 / 00:00</span>
          <select data-role="rate" title="Tốc độ phát" style="height:30px">
            <option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option><option value="4">4×</option>
          </select>
        </div>
      </div>`;
    this.el = host.firstElementChild;
    this.video = $("video", this.el);
    this.hud = $('[data-role="hud"]', this.el);
    this.frame = $('[data-role="frame"]', this.el);
    this.video.src = src;
    this.video.addEventListener("error", () => $('[data-role="note"]', this.el).classList.remove("hidden"));
    this.video.addEventListener("loadedmetadata", () => { $('[data-role="scrub"]', this.el).max = this.video.duration; this.draw(); });
    this.video.addEventListener("loadeddata", () => this.draw());
    this.video.addEventListener("seeked", () => this.draw());
    this.video.addEventListener("timeupdate", () => this.video.paused && this.draw());
    this.video.addEventListener("play", () => { this._playBtn("❚❚"); this._loop(); });
    this.video.addEventListener("pause", () => { this._playBtn("▶"); cancelAnimationFrame(this._raf); this.draw(); });
    this.video.addEventListener("ended", () => this._playBtn("▶"));

    $('[data-role="play"]', this.el).onclick = () => (this.video.paused ? this.video.play() : this.video.pause());
    $('[data-role="scrub"]', this.el).oninput = (e) => this.seek(+e.target.value);
    $('[data-role="rate"]', this.el).onchange = (e) => { this.video.playbackRate = +e.target.value; };
    $$('[data-role="modes"] button', this.el).forEach((b) => (b.onclick = () => this.setMode(b.dataset.mode)));
    if (models) {
      $$('[data-role="mtabs"] button', this.el).forEach((b) => (b.onclick = () => this.setActive(+b.dataset.k)));
      $$('[data-role="grid"] .pane', this.el).forEach((p) => (p.onclick = () => { this.setActive(+p.dataset.k); this.setMode("overlay"); }));
    }
    this._ro = new ResizeObserver(() => this.draw());
    this._ro.observe(this.el);
    this.setMode(mode);
  }

  get time() { return this.video.currentTime || 0; }

  seek(t) {
    try { this.video.currentTime = t; } catch { /* chưa nạp */ }
    this.draw();
  }

  /** Chọn mô hình hiển thị ở chế độ "Từng mô hình". */
  setActive(k) {
    if (!this.models) return;
    this.active = k;
    this.result = this.models[k].result;
    $$('[data-role="mtabs"] button', this.el).forEach((b) => b.classList.toggle("active", +b.dataset.k === k));
    $('[data-role="orig-tag"]', this.el).textContent = this.mode === "overlay" ? this.models[k].name : "Video gốc";
    this.draw();
  }

  setMode(m) {
    this.mode = m;
    if (this.models) {
      const grid = m === "grid";
      $('[data-role="grid"]', this.el).classList.toggle("hidden", !grid);
      $(".panes", this.el).classList.toggle("offscreen", grid);   // video vẫn phát để lấy khung hình
      $('[data-role="mtabs"]', this.el).classList.toggle("hidden", m !== "overlay");
    }
    $$('[data-role="modes"] button', this.el).forEach((b) => b.classList.toggle("active", b.dataset.mode === m));
    $(".panes", this.el).classList.toggle("side", m === "side");
    $('[data-role="ovl"]', this.el).classList.toggle("hidden", m !== "side");
    this.hud.classList.toggle("hidden", m !== "overlay");
    $('[data-role="orig-tag"]', this.el).textContent = m === "overlay" ? (this.models ? this.models[this.active].name : "Overlay") : "Video gốc";
    this.draw();
  }

  destroy() {
    cancelAnimationFrame(this._raf);
    this._ro.disconnect();
    this.video.pause();
    this.video.removeAttribute("src");
    this.video.load();
  }

  _playBtn(t) { $('[data-role="play"]', this.el).textContent = t; }

  _loop() {
    this.draw();
    if (!this.video.paused) this._raf = requestAnimationFrame(() => this._loop());
  }

  /** Vẽ lại mọi thứ phụ thuộc thời gian. */
  draw() {
    const t = this.time, d = this.video.duration || this.result.video.duration;
    $('[data-role="scrub"]', this.el).value = t;
    $('[data-role="time"]', this.el).textContent = `${fmtTime(t)} / ${fmtTime(d)}`;
    if (this.mode === "overlay") this._paint(this.hud, false);
    if (this.mode === "side") this._paint(this.frame, true);
    if (this.mode === "grid") $$('[data-role="grid"] canvas', this.el).forEach((cv, k) => this._paint(cv, true, this.models[k].result));
    this.onTime(t);
  }

  _index(t, r = this.result) {
    return Math.min(r.times.length - 1, Math.max(0, Math.floor(t / r.snippet_sec)));
  }

  _paint(canvas, withFrame, r = this.result) {
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.clientWidth, H = canvas.clientHeight;
    if (!W || !H) return;
    if (canvas.width !== Math.round(W * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    const c = canvas.getContext("2d");
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, W, H);
    // khung video (object-fit: contain)
    const vw = this.video.videoWidth || r.video.width || 16, vh = this.video.videoHeight || r.video.height || 9;
    const s = Math.min(W / vw, H / vh), rw = vw * s, rh = vh * s, rx = (W - rw) / 2, ry = (H - rh) / 2;
    if (withFrame && this.video.readyState >= 2) {
      try { c.drawImage(this.video, rx, ry, rw, rh); } catch { /* ignore */ }
    }
    const { threshold, branch } = this.getState();
    const sc = r.scores[branch] || r.scores.c;
    const i = this._index(this.time, r), score = sc[i], hot = score >= threshold;
    const red = "#ff4d3a", green = "#34d17f", amber = "#f5b434";

    // viền cảnh báo
    if (hot) { c.strokeStyle = red; c.lineWidth = 4; c.strokeRect(rx + 2, ry + 2, rw - 4, rh - 4); }

    // nhãn góc trên phải
    const fs = Math.max(11, Math.min(14, rw / 40));
    c.font = `600 ${fs}px "IBM Plex Sans", system-ui, sans-serif`;
    let label = hot ? "Bất thường" : "Bình thường";
    let sub = "";
    if (hot && r.class_probs) {
      const p = r.class_probs[i], rest = p.slice(1), k = rest.indexOf(Math.max(...rest)), tot = rest.reduce((a, b) => a + b, 0) || 1;
      sub = `${r.labels_vi[k + 1]} · ${Math.round((rest[k] / tot) * 100)}%`;
    }
    const pad = 8, bw = Math.max(c.measureText(label).width, sub ? c.measureText(sub).width : 0) + pad * 2;
    const bx = rx + rw - bw - 10, by = ry + 10, bh = sub ? fs * 2 + pad * 2 + 2 : fs + pad * 2;
    c.fillStyle = hot ? "rgba(200,30,20,.88)" : "rgba(0,0,0,.55)";
    roundRect(c, bx, by, bw, bh, 6); c.fill();
    c.fillStyle = "#fff"; c.textBaseline = "top";
    c.fillText(label, bx + pad, by + pad);
    if (sub) { c.font = `500 ${fs}px "IBM Plex Sans", system-ui, sans-serif`; c.fillStyle = "#fff"; c.fillText(sub, bx + pad, by + pad + fs + 2); }

    // dải dưới: sparkline toàn video
    const sh = Math.max(34, Math.min(64, rh * 0.16)), sy = ry + rh - sh, n = sc.length;
    c.fillStyle = "rgba(0,0,0,.55)"; c.fillRect(rx, sy, rw, sh);
    const lx = rx + 64, lw = rw - 74, top = sy + 6, hh = sh - 12;
    const X = (k) => lx + (k / Math.max(n - 1, 1)) * lw, Y = (v) => top + (1 - v) * hh;
    const area = () => {
      c.beginPath(); c.moveTo(X(0), Y(0));
      for (let k = 0; k < n; k++) c.lineTo(X(k), Y(sc[k]));
      c.lineTo(X(n - 1), Y(0)); c.closePath();
    };
    area(); c.fillStyle = "rgba(255,255,255,.28)"; c.fill();
    c.save(); c.beginPath(); c.rect(lx, top, lw, Y(threshold) - top); c.clip();
    area(); c.fillStyle = "rgba(255,77,58,.8)"; c.fill(); c.restore();
    c.strokeStyle = amber; c.setLineDash([4, 3]); c.lineWidth = 1;
    c.beginPath(); c.moveTo(lx, Y(threshold)); c.lineTo(lx + lw, Y(threshold)); c.stroke(); c.setLineDash([]);
    const px = X(i); c.strokeStyle = "#fff"; c.lineWidth = 1.5; c.beginPath(); c.moveTo(px, top - 2); c.lineTo(px, top + hh + 2); c.stroke();
    c.font = `600 ${Math.max(13, sh * 0.36)}px "IBM Plex Mono", monospace`; c.textBaseline = "middle";
    c.fillStyle = hot ? red : "#fff"; c.fillText(score.toFixed(2), rx + 10, sy + sh / 2);
  }
}

function roundRect(c, x, y, w, h, r) {
  c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}

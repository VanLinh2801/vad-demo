/* Đồ thị điểm bất thường theo thời gian (Chart.js) + lớp vẽ đoạn dự đoán, GT, ngưỡng, playhead.
 * series: [{label, times, scores, snippetSec, color}] — một đường (trang chạy) hoặc nhiều đường (so sánh). */
import { cssVar, fmtTime } from "../util.js";

export class ScoreChart {
  constructor(canvas, { onSeek, getTime } = {}) {
    this.canvas = canvas;
    this.onSeek = onSeek;
    this.getTime = getTime || (() => 0);
    this.state = { series: [], threshold: 0.5, segments: [], gt: [], showGt: true, duration: 0 };
    this._onTheme = () => this.build();
    window.addEventListener("themechange", this._onTheme);
  }

  set(patch) {
    const rebuild = "series" in patch || "duration" in patch;
    Object.assign(this.state, patch);
    rebuild || !this.chart ? this.build() : this.chart.draw();
  }

  redraw() { this.chart && this.chart.draw(); }

  destroy() {
    window.removeEventListener("themechange", this._onTheme);
    this.chart && this.chart.destroy();
  }

  build() {
    const st = this.state;
    if (this.chart) this.chart.destroy();
    const palette = ["--series-1", "--series-2", "--series-3", "--series-4"].map(cssVar);
    const single = st.series.length === 1;
    const ctx = this.canvas.getContext("2d");
    const datasets = st.series.map((s, k) => {
      const color = s.color || palette[k % palette.length];
      return {
        label: s.label, borderColor: color, backgroundColor: "transparent", fill: false, borderWidth: 1.6,
        pointRadius: 0, tension: 0.25,
        data: s.scores.map((y, i) => ({ x: s.times[i] + s.snippetSec / 2, y })),
      };
    });
    const muted = cssVar("--ink-3"), grid = cssVar("--grid");
    const self = this;
    this.chart = new Chart(ctx, {
      type: "line",
      data: { datasets },
      options: {
        animation: false, responsive: true, maintainAspectRatio: false, parsing: false,
        interaction: { mode: "nearest", axis: "x", intersect: false },
        layout: { padding: { top: 6, right: 6 } },
        scales: {
          x: { type: "linear", min: 0, max: st.duration || undefined, grid: { color: grid }, border: { display: false },
               ticks: { color: muted, maxTicksLimit: 10, callback: (v) => fmtTime(v, 0) } },
          y: { min: 0, max: 1, grid: { color: grid }, border: { display: false },
               ticks: { color: muted, stepSize: 0.25, callback: (v) => v.toFixed(2).replace(/0$/, "") } },
        },
        plugins: {
          legend: { display: false, position: "top", align: "end",
                    labels: { color: cssVar("--ink-2"), boxWidth: 14, boxHeight: 2, font: { family: cssVar("--font"), size: 12 } } },
          tooltip: { displayColors: !single, callbacks: {
            title: (it) => fmtTime(it[0].parsed.x),
            label: (it) => `${single ? "Điểm" : it.dataset.label}: ${it.parsed.y.toFixed(3)}` } },
        },
        onClick(evt, _el, chart) {
          const v = chart.scales.x.getValueForPixel(evt.x);
          if (v != null && self.onSeek) self.onSeek(Math.max(0, v));
        },
      },
      plugins: [{
        id: "vadOverlay",
        beforeDatasetsDraw(chart) {
          const { ctx: c, chartArea: a, scales: { x } } = chart;
          const px = (t) => Math.min(Math.max(x.getPixelForValue(t), a.left), a.right);
          c.save();
          c.fillStyle = cssVar("--alarm-band");
          st.segments.forEach((s) => c.fillRect(px(s.start), a.top, px(s.end) - px(s.start), a.bottom - a.top));
          c.fillStyle = cssVar("--alarm");
          st.segments.forEach((s) => c.fillRect(px(s.start), a.top, px(s.end) - px(s.start), 2));
          if (st.showGt && st.gt.length) {
            c.fillStyle = cssVar("--gt");
            st.gt.forEach(([s, e]) => c.fillRect(px(s), a.bottom - 4, px(e) - px(s), 4));
          }
          c.restore();
        },
        afterDatasetsDraw(chart) {
          const { ctx: c, chartArea: a, scales: { x, y } } = chart;
          c.save();
          const yt = y.getPixelForValue(st.threshold);
          c.strokeStyle = cssVar("--thr"); c.setLineDash([5, 4]); c.lineWidth = 1.4;
          c.beginPath(); c.moveTo(a.left, yt); c.lineTo(a.right, yt); c.stroke();
          const xp = x.getPixelForValue(self.getTime());
          if (xp >= a.left && xp <= a.right) {
            c.setLineDash([]); c.strokeStyle = cssVar("--ink"); c.lineWidth = 1.2;
            c.beginPath(); c.moveTo(xp, a.top); c.lineTo(xp, a.bottom); c.stroke();

          }
          c.restore();
        },
      }],
    });
  }
}

/** Tìm đoạn vượt ngưỡng — giống metrics.find_segments ở backend. */
export function findSegments(scores, times, dt, thr, minLen = 2, gap = 2) {
  const segs = [];
  for (let i = 0; i < scores.length; i++) {
    if (scores[i] < thr) continue;
    let j = i;
    while (j + 1 < scores.length && scores[j + 1] >= thr) j++;
    const last = segs[segs.length - 1];
    if (last && i - last[1] - 1 <= gap) last[1] = j; else segs.push([i, j]);
    i = j;
  }
  return segs.filter(([a, b]) => b - a + 1 >= minLen).map(([a, b]) => ({
    a, b, start: times[a], end: times[b] + dt, max: Math.max(...scores.slice(a, b + 1)),
  }));
}

"""Xuất kết quả: CSV theo snippet và báo cáo HTML tự chứa (in ra PDF từ trình duyệt)."""
import csv
import html
import io
from datetime import datetime
from typing import List, Optional


from .metrics import frame_labels


def _fmt_t(s: float) -> str:
    m = int(s // 60)
    return f"{m:02d}:{s - m * 60:04.1f}"


def _pct(x) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def snippet_csv(result: dict, gt: Optional[List[List[float]]], threshold: float, branch: str) -> str:
    """Mỗi dòng một snippet: thời gian, điểm hai nhánh, GT, cảnh báo theo ngưỡng, xác suất 14 lớp."""
    times, dt = result["times"], result["snippet_sec"]
    sc_c, sc_a = result["scores"]["c"], result["scores"].get("a")
    sel = result["scores"].get(branch) or sc_c
    labels, probs = result.get("labels", []), result.get("class_probs")
    gt_snip = None
    if gt is not None:
        fps, n = result["video"]["fps"], result["video"]["frames"]
        y = frame_labels(gt, n, fps)
        L = result.get("snippet_len", 16)
        gt_snip = [float(y[i * L:(i + 1) * L].mean()) if i * L < n else 0.0 for i in range(len(times))]
    buf = io.StringIO()
    w = csv.writer(buf)
    head = ["snippet", "start_s", "end_s", "score_c", "score_a", f"alarm_{branch}@{threshold:.2f}"]
    if gt_snip is not None:
        head += ["gt_fraction", "gt"]
    head += [f"p_{l}" for l in labels] if probs else []
    w.writerow(head)
    for i, t in enumerate(times):
        row = [i, round(t, 3), round(t + dt, 3), sc_c[i], sc_a[i] if sc_a else "", int(sel[i] >= threshold)]
        if gt_snip is not None:
            row += [round(gt_snip[i], 3), int(gt_snip[i] >= 0.5)]
        if probs:
            row += [round(float(p), 4) for p in probs[i]]
        w.writerow(row)
    return "﻿" + buf.getvalue()   # BOM để Excel đọc đúng UTF-8


# Bảng màu khớp với giao diện web (frontend/css/tokens.css, chế độ sáng)
INK, INK2, INK3, LINE = "#16191d", "#4f5762", "#848c97", "#dfe3e8"
SERIES, ALARM, GT_C, THR = "#2f5fa7", "#c8321f", "#2a8656", "#b87a10"


REPORT_CSS = f"""  @page {{ size: A4; margin: 14mm 13mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font: 10.5pt/1.55 "IBM Plex Sans","Segoe UI",Arial,sans-serif; color: {INK}; margin: 0; background: #eef0f3;
    -webkit-font-smoothing: antialiased; font-feature-settings: "tnum"; }}
  .page {{ max-width: 880px; margin: 24px auto; background: #fff; padding: 0 0 28px; border-radius: 10px;
    box-shadow: 0 1px 2px rgba(22,25,29,.06), 0 0 0 1px rgba(22,25,29,.05); overflow: hidden; }}
  .bar-top {{ max-width: 880px; margin: 16px auto 0; display: flex; justify-content: flex-end; }}
  .bar-top button {{ font: 500 13px inherit; padding: 8px 14px; border-radius: 6px; border: 0; background: {INK}; color: #fff; cursor: pointer; }}
  .head {{ background: #15181c; color: #fff; padding: 26px 36px 22px; }}
  .brand {{ display: flex; align-items: center; gap: 8px; font-size: 9pt; color: #9aa3ae; }}
  .brand svg {{ width: 26px; height: 18px; }}
  .head h1 {{ font-size: 21pt; font-weight: 600; letter-spacing: -.015em; margin: 12px 0 4px; line-height: 1.2; }}
  .head .sub {{ color: #c3c9d1; margin: 0; }}
  .facts {{ display: grid; grid-template-columns: 1.4fr 1.2fr 1fr 1fr; border-bottom: 1px solid {LINE}; }}
  .facts div {{ padding: 12px 18px; border-right: 1px solid {LINE}; min-width: 0; }}
  .facts div:first-child {{ padding-left: 36px; }}
  .facts div:last-child {{ border-right: 0; }}
  .facts span {{ display: block; font-size: 8.5pt; color: {INK3}; }}
  .facts b {{ display: block; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  section {{ padding: 0 36px; }}
  .summary {{ margin: 20px 36px 4px; padding: 12px 16px; border-left: 3px solid {SERIES}; background: #f4f6fa; border-radius: 0 6px 6px 0; }}
  .summary p {{ margin: 0; }} .summary p + p {{ margin-top: 3px; color: {INK2}; }}
  h2 {{ font-size: 11.5pt; font-weight: 600; margin: 26px 0 12px; display: flex; align-items: baseline; gap: 10px; }}
  h2 .no {{ font: 500 9pt "IBM Plex Mono",Consolas,monospace; color: {INK3}; }}
  h2 .aux {{ margin-left: auto; font-size: 9pt; font-weight: 400; color: {INK3}; }}
  .tiles {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }}
  .tiles.small {{ margin-top: 10px; }}
  .tile {{ border: 1px solid {LINE}; border-radius: 8px; padding: 10px 12px; }}
  .tile .k {{ font-size: 8.5pt; color: {INK2}; }}
  .tile .v {{ font-size: 13pt; font-weight: 600; letter-spacing: -.01em; margin-top: 2px; }}
  .tile.big .v {{ font-size: 19pt; }}
  .tile .s {{ font-size: 8pt; color: {INK3}; }}
  .tiles.small .tile {{ background: #f7f8fa; border-color: transparent; }}
  .chart {{ width: 100%; height: auto; display: block; }}
  .legend {{ font-size: 8.5pt; color: {INK2}; display: flex; gap: 18px; margin-top: 6px; padding-left: 62px; }}
  .legend i {{ display: inline-block; width: 14px; height: 8px; margin-right: 6px; vertical-align: middle; border-radius: 2px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 9.5pt; }}
  th, td {{ text-align: left; padding: 7px 10px; border-bottom: 1px solid #eceef1; vertical-align: middle; }}
  thead th {{ color: {INK2}; font-weight: 500; font-size: 8.5pt; background: #f4f5f7; border-bottom: 0; }}
  thead th:first-child {{ border-radius: 6px 0 0 6px; }} thead th:last-child {{ border-radius: 0 6px 6px 0; }}
  .n {{ text-align: right; }} .t {{ white-space: nowrap; font-family: "IBM Plex Mono",Consolas,monospace; font-size: 9pt; }}
  .score {{ display: inline-block; width: 46px; height: 5px; border-radius: 3px; background: #eceef1; margin-right: 8px; vertical-align: middle; overflow: hidden; }}
  .score i {{ display: block; height: 100%; background: {ALARM}; }}
  .tag {{ display: inline-block; font-size: 8.5pt; font-weight: 500; padding: 1px 8px; border-radius: 10px; }}
  .tag.ok {{ background: #e4f3ea; color: {GT_C}; }} .tag.bad {{ background: #fbe9e6; color: {ALARM}; }}
  .cls {{ display: grid; grid-template-columns: 200px 1fr 56px; gap: 12px; align-items: center; padding: 5px 0; }}
  .cls .track {{ height: 7px; border-radius: 4px; background: #eef0f3; overflow: hidden; }}
  .cls .track i {{ display: block; height: 100%; background: {INK3}; border-radius: 4px; }}
  .cls.top .track i {{ background: {ALARM}; }}
  .cls.hit .name {{ font-weight: 600; }}
  .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }}
  .kv th {{ color: {INK2}; font-weight: 400; width: 42%; }}
  .kv td {{ text-align: right; }}
  .muted {{ color: {INK3}; }} .small {{ font-size: 8.5pt; }}
  .note {{ color: {INK2}; background: #f4f5f7; padding: 8px 12px; border-radius: 6px; margin: 0 0 10px; }}
  .empty {{ color: {INK3}; text-align: center; padding: 16px; }}
  ul.inline {{ display: inline; padding: 0; margin: 0; }} ul.inline li {{ display: inline; margin-right: 12px; }}
  .foot {{ margin: 28px 36px 0; padding-top: 10px; border-top: 1px solid {LINE}; font-size: 8.5pt; color: {INK3}; display: flex; justify-content: space-between; }}
  tr, .tile, svg, .cls, .summary {{ break-inside: avoid; }}
  h2 {{ break-after: avoid; }}
  @media print {{
    body {{ background: #fff; }} .bar-top {{ display: none; }}
    .page {{ margin: 0; max-width: none; border-radius: 0; box-shadow: none; }}
  }}
"""


def _head(title: str, sub: str) -> str:
    return f"""  <div class="head">
    <div class="brand"><svg viewBox="0 0 40 28"><line x1="2" y1="11" x2="38" y2="11" stroke="{THR}" stroke-width="1.6" stroke-dasharray="2.5 2.5"/>
      <polyline points="2,22 8,21 12,23 16,20 19,19 22,4 25,17 28,21 33,20 38,22" fill="none" stroke="#e6e8eb" stroke-width="2" stroke-linejoin="round"/>
      <circle cx="22" cy="4" r="2.6" fill="#ff5d48"/></svg>VadCLIP Demo</div>
    <h1>{html.escape(title)}</h1>
    <p class="sub">{html.escape(sub)}</p>
  </div>
"""


def _svg_chart(result: dict, scores: list, threshold: float, segs: list, gt: Optional[list]) -> str:
    """Đồ thị điểm + hai làn bên dưới (cảnh báo, ground truth) chung một trục thời gian."""
    lanes = 2 if gt is not None else 1
    W, l, r, t = 1000, 62, 14, 10
    ph = 210
    lane_h, lane_gap = 14, 8
    lane_top = t + ph + 14
    H = lane_top + lanes * (lane_h + lane_gap) + 22
    pw = W - l - r
    dur = max(result["video"]["duration"], result["times"][-1] + result["snippet_sec"])
    X = lambda s: l + s / dur * pw  # noqa: E731
    Y = lambda v: t + (1 - v) * ph  # noqa: E731
    dt = result["snippet_sec"]
    pts = [(X(tt + dt / 2), Y(v)) for tt, v in zip(result["times"], scores)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{pts[0][0]:.1f},{Y(0):.1f} " + line + f" {pts[-1][0]:.1f},{Y(0):.1f}"
    p = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" class="chart" font-family="IBM Plex Sans, Segoe UI, Arial">']
    for sg in segs:
        p.append(f'<rect x="{X(sg["start"]):.1f}" y="{t}" width="{max(X(sg["end"]) - X(sg["start"]), 1):.1f}" height="{ph}" fill="{ALARM}" fill-opacity=".07"/>')
    for v in (0, .25, .5, .75, 1):
        p.append(f'<line x1="{l}" x2="{W - r}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{INK}" stroke-opacity="{.18 if v == 0 else .06}"/>'
                 f'<text x="{l - 8}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="11" fill="{INK3}">{v:g}</text>')
    p.append(f'<polygon points="{area}" fill="{SERIES}" fill-opacity=".08"/>')
    p.append(f'<polyline points="{line}" fill="none" stroke="{SERIES}" stroke-width="1.8" stroke-linejoin="round"/>')
    p.append(f'<line x1="{l}" x2="{W - r}" y1="{Y(threshold):.1f}" y2="{Y(threshold):.1f}" stroke="{THR}" stroke-dasharray="6 4" stroke-width="1.3"/>')
    p.append(f'<text x="{W - r}" y="{Y(threshold) - 5:.1f}" text-anchor="end" font-size="11" fill="{THR}">ngưỡng {threshold:.2f}</text>')
    rows = [("Cảnh báo", ALARM, [(sg["start"], sg["end"]) for sg in segs])]
    if gt is not None:
        rows.append(("Thực tế", GT_C, [tuple(g) for g in gt]))
    for k, (name, color, items) in enumerate(rows):
        y = lane_top + k * (lane_h + lane_gap)
        p.append(f'<text x="{l - 8}" y="{y + lane_h - 3}" text-anchor="end" font-size="10.5" fill="{INK2}">{name}</text>')
        p.append(f'<rect x="{l}" y="{y}" width="{pw}" height="{lane_h}" rx="2" fill="#eef0f3"/>')
        for s0, s1 in items:
            p.append(f'<rect x="{X(s0):.1f}" y="{y}" width="{max(X(s1) - X(s0), 1.5):.1f}" height="{lane_h}" rx="2" fill="{color}"/>')
    step = max(5, int(dur / 8 / 5 + 1) * 5)
    for sec in range(0, int(dur) + 1, step):
        anchor = "end" if X(sec) > W - r - 20 else "middle"
        p.append(f'<text x="{X(sec):.1f}" y="{H - 6}" text-anchor="{anchor}" font-size="11" fill="{INK3}">{sec // 60:02d}:{sec % 60:02d}</text>')
    p.append("</svg>")
    return "".join(p)


def html_report(run: dict, result: dict, analysis: dict, threshold: float, branch: str, auto_print: bool,
                bare: bool = False) -> str:
    e = html.escape
    v, m, a = run["video"], run["model"], analysis
    scores = result["scores"].get(branch) or result["scores"]["c"]
    gt = v.get("gt")
    segs = a["segments"]
    has_gt = a["has_gt"]
    branch_name = "Nhánh C, sigmoid(logits1)" if branch == "c" else "Nhánh A, 1 − P(Normal)"
    timing = result.get("timing", {})
    dt = result["snippet_sec"]
    peak_i = max(range(len(scores)), key=lambda i: scores[i])
    peak_t = result["times"][peak_i] + dt / 2
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    label = v.get("label")

    # ---- câu tóm tắt ở đầu báo cáo
    if segs:
        found = (f"Mô hình cảnh báo <b>{len(segs)} đoạn</b>, tổng {a['alarm_seconds']:.1f}s trên {_fmt_t(v['duration'])}. "
                 f"Điểm cao nhất {a['max_score']:.2f} tại {_fmt_t(peak_t)}.")
    else:
        found = f"Không có đoạn nào vượt ngưỡng {threshold:.2f}. Điểm cao nhất {a['max_score']:.2f} tại {_fmt_t(peak_t)}."
    if gt is None:
        truth = "Video chưa có ground truth nên chưa đối chiếu được."
    elif not gt:
        truth = "Theo ground truth, video bình thường toàn bộ."
    else:
        spans = ", ".join(f"{_fmt_t(s0)}–{_fmt_t(s1)}" for s0, s1 in gt)
        truth = (f"Đoạn bất thường thật: {spans}. Phát hiện đúng {len(a.get('detected', []))}/{len(gt)} đoạn, "
                 f"{a['n_false_alarm']} đoạn cảnh báo sai.")

    # ---- chỉ số
    def tile(k, val, big=False, note=""):
        return (f'<div class="tile{" big" if big else ""}"><div class="k">{e(k)}</div><div class="v">{e(val)}</div>'
                + (f'<div class="s">{e(note)}</div>' if note else "") + "</div>")
    if has_gt:
        main_tiles = (tile("AUC nhánh C", _pct(a.get("auc_c")), True, "ROC-AUC mức khung")
                      + tile("AP nhánh C", _pct(a.get("ap_c")), True)
                      + tile("IoU thời gian", _pct(a.get("iou")), True, f"tại ngưỡng {threshold:.2f}")
                      + tile("Tỉ lệ cảnh báo sai", _pct(a.get("false_alarm_rate")), True, "trên khung bình thường"))
        side_tiles = (tile("AUC nhánh A", _pct(a.get("auc_a"))) + tile("AP nhánh A", _pct(a.get("ap_a")))
                      + tile("Độ trễ phát hiện", "—" if a.get("delay_s") is None else f'{a["delay_s"]:+.1f}s')
                      + tile("Sai / bỏ sót", f'{a["n_false_alarm"]} / {a["n_missed"]}'))
        metrics_html = f'<div class="tiles">{main_tiles}</div><div class="tiles small">{side_tiles}</div>'
    else:
        metrics_html = ('<p class="note">Video chưa có ground truth nên không tính AUC, AP và IoU.</p><div class="tiles">'
                        + tile("Điểm cao nhất", f'{a["max_score"]:.2f}', True) + tile("Điểm trung bình", f'{a["mean_score"]:.2f}', True)
                        + tile("Số đoạn cảnh báo", str(a["n_segments"]), True) + tile("Thời gian cảnh báo", f'{a["alarm_seconds"]:.1f}s', True)
                        + "</div>")

    # ---- các đoạn cảnh báo
    def overlap(sg):
        return any(min(g[1], sg["end"]) > max(g[0], sg["start"]) for g in (gt or []))
    seg_rows = "".join(
        f'<tr><td class="n muted">{i + 1}</td><td class="t">{_fmt_t(sg["start"])} – {_fmt_t(sg["end"])}</td>'
        f'<td class="n">{sg["end"] - sg["start"]:.1f}s</td>'
        f'<td class="n"><span class="score"><i style="width:{sg["max_score"] * 100:.0f}%"></i></span>{sg["max_score"]:.2f}</td>'
        f'<td>{e(sg["top_class"]["label_vi"]) if sg.get("top_class") else "—"}</td>'
        + (f'<td>{"<span class=" + chr(34) + "tag ok" + chr(34) + ">Đúng</span>" if overlap(sg) else "<span class=" + chr(34) + "tag bad" + chr(34) + ">Cảnh báo sai</span>"}</td>' if has_gt else "")
        + "</tr>"
        for i, sg in enumerate(segs)) or f'<tr><td colspan="6" class="empty">Không có đoạn nào vượt ngưỡng {threshold:.2f}</td></tr>'
    missed = "".join(f'<li>{_fmt_t(x["start"])} – {_fmt_t(x["end"])}</li>' for x in a.get("missed", []))
    missed_html = f'<p class="muted small">Đoạn thật bị bỏ sót: </p><ul class="inline">{missed}</ul>' if missed else ""

    # ---- loại bất thường
    tops = result.get("top_classes", [])
    top_p = max([c["prob"] for c in tops] or [1])
    classes = "".join(
        f'<div class="cls{" top" if i == 0 else ""}{" hit" if c.get("label") == label else ""}"><span class="name">{e(c["label_vi"])} <span class="muted">{e(c["label"])}</span></span>'
        f'<span class="track"><i style="width:{c["prob"] / top_p * 100:.1f}%"></i></span><span class="n">{c["prob"] * 100:.1f}%</span></div>'
        for i, c in enumerate(tops))

    # ---- thông số kỹ thuật (cuối báo cáo)
    def kv(rows):
        return "".join(f"<tr><th>{e(k)}</th><td>{e(str(val))}</td></tr>" for k, val in rows)
    info = kv([("Tên file", v["filename"]), ("Nguồn", "Video mẫu UCF-Crime" if v["source"] == "sample" else "Tải lên"),
               ("Lớp", f'{v.get("label_vi") or label} ({label})' if label else "—"), ("Thời lượng", _fmt_t(v["duration"])),
               ("Độ phân giải", f'{v["width"]}×{v["height"]}'), ("FPS", f'{v["fps"]:.2f}')])
    proc = kv([("Mô hình", m["name"]), ("Thiết bị", (run.get("device") or "—").upper()),
               ("Số snippet", f'{len(result["times"])} × {result.get("snippet_len", 16)} khung'),
               ("Điểm dùng", branch_name), ("Thời gian xử lý", f'{timing.get("total_s", "—")} s'),
               ("Giây xử lý / phút video", f'{timing.get("sec_per_min_video", "—")}')])

    return f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"/>
<title>Báo cáo – {e(v['filename'])} – {e(m['name'])}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet"/>
<style>
{REPORT_CSS}</style></head><body>
{'' if bare else '<div class="bar-top"><button onclick="window.print()">In / Lưu PDF</button></div>'}
<div class="page">
{_head("Báo cáo phát hiện bất thường", f"Lập lúc {now}")}
  <div class="facts">
    <div><span>Video</span><b title="{e(v['filename'])}">{e(v['filename'])}</b></div>
    <div><span>Mô hình</span><b>{e(m['name'])}</b></div>
    <div><span>Điểm dùng</span><b>Nhánh {branch.upper()}</b></div>
    <div><span>Ngưỡng cảnh báo</span><b>{threshold:.2f}</b></div>
  </div>
  <div class="summary"><p>{found}</p><p>{truth}</p></div>

  <section>
    <h2><span class="no">01</span>Chỉ số</h2>
    {metrics_html}

    <h2><span class="no">02</span>Điểm bất thường theo thời gian<span class="aux">{e(branch_name)}</span></h2>
    {_svg_chart(result, scores, threshold, segs, gt)}
    <div class="legend"><span><i style="background:{SERIES};height:2px"></i>Điểm bất thường</span>
      <span><i style="border-top:2px dashed {THR};height:0;border-radius:0"></i>Ngưỡng</span>
      <span><i style="background:{ALARM}"></i>Đoạn cảnh báo</span>
      {f'<span><i style="background:{GT_C}"></i>Bất thường thật</span>' if gt is not None else ''}</div>

    <h2><span class="no">03</span>Các đoạn cảnh báo<span class="aux">{len(segs)} đoạn</span></h2>
    <table><thead><tr><th class="n">#</th><th>Thời gian</th><th class="n">Độ dài</th><th class="n">Điểm cao nhất</th><th>Loại dự đoán</th>
      {'<th>Đối chiếu</th>' if has_gt else ''}</tr></thead><tbody>{seg_rows}</tbody></table>
    {missed_html}

    <h2><span class="no">04</span>Loại bất thường dự đoán<span class="aux">toàn video</span></h2>
    {classes}
    <p class="muted small">Trung bình xác suất nhánh A trên top-k snippet có điểm cao nhất (k = ⌊T/16⌋ + 1), bỏ lớp Normal.{' Dòng in đậm là lớp thật của video.' if label and label != 'Normal' else ''}</p>

    <h2><span class="no">05</span>Thông số</h2>
    <div class="cols"><table class="kv">{info}</table><table class="kv">{proc}</table></div>
  </section>
  <div class="foot"><span>VadCLIP Demo, phát hiện bất thường trong video</span><span>Lần chạy {e(run['id'])}</span></div>
</div>
{'<script>window.addEventListener("load", () => setTimeout(() => window.print(), 300));</script>' if auto_print else ''}
</body></html>"""

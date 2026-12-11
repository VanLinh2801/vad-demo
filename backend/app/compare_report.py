"""Báo cáo cho một phiên so sánh nhiều mô hình: HTML (xem/in PDF), CSV và Excel.

Tất cả dựng từ cùng một bảng dữ liệu (build) để ba định dạng luôn khớp nhau."""
import csv
import html
import io
from datetime import datetime
from typing import List, Optional

from . import metrics
from .report import ALARM, GT_C, INK, INK2, INK3, LINE, REPORT_CSS, THR, _fmt_t, _head

SERIES = ["#2f5fa7", "#17867f", "#7150b0", "#8a7a12"]

# key, nhãn, định dạng, hướng tốt (1 cao tốt, -1 thấp tốt, 0 trung tính), cần ground truth
METRICS = [
    ("auc_c", "AUC nhánh C", "pct", 1, True),
    ("ap_c", "AP nhánh C", "pct", 1, True),
    ("auc_a", "AUC nhánh A", "pct", 1, True),
    ("ap_a", "AP nhánh A", "pct", 1, True),
    ("iou", "IoU thời gian", "pct", 1, True),
    ("false_alarm_rate", "Tỉ lệ cảnh báo sai", "pct", -1, True),
    ("delay_s", "Độ trễ phát hiện", "sec", -1, True),
    ("n_false_alarm", "Số đoạn cảnh báo sai", "int", -1, True),
    ("n_missed", "Số đoạn bỏ sót", "int", -1, True),
    ("n_segments", "Số đoạn cảnh báo", "int", 0, False),
    ("alarm_seconds", "Thời gian cảnh báo", "sec", 0, False),
    ("max_score", "Điểm cao nhất", "num", 0, False),
    ("total_s", "Thời gian xử lý", "sec", -1, False),
]


def fmt(v, f) -> str:
    if v is None:
        return "—"
    if f == "pct":
        return f"{v * 100:.1f}%"
    if f == "sec":
        return f"{v:.1f}s"
    if f == "int":
        return str(int(v))
    return f"{v:.2f}"


def fmt_delta(d, f) -> str:
    if d is None:
        return "—"
    sign = "+" if d > 0 else "−" if d < 0 else "±"
    a = abs(d)
    if f == "pct":
        return f"{sign}{a * 100:.1f} điểm"
    if f == "sec":
        return f"{sign}{a:.1f}s"
    if f == "int":
        return f"{sign}{int(a)}"
    return f"{sign}{a:.2f}"


def judge(d, f, direction) -> str:
    """'up' tốt hơn, 'down' kém hơn, 'flat' không đổi / trung tính."""
    if d is None or direction == 0:
        return "flat"
    small = abs(d) < {"pct": 0.005, "sec": 0.05, "num": 0.005}.get(f, 0.5)
    if small:
        return "flat"
    return "up" if (d > 0) == (direction > 0) else "down"


def build(comp: dict, results: List[dict], threshold: float, branch: str, base: int) -> dict:
    """comp: {id, name, created_at, video, runs (run_out)}; results: kết quả thô theo thứ tự runs."""
    video = comp["video"]
    gt = video.get("gt")
    has_gt = gt is not None
    rows_a = []
    for r, res in zip(comp["runs"], results):
        a = metrics.compute(res, gt, threshold, branch)
        a["total_s"] = (r.get("timing") or {}).get("total_s")
        rows_a.append(a)
    base = min(max(base, 0), len(rows_a) - 1)
    table = []
    for key, label, f, direction, need_gt in METRICS:
        if need_gt and not has_gt:
            continue
        vals = [a.get(key) for a in rows_a]
        known = [v for v in vals if v is not None]
        best = None
        if direction and len(known) > 1 and len(set(known)) > 1:
            best = max(known) if direction > 0 else min(known)
        deltas = [None if (k == base or v is None or vals[base] is None) else v - vals[base] for k, v in enumerate(vals)]
        table.append({"key": key, "label": label, "fmt": f, "dir": direction, "group": "gt" if need_gt else "general",
                      "values": vals, "best": best, "deltas": deltas})
    return {"comp": comp, "video": video, "gt": gt, "has_gt": has_gt, "threshold": threshold, "branch": branch,
            "base": base, "analyses": rows_a, "results": results, "table": table,
            "models": [r["model"]["name"] for r in comp["runs"]]}


def _summary(d: dict) -> List[str]:
    models, A, b = d["models"], d["analyses"], d["base"]
    br = d["branch"]
    out = []
    if d["has_gt"]:
        key = f"auc_{br}"
        vals = [(a.get(key), k) for k, a in enumerate(A) if a.get(key) is not None]
        if vals:
            v, k = max(vals)
            line = f"Theo AUC nhánh {br.upper()}, <b>{html.escape(models[k])}</b> cao nhất với {v * 100:.1f}%"
            if k != b and A[b].get(key) is not None:
                line += f", hơn mốc {html.escape(models[b])} {(v - A[b][key]) * 100:.1f} điểm."
            elif len(vals) > 1:
                rest = sorted(vals, reverse=True)[1]
                line += f", hơn {html.escape(models[rest[1]])} {(v - rest[0]) * 100:.1f} điểm."
            else:
                line += "."
            out.append(line)
        fa = [(a.get("false_alarm_rate"), k) for k, a in enumerate(A) if a.get("false_alarm_rate") is not None]
        if fa:
            v, k = min(fa)
            out.append(f"Ít cảnh báo sai nhất: {html.escape(models[k])} ({v * 100:.1f}% khung bình thường bị cảnh báo).")
    else:
        out.append("Video chưa có ground truth nên chỉ so sánh được số đoạn và thời gian cảnh báo, chưa có AUC/AP.")
    out.append("; ".join(f"{html.escape(m)}: {a['n_segments']} đoạn, {a['alarm_seconds']:.1f}s" for m, a in zip(models, A))
               + f" vượt ngưỡng {d['threshold']:.2f}.")
    return out


def _chart(d: dict) -> str:
    """Nhiều đường điểm trên một trục + một làn cảnh báo cho mỗi mô hình + làn ground truth."""
    results, A, gt = d["results"], d["analyses"], d["gt"]
    br, thr = d["branch"], d["threshold"]
    n_lanes = len(results) + (1 if gt is not None else 0)
    W, l, r, t, ph = 1000, 150, 14, 10, 200
    lane_h, lane_gap = 12, 7
    lane_top = t + ph + 14
    H = lane_top + n_lanes * (lane_h + lane_gap) + 22
    pw = W - l - r
    dur = max([d["video"]["duration"]] + [res["times"][-1] + res["snippet_sec"] for res in results])
    X = lambda s: l + s / dur * pw  # noqa: E731
    Y = lambda v: t + (1 - v) * ph  # noqa: E731
    p = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" class="chart" font-family="IBM Plex Sans, Segoe UI, Arial">']
    for v in (0, .25, .5, .75, 1):
        p.append(f'<line x1="{l}" x2="{W - r}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{INK}" stroke-opacity="{.18 if v == 0 else .06}"/>'
                 f'<text x="{l - 8}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="11" fill="{INK3}">{v:g}</text>')
    for k, res in enumerate(results):
        sc = res["scores"].get(br) or res["scores"]["c"]
        dt = res["snippet_sec"]
        pts = " ".join(f"{X(tt + dt / 2):.1f},{Y(v):.1f}" for tt, v in zip(res["times"], sc))
        p.append(f'<polyline points="{pts}" fill="none" stroke="{SERIES[k % 4]}" stroke-width="1.7" stroke-linejoin="round" stroke-opacity=".95"/>')
    p.append(f'<line x1="{l}" x2="{W - r}" y1="{Y(thr):.1f}" y2="{Y(thr):.1f}" stroke="{THR}" stroke-dasharray="6 4" stroke-width="1.3"/>')
    p.append(f'<text x="{W - r}" y="{Y(thr) - 5:.1f}" text-anchor="end" font-size="11" fill="{THR}">ngưỡng {thr:.2f}</text>')
    lanes = [(d["models"][k], SERIES[k % 4], [(s["start"], s["end"]) for s in a["segments"]]) for k, a in enumerate(A)]
    if gt is not None:
        lanes.append(("Bất thường thật", GT_C, [tuple(g) for g in gt]))
    for k, (name, color, items) in enumerate(lanes):
        y = lane_top + k * (lane_h + lane_gap)
        label = name if len(name) <= 20 else name[:19] + "…"
        p.append(f'<circle cx="8" cy="{y + lane_h / 2:.1f}" r="4" fill="{color}"/>'
                 f'<text x="18" y="{y + lane_h - 1}" font-size="12" fill="{INK2}">{html.escape(label)}</text>')
        p.append(f'<rect x="{l}" y="{y}" width="{pw}" height="{lane_h}" rx="2" fill="#eef0f3"/>')
        for s0, s1 in items:
            p.append(f'<rect x="{X(s0):.1f}" y="{y}" width="{max(X(s1) - X(s0), 1.5):.1f}" height="{lane_h}" rx="2" fill="{color}"/>')
    step = max(5, int(dur / 8 / 5 + 1) * 5)
    for sec in range(0, int(dur) + 1, step):
        anchor = "end" if X(sec) > W - r - 20 else "middle"
        p.append(f'<text x="{X(sec):.1f}" y="{H - 6}" text-anchor="{anchor}" font-size="11" fill="{INK3}">{sec // 60:02d}:{sec % 60:02d}</text>')
    p.append("</svg>")
    return "".join(p)


EXTRA_CSS = f"""
  .mcards {{ display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 10px; }}
  .mcard {{ border: 1px solid {LINE}; border-radius: 8px; padding: 10px 12px; border-top: 3px solid var(--c); }}
  .mcard .nm {{ font-weight: 600; display: flex; justify-content: space-between; gap: 8px; }}
  .mcard .nm span {{ font-weight: 400; font-size: 8pt; color: {INK3}; }}
  .mcard .big {{ font-size: 18pt; font-weight: 600; letter-spacing: -.01em; margin-top: 4px; }}
  .mcard .lb {{ font-size: 8.5pt; color: {INK2}; }}
  .mcard .row2 {{ display: flex; gap: 14px; font-size: 9pt; color: {INK2}; margin-top: 4px; }}
  .mcard .row2 b {{ color: {INK}; font-weight: 500; }}
  .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; vertical-align: 1px; }}
  td.best {{ font-weight: 700; }}
  .dl {{ display: inline-block; font-size: 8pt; font-weight: 600; padding: 0 6px; border-radius: 8px; margin-left: 6px; }}
  .dl.up {{ background: #e4f3ea; color: {GT_C}; }} .dl.down {{ background: #fbe9e6; color: {ALARM}; }} .dl.flat {{ background: #f1f2f4; color: {INK3}; }}
  tr.grp td {{ background: #f7f8fa; font-size: 8.5pt; font-weight: 600; color: {INK2}; }}
  .summary p b {{ font-weight: 600; }}
"""


def html_report(d: dict, bare: bool = False) -> str:
    e = html.escape
    comp, video, models, A, b = d["comp"], d["video"], d["models"], d["analyses"], d["base"]
    br, thr = d["branch"], d["threshold"]
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    title = comp.get("name") or "So sánh mô hình"
    main_key = f"auc_{br}" if d["has_gt"] else "n_segments"
    main_fmt, main_lb = ("pct", f"AUC nhánh {br.upper()}") if d["has_gt"] else ("int", "Số đoạn cảnh báo")

    cards = "".join(
        f'<div class="mcard" style="--c:{SERIES[k % 4]}"><div class="nm">{e(m)}<span>{"mốc" if k == b else ""}</span></div>'
        f'<div class="lb">{main_lb}</div><div class="big">{fmt(A[k].get(main_key), main_fmt)}</div>'
        + (f'<div class="row2"><span>AP <b>{fmt(A[k].get("ap_" + br), "pct")}</b></span><span>IoU <b>{fmt(A[k].get("iou"), "pct")}</b></span>'
           f'<span>Sai <b>{fmt(A[k].get("false_alarm_rate"), "pct")}</b></span></div>' if d["has_gt"] else
           f'<div class="row2"><span>Cảnh báo <b>{A[k]["alarm_seconds"]:.1f}s</b></span><span>Max <b>{A[k]["max_score"]:.2f}</b></span></div>')
        + "</div>" for k, m in enumerate(models))

    order = [b] + [k for k in range(len(models)) if k != b]
    head = "".join(f'<th class="n"><span class="dot" style="background:{SERIES[k % 4]}"></span>{e(models[k])}'
                   + ('<div class="muted small" style="font-weight:400">mốc</div>' if k == b else "") + "</th>" for k in order)
    body = []
    for grp, gname in (("gt", "Theo ground truth"), ("general", "Chung")):
        rows = [r for r in d["table"] if r["group"] == grp]
        if not rows:
            continue
        body.append(f'<tr class="grp"><td colspan="{len(order) + 1}">{gname}</td></tr>')
        for r in rows:
            cells = []
            for k in order:
                v = r["values"][k]
                cls = ' best' if r["best"] is not None and v == r["best"] else ""
                dl = ""
                if r["deltas"][k] is not None:
                    dl = f'<span class="dl {judge(r["deltas"][k], r["fmt"], r["dir"])}">{fmt_delta(r["deltas"][k], r["fmt"]).replace(" điểm", "")}</span>'
                cells.append(f'<td class="n{cls}">{fmt(v, r["fmt"])}{dl}</td>')
            body.append(f'<tr><td>{e(r["label"])}</td>{"".join(cells)}</tr>')

    gt = d["gt"]

    def gt_tag(s):
        if gt is None:
            return ""
        hit = any(min(g[1], s["end"]) > max(g[0], s["start"]) for g in gt)
        return '<td><span class="tag ok">Đúng</span></td>' if hit else '<td><span class="tag bad">Cảnh báo sai</span></td>'
    seg_rows = []
    for k, a in enumerate(A):
        segs = a["segments"]
        if not segs:
            seg_rows.append(f'<tr><td><span class="dot" style="background:{SERIES[k % 4]}"></span>{e(models[k])}</td>'
                            f'<td colspan="{5 if gt is not None else 4}" class="muted">Không có đoạn nào vượt ngưỡng</td></tr>')
        for i, s in enumerate(segs):
            seg_rows.append(
                f'<tr><td>{f"<span class=dot style=background:{SERIES[k % 4]}></span>{e(models[k])}" if i == 0 else ""}</td>'
                f'<td class="t">{_fmt_t(s["start"])} – {_fmt_t(s["end"])}</td><td class="n">{s["end"] - s["start"]:.1f}s</td>'
                f'<td class="n">{s["max_score"]:.2f}</td><td>{e(s["top_class"]["label_vi"]) if s.get("top_class") else "—"}</td>{gt_tag(s)}</tr>')

    runs = comp["runs"]
    tech = "".join(
        f'<tr><td><span class="dot" style="background:{SERIES[k % 4]}"></span>{e(r["model"]["name"])}</td><td>{e((r.get("device") or "—").upper())}</td>'
        f'<td class="n">{len(d["results"][k]["times"])}</td><td class="n">{fmt((r.get("timing") or {}).get("total_s"), "sec")}</td>'
        f'<td class="muted">{e(r["id"])}</td></tr>' for k, r in enumerate(runs))

    gt_text = ("chưa có ground truth" if gt is None else "bình thường toàn video" if not gt
               else ", ".join(f"{_fmt_t(a)}–{_fmt_t(b2)}" for a, b2 in gt))
    return f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"/>
<title>So sánh – {e(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet"/>
<style>
{REPORT_CSS}{EXTRA_CSS}</style></head><body>
{'' if bare else '<div class="bar-top"><button onclick="window.print()">In / Lưu PDF</button></div>'}
<div class="page">
{_head("Báo cáo so sánh mô hình", f"{title}. Lập lúc {now}")}
  <div class="facts">
    <div><span>Video</span><b title="{e(video['filename'])}">{e(video['filename'])}</b></div>
    <div><span>Bất thường thật</span><b>{e(gt_text)}</b></div>
    <div><span>Điểm dùng</span><b>Nhánh {br.upper()}</b></div>
    <div><span>Ngưỡng cảnh báo</span><b>{thr:.2f}</b></div>
  </div>
  <div class="summary">{"".join(f"<p>{x}</p>" for x in _summary(d))}</div>
  <section>
    <h2><span class="no">01</span>Tổng quan<span class="aux">{len(models)} mô hình, mốc: {e(models[b])}</span></h2>
    <div class="mcards" style="--n:{min(len(models), 4)}">{cards}</div>

    <h2><span class="no">02</span>Điểm bất thường theo thời gian<span class="aux">{"Nhánh C, sigmoid(logits1)" if br == "c" else "Nhánh A, 1 − P(Normal)"}</span></h2>
    {_chart(d)}

    <h2><span class="no">03</span>Chỉ số<span class="aux">giá trị tốt nhất in đậm, ô màu là chênh lệch so với mốc</span></h2>
    <table><thead><tr><th>Chỉ số</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>

    <h2><span class="no">04</span>Các đoạn cảnh báo</h2>
    <table><thead><tr><th>Mô hình</th><th>Thời gian</th><th class="n">Độ dài</th><th class="n">Điểm cao nhất</th><th>Loại dự đoán</th>
      {'<th>Đối chiếu</th>' if gt is not None else ''}</tr></thead><tbody>{"".join(seg_rows)}</tbody></table>

    <h2><span class="no">05</span>Thông số</h2>
    <table><thead><tr><th>Mô hình</th><th>Thiết bị</th><th class="n">Số snippet</th><th class="n">Thời gian xử lý</th><th>Lần chạy</th></tr></thead><tbody>{tech}</tbody></table>
  </section>
  <div class="foot"><span>VadCLIP Demo, phát hiện bất thường trong video</span><span>Phiên so sánh {e(comp['id'])}</span></div>
</div>
</body></html>"""


def csv_export(d: dict) -> str:
    """CSV dễ đọc: vài dòng thông tin, rồi bảng chỉ số (mỗi dòng một chỉ số, mỗi cột một mô hình)."""
    models, b = d["models"], d["base"]
    order = [b] + [k for k in range(len(models)) if k != b]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Báo cáo so sánh mô hình", d["comp"].get("name") or d["comp"]["id"]])
    w.writerow(["Video", d["video"]["filename"]])
    w.writerow(["Điểm dùng", f"Nhánh {d['branch'].upper()}"])
    w.writerow(["Ngưỡng cảnh báo", f"{d['threshold']:.2f}"])
    w.writerow(["Mốc so sánh", models[b]])
    w.writerow([])
    head = ["Chỉ số"] + [models[k] + (" (mốc)" if k == b else "") for k in order]
    head += [f"Chênh lệch {models[k]}" for k in order[1:]]
    w.writerow(head)
    for r in d["table"]:
        row = [r["label"]] + [fmt(r["values"][k], r["fmt"]) for k in order]
        row += [fmt_delta(r["deltas"][k], r["fmt"]) for k in order[1:]]
        w.writerow(row)
    w.writerow([])
    w.writerow(["Đoạn cảnh báo"])
    w.writerow(["Mô hình", "Bắt đầu", "Kết thúc", "Độ dài (s)", "Điểm cao nhất", "Loại dự đoán"])
    for k, a in enumerate(d["analyses"]):
        for s in a["segments"]:
            w.writerow([models[k], _fmt_t(s["start"]), _fmt_t(s["end"]), f'{s["end"] - s["start"]:.1f}',
                        f'{s["max_score"]:.2f}', s["top_class"]["label_vi"] if s.get("top_class") else ""])
    return "﻿" + buf.getvalue()


def xlsx_export(d: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    models, b, A = d["models"], d["base"], d["analyses"]
    order = [b] + [k for k in range(len(models)) if k != b]
    dark = PatternFill("solid", fgColor="15181C")
    soft = PatternFill("solid", fgColor="F4F5F7")
    thin = Side(style="thin", color="DFE3E8")
    line = Border(bottom=thin)
    white_b = Font(bold=True, color="FFFFFF")
    green, red, grey = Font(color="2A8656", bold=True), Font(color="C8321F", bold=True), Font(color="848C97")
    numfmt = {"pct": "0.0%", "sec": '0.0"s"', "int": "0", "num": "0.00"}

    wb = Workbook()
    ws = wb.active
    ws.title = "So sánh"
    ws["A1"] = "Báo cáo so sánh mô hình"
    ws["A1"].font = Font(bold=True, size=15)
    ws["A2"] = d["comp"].get("name") or d["comp"]["id"]
    ws["A2"].font = Font(color="4F5762")
    info = [("Video", d["video"]["filename"]), ("Điểm dùng", f"Nhánh {d['branch'].upper()}"),
            ("Ngưỡng cảnh báo", d["threshold"]), ("Mốc so sánh", models[b]),
            ("Lập lúc", datetime.now().strftime("%d/%m/%Y %H:%M"))]
    for i, (k, v) in enumerate(info, start=4):
        ws.cell(i, 1, k).font = Font(color="4F5762")
        c = ws.cell(i, 2, v)
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="left")
        if isinstance(v, float):
            c.number_format = "0.00"
    r0 = 4 + len(info) + 1
    heads = ["Chỉ số"] + [models[k] + (" (mốc)" if k == b else "") for k in order] + [f"Δ {models[k]}" for k in order[1:]]
    for j, h in enumerate(heads, start=1):
        c = ws.cell(r0, j, h)
        c.fill, c.font = dark, white_b
        c.alignment = Alignment(horizontal="left" if j == 1 else "right", vertical="center", wrap_text=True)
    for j, k in enumerate(order, start=2):   # vạch màu mô hình dưới tiêu đề
        ws.cell(r0 + 1, j).fill = PatternFill("solid", fgColor=SERIES[k % 4][1:])
    ws.row_dimensions[r0 + 1].height = 4
    ws.row_dimensions[r0].height = 30
    row = r0 + 2
    for grp, gname in (("gt", "Theo ground truth"), ("general", "Chung")):
        items = [r for r in d["table"] if r["group"] == grp]
        if not items:
            continue
        c = ws.cell(row, 1, gname)
        c.font = Font(bold=True, color="4F5762")
        for j in range(1, len(heads) + 1):
            ws.cell(row, j).fill = soft
        row += 1
        for r in items:
            ws.cell(row, 1, r["label"]).border = line
            for j, k in enumerate(order, start=2):
                v = r["values"][k]
                c = ws.cell(row, j, v if v is not None else "—")
                c.number_format = numfmt[r["fmt"]]
                c.alignment = Alignment(horizontal="right")
                c.border = line
                if r["best"] is not None and v == r["best"]:
                    c.font = Font(bold=True)
            for j, k in enumerate(order[1:], start=2 + len(order)):
                dv = r["deltas"][k]
                c = ws.cell(row, j, (dv * 100 if r["fmt"] == "pct" else dv) if dv is not None else "—")
                c.number_format = '+0.0" điểm";-0.0" điểm";0.0' if r["fmt"] == "pct" else ("+" + numfmt[r["fmt"]] + ";-" + numfmt[r["fmt"]] + ";0")
                c.alignment = Alignment(horizontal="right")
                c.border = line
                c.font = {"up": green, "down": red}.get(judge(dv, r["fmt"], r["dir"]), grey)
            row += 1
    ws.cell(row + 1, 1, "Ô in đậm là giá trị tốt nhất. Δ là chênh lệch so với mốc: xanh tốt hơn, đỏ kém hơn.").font = Font(italic=True, color="848C97")
    ws.column_dimensions["A"].width = 26
    for j in range(2, len(heads) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 22
    ws.freeze_panes = ws.cell(r0 + 1, 2)

    # sheet 2: đoạn cảnh báo
    w2 = wb.create_sheet("Đoạn cảnh báo")
    h2 = ["Mô hình", "Bắt đầu", "Kết thúc", "Độ dài (s)", "Điểm cao nhất", "Loại dự đoán"] + (["Đối chiếu"] if d["gt"] is not None else [])
    for j, h in enumerate(h2, start=1):
        c = w2.cell(1, j, h)
        c.fill, c.font = dark, white_b
    rr = 2
    for k, a in enumerate(A):
        for s in a["segments"]:
            vals = [models[k], _fmt_t(s["start"]), _fmt_t(s["end"]), round(s["end"] - s["start"], 1), round(s["max_score"], 3),
                    s["top_class"]["label_vi"] if s.get("top_class") else ""]
            if d["gt"] is not None:
                hit = any(min(g[1], s["end"]) > max(g[0], s["start"]) for g in d["gt"])
                vals.append("Đúng" if hit else "Cảnh báo sai")
            for j, v in enumerate(vals, start=1):
                c = w2.cell(rr, j, v)
                c.border = line
            w2.cell(rr, 1).font = Font(bold=True, color=SERIES[k % 4][1:])
            if d["gt"] is not None:
                w2.cell(rr, 7).font = green if vals[-1] == "Đúng" else red
            rr += 1
    for j, wd in enumerate([26, 12, 12, 12, 14, 22, 14], start=1):
        w2.column_dimensions[get_column_letter(j)].width = wd
    w2.freeze_panes = "A2"

    # sheet 3: điểm theo snippet (dữ liệu thô để tự vẽ đồ thị)
    w3 = wb.create_sheet("Điểm theo snippet")
    res0 = d["results"][0]
    h3 = ["Bắt đầu (s)"] + models + (["Ground truth"] if d["gt"] is not None else [])
    for j, h in enumerate(h3, start=1):
        c = w3.cell(1, j, h)
        c.fill, c.font = dark, white_b
    n = min(len(res["times"]) for res in d["results"])
    for i in range(n):
        t0 = res0["times"][i]
        w3.cell(i + 2, 1, round(t0, 3))
        for k, res in enumerate(d["results"]):
            sc = res["scores"].get(d["branch"]) or res["scores"]["c"]
            w3.cell(i + 2, k + 2, round(float(sc[i]), 4)).number_format = "0.000"
        if d["gt"] is not None:
            mid = t0 + res0["snippet_sec"] / 2
            w3.cell(i + 2, len(models) + 2, int(any(a <= mid < b2 for a, b2 in d["gt"])))
    for j in range(1, len(h3) + 1):
        w3.column_dimensions[get_column_letter(j)].width = 18 if j > 1 else 12
    w3.freeze_panes = "B2"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

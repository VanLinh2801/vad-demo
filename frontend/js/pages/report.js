import { api } from "../api.js";
import { setCrumbs } from "../main.js";
import { $, $$, esc, toast } from "../util.js";

/* Xem báo cáo ngay trong web (không mở tab mới vì nhiều trình duyệt nhúng chặn cửa sổ bật lên),
 * kèm các nút tải file. Mọi file đều tải từ server (kể cả PDF: trình duyệt dựng bằng html2pdf.js
 * rồi gửi lên server) vì trình duyệt nhúng không lưu được file tạo bằng JavaScript. */

/** #/runs/:id/report?t=&b=[&pdf=1] */
export async function render(view, [id, query]) {
  const q = new URLSearchParams(query || "");
  const t = parseFloat(q.get("t") || "0.5"), b = q.get("b") === "a" ? "a" : "c";
  let run;
  try { run = await api.get(`/api/runs/${id}`); } catch (e) { return fail(view, e); }
  const qs = `threshold=${t}&branch=${b}`;
  return show(view, {
    crumbs: [{ label: "Lịch sử", href: "#/history" }, { label: run.video.filename, href: `#/runs/${id}` }, { label: "Báo cáo" }],
    title: "Báo cáo", meta: [run.video.filename, run.model.name, `Nhánh ${b.toUpperCase()}, ngưỡng ${t.toFixed(2)}`],
    back: [`#/runs/${id}`, "Về kết quả"],
    frame: `/api/runs/${id}/report?${qs}&bare=1`,
    files: [
      { label: "CSV theo snippet", ext: "CSV", url: `/api/runs/${id}/export.csv?${qs}`, note: "Điểm từng snippet, dùng để vẽ lại đồ thị" },
      { label: "Trang HTML", ext: "HTML", url: `/api/runs/${id}/report?${qs}&download=1`, note: "Mở được bằng mọi trình duyệt" },
    ],
    pdf: `/api/runs/${id}/report.pdf`, autoPdf: q.get("pdf") === "1",
  });
}

/** #/compare/:id/report?t=&b=&base= */
export async function renderCompare(view, [id, query]) {
  const q = new URLSearchParams(query || "");
  const t = parseFloat(q.get("t") || "0.5"), b = q.get("b") === "a" ? "a" : "c", base = q.get("base") || "";
  let c;
  try { c = await api.get(`/api/comparisons/${id}`); } catch (e) { return fail(view, e); }
  const qs = `threshold=${t}&branch=${b}${base ? `&base=${encodeURIComponent(base)}` : ""}`;
  const baseRun = c.runs.find((r) => r.id === base) || c.runs[0];
  return show(view, {
    crumbs: [{ label: "So sánh", href: "#/compare" }, { label: c.name || c.video.filename, href: `#/compare/${id}` }, { label: "Báo cáo" }],
    title: "Báo cáo so sánh", meta: [c.video.filename, `${c.runs.length} mô hình, mốc ${baseRun.model.name}`, `Nhánh ${b.toUpperCase()}, ngưỡng ${t.toFixed(2)}`],
    back: [`#/compare/${id}`, "Về so sánh"],
    frame: `/api/comparisons/${id}/report?${qs}&bare=1`,
    files: [
      { label: "Excel", ext: "XLSX", url: `/api/comparisons/${id}/export.xlsx?${qs}`, note: "Bảng chỉ số đã định dạng, đoạn cảnh báo, điểm từng snippet" },
      { label: "CSV", ext: "CSV", url: `/api/comparisons/${id}/export.csv?${qs}`, note: "Bảng chỉ số dạng chữ, tiêu đề tiếng Việt" },
      { label: "Trang HTML", ext: "HTML", url: `/api/comparisons/${id}/report?${qs}&download=1`, note: "Giống bản xem bên dưới" },
    ],
    pdf: `/api/comparisons/${id}/report.pdf`, autoPdf: q.get("pdf") === "1",
  });
}

function fail(view, e) {
  view.innerHTML = `<div class="callout danger"><i class="ic ic-alert"></i><div>${esc(e.message)}</div></div>`;
}

function show(view, o) {
  setCrumbs(o.crumbs);
  view.innerHTML = `
    <div class="page-head">
      <div><h1>${esc(o.title)}</h1><div class="meta">${o.meta.map((m) => `<span>${esc(m)}</span>`).join("")}</div></div>
      <a class="btn ghost" href="${o.back[0]}"><i class="ic ic-back"></i>${esc(o.back[1])}</a>
    </div>
    <div class="dl-row">
      <button class="dl-card primary" id="dl-pdf"><span class="dl-ext">PDF</span><span class="dl-txt"><b>PDF khổ A4</b><small id="pdf-note">Giống bản xem bên dưới, để in hoặc nộp</small></span></button>
      ${o.files.map((f) => `<a class="dl-card" href="${esc(api.url(f.url))}"><span class="dl-ext">${f.ext}</span>
        <span class="dl-txt"><b>${esc(f.label)}</b><small>${esc(f.note)}</small></span></a>`).join("")}
    </div>
    <div class="report-wrap"><iframe id="frame" class="report-frame" title="Báo cáo" src="${esc(api.url(o.frame))}"></iframe></div>`;

  const frame = $("#frame", view);
  const ready = new Promise((res) => frame.addEventListener("load", res, { once: true }));
  const fit = () => { try { frame.style.height = `${frame.contentDocument.documentElement.scrollHeight + 8}px`; } catch { /* bỏ qua */ } };
  ready.then(() => { fit(); setTimeout(fit, 600); });
  window.addEventListener("resize", fit);
  $$(".dl-card[href]", view).forEach((a) => a.addEventListener("click", () => toast("Đang tải file…")));

  async function makePdf() {
    const btn = $("#dl-pdf", view), note = $("#pdf-note", view), old = note.textContent;
    if (btn.disabled) return;
    btn.disabled = true; note.textContent = "Đang tạo PDF, chờ vài giây…";
    try {
      await ready;
      const win = frame.contentWindow, doc = frame.contentDocument;
      if (!win.html2pdf) {
        await new Promise((res, rej) => {
          const s = doc.createElement("script");
          s.src = new URL("vendor/html2pdf.bundle.min.js", location.href).href;
          s.onload = res; s.onerror = () => rej(new Error("Không nạp được thư viện tạo PDF"));
          doc.head.append(s);
        });
      }
      try { await doc.fonts.ready; } catch { /* bỏ qua */ }
      const st = doc.createElement("style");   // bỏ khung bo góc của bản xem trên web khi in A4
      st.textContent = "body{background:#fff}.page{margin:0;max-width:none;border-radius:0;box-shadow:none}";
      doc.head.append(st);
      const blob = await win.html2pdf().set({
        margin: [8, 0, 10, 0],
        image: { type: "jpeg", quality: 0.96 },
        html2canvas: { scale: 2, backgroundColor: "#ffffff", useCORS: true },
        jsPDF: { unit: "mm", format: "a4", orientation: "portrait" },
        pagebreak: { mode: ["css", "legacy"], avoid: ["tr", ".tile", ".mcard", "svg", "h2", ".summary", ".cls"] },
      }).from(doc.querySelector(".page")).outputPdf("blob");
      st.remove();
      const res = await fetch(api.url(o.pdf), { method: "POST", body: blob, headers: { "Content-Type": "application/pdf" } });
      if (!res.ok) throw new Error("Server không nhận được file PDF");
      const { url } = await res.json();
      location.href = api.url(url);
      toast("Đã tạo PDF, đang tải về");
    } catch (e) {
      toast(e.message || "Không tạo được PDF", "error");
    } finally {
      btn.disabled = false; note.textContent = old;
    }
  }
  $("#dl-pdf", view).onclick = makePdf;
  if (o.autoPdf) makePdf();
  return () => window.removeEventListener("resize", fit);
}

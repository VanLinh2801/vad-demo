"""FastAPI: REST API + phục vụ giao diện tĩnh.

Chạy local:  uvicorn app.main:app --app-dir backend --reload
Tài liệu API tự sinh: /docs
"""
import hashlib
import os
import threading
import uuid
from urllib.parse import quote
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from pydantic import BaseModel
from sqlmodel import Session, func, select

from . import catalog, compare_report, config, db, hooks, metrics, report, storage
from .db import Comparison, Model, Run, RunMetrics, Video
from .detectors.registry import Registry
from .labels import LABELS_VI
from .video_io import VideoError
from .worker import Worker, load_result, store_metrics

ALLOWED_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

registry = Registry()
worker = Worker(registry)


def _preload() -> None:
    try:
        registry.get(None)
        print(f"[startup] đã nạp '{registry.default_key}' trên {registry.device}")
    except Exception as exc:  # noqa: BLE001
        print(f"[startup] không nạp được mô hình: {exc}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    catalog.sync_models(registry)
    catalog.sync_samples()
    worker.recover()
    hooks.persist(0)
    if os.getenv("PRELOAD", "1") == "1":
        threading.Thread(target=_preload, daemon=True).start()
    yield


app = FastAPI(title="VadCLIP Demo API", version="2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
SessionDep = Depends(db.get_session)


# ================================================================ serializers
def video_out(v: Video, n_runs: Optional[int] = None) -> dict:
    d = {"id": v.id, "filename": v.filename, "source": v.source, "sample_id": v.sample_id,
         "label": v.label, "label_vi": LABELS_VI.get(v.label, v.label) if v.label else None,
         "duration": v.duration, "fps": v.fps, "frames": v.frames, "width": v.width, "height": v.height,
         "size_mb": round(v.size_bytes / 1048576, 2),
         "has_file": bool(v.path and Path(v.path).exists()),
         "gt": v.gt, "url": f"/api/videos/{v.id}/file",
         "created_at": v.created_at.isoformat()}
    if n_runs is not None:
        d["n_runs"] = n_runs
    return d


def model_out(m: Model) -> dict:
    return {"key": m.key, "name": m.name, "description": m.description, "kind": m.kind,
            "available": m.available, "error": registry.errors.get(m.key),
            "loaded": bool(registry.detectors.get(m.key) and registry.detectors[m.key].loaded)}


def metrics_out(m: Optional[RunMetrics]) -> Optional[dict]:
    if m is None:
        return None
    d = m.model_dump(exclude={"run_id"})
    d["top_class_vi"] = LABELS_VI.get(m.top_class, m.top_class) if m.top_class else None
    return d


def run_out(s: Session, r: Run) -> dict:
    v, m = s.get(Video, r.video_id), s.get(Model, r.model_id)
    stage, prog, msg = worker.live.get(r.id, (r.status, 1.0 if r.status == "done" else 0.0, ""))
    d = {"id": r.id, "status": r.status, "stage": stage, "progress": round(prog, 3), "message": msg,
         "error": r.error, "threshold": r.threshold, "config": r.config_key, "device": r.device,
         "n_snippets": r.n_snippets,
         "timing": {"extract_s": r.extract_s, "model_s": r.model_s, "total_s": r.total_s},
         "created_at": r.created_at.isoformat(),
         "finished_at": r.finished_at.isoformat() if r.finished_at else None,
         "video": video_out(v), "model": {"key": m.key, "name": m.name},
         "metrics": metrics_out(s.get(RunMetrics, r.id))}
    if r.status == "queued":
        d["queue_position"] = worker.queue_position(r.id)
    return d


def _get_run(s: Session, run_id: str) -> Run:
    r = s.get(Run, run_id)
    if r is None:
        raise HTTPException(404, "Không tìm thấy lần chạy")
    return r


def _get_video(s: Session, video_id: int) -> Video:
    v = s.get(Video, video_id)
    if v is None:
        raise HTTPException(404, "Không tìm thấy video")
    return v


def _submit(video_id: int, model_key: Optional[str], force: bool = False):
    key = model_key or registry.default_key
    try:
        return worker.submit(video_id, key, force=force)
    except KeyError:
        raise HTTPException(404, f"Không có mô hình '{key}'")
    except LookupError:
        raise HTTPException(404, "Không tìm thấy video")
    except FileNotFoundError as exc:
        raise HTTPException(410, str(exc))


# ===================================================================== system
@app.get("/api/health", tags=["system"])
def health(s: Session = SessionDep):
    busy = s.exec(select(func.count()).select_from(Run).where(Run.status.in_(["queued", "running"]))).one()
    used = s.exec(select(func.coalesce(func.sum(Video.size_bytes), 0))
                  .where(Video.source == "upload", Video.path.is_not(None))).one()
    return {"ok": True, "device": registry.device, "mock": registry.is_mock,
            "default_model": registry.default_key, "config": f"{config.FRAME_SAMPLING}/{config.CROP}",
            "busy": busy, "max_upload_mb": config.MAX_UPLOAD_MB, "max_duration_s": config.MAX_DURATION_S,
            "storage_used_mb": round(used / 1048576, 1), "storage_limit_gb": config.MAX_STORAGE_GB}


@app.get("/api/models", tags=["system"])
def list_models(s: Session = SessionDep):
    ms = s.exec(select(Model).order_by(Model.id)).all()
    return {"default": registry.default_key, "models": [model_out(m) for m in ms if m.available]}


# ===================================================================== videos
@app.post("/api/videos", status_code=201, tags=["videos"])
async def upload_video(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Định dạng {ext or '(không rõ)'} không hỗ trợ. Dùng: {', '.join(sorted(ALLOWED_EXT))}")
    tmp = config.UPLOADS_DIR / f"tmp_{uuid.uuid4().hex}{ext}"
    sha, size, limit = hashlib.sha256(), 0, config.MAX_UPLOAD_MB * 1048576
    with tmp.open("wb") as out:
        while chunk := await file.read(1048576):
            size += len(chunk)
            if size > limit:
                out.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, f"File vượt quá {config.MAX_UPLOAD_MB} MB")
            sha.update(chunk)
            out.write(chunk)
    if size == 0:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, "File rỗng")
    try:
        v = storage.ingest_upload(tmp, file.filename or tmp.name, sha.hexdigest(), size)
    except VideoError as exc:
        raise HTTPException(422, str(exc))
    hooks.persist()
    return video_out(v)


@app.get("/api/videos", tags=["videos"])
def list_videos(source: Optional[str] = None, q: Optional[str] = None,
                limit: int = Query(0, ge=0, le=1000), offset: int = Query(0, ge=0), s: Session = SessionDep):
    term = q
    stmt = select(Video).order_by(Video.created_at.desc())
    if source:
        stmt = stmt.where(Video.source == source)
    counts = dict(s.exec(select(Run.video_id, func.count()).group_by(Run.video_id)).all())
    vids = s.exec(stmt).all()
    if term:
        t = term.lower()
        vids = [v for v in vids if t in v.filename.lower() or t in (v.label or "").lower()]
    if source == "sample":
        vids = sorted(vids, key=lambda v: (v.label == "Normal", v.label or "", v.filename))
    total = len(vids)
    vids = vids[offset:offset + limit] if limit else vids[offset:]
    return {"videos": [video_out(v, counts.get(v.id, 0)) for v in vids], "total": total,
            "offset": offset, "limit": limit}


@app.get("/api/videos/{video_id}", tags=["videos"])
def get_video(video_id: int, s: Session = SessionDep):
    return video_out(_get_video(s, video_id))


@app.get("/api/videos/{video_id}/file", tags=["videos"])
def video_file(video_id: int, s: Session = SessionDep):
    v = _get_video(s, video_id)
    if not v.path or not Path(v.path).exists():
        raise HTTPException(410, "File video không còn trên server")
    return FileResponse(v.path, filename=v.filename)


class GTBody(BaseModel):
    segments: Optional[List[List[float]]] = None   # None = xoá ground truth


@app.put("/api/videos/{video_id}/gt", tags=["videos"])
def set_ground_truth(video_id: int, body: GTBody, s: Session = SessionDep):
    v = _get_video(s, video_id)
    if v.source == "sample":
        raise HTTPException(400, "Không sửa ground truth của video mẫu")
    if body.segments is not None:
        segs = []
        for seg in body.segments:
            if len(seg) != 2 or not (0 <= seg[0] < seg[1] <= v.duration + 0.5):
                raise HTTPException(422, f"Đoạn không hợp lệ: {seg} (thời lượng {v.duration:.1f}s)")
            segs.append([round(seg[0], 2), round(min(seg[1], v.duration), 2)])
        v.gt_json = __import__("json").dumps(sorted(segs))
    else:
        v.gt_json = None
    s.add(v)
    for r in s.exec(select(Run).where(Run.video_id == v.id, Run.status == "done")).all():
        res = load_result(r)
        if res:
            store_metrics(s, r, v, res)
    s.commit()
    hooks.persist()
    return video_out(v)


@app.delete("/api/videos/{video_id}", tags=["videos"])
def delete_video(video_id: int, s: Session = SessionDep):
    v = _get_video(s, video_id)
    if v.source == "sample":
        raise HTTPException(400, "Không xoá video mẫu")
    for r in s.exec(select(Run).where(Run.video_id == v.id)).all():
        _delete_run(s, r)
    for c in s.exec(select(Comparison).where(Comparison.video_id == v.id)).all():
        s.delete(c)
    storage.delete_video_file(v)
    s.delete(v)
    s.commit()
    hooks.persist()
    return {"ok": True}


# ======================================================================= runs
class RunBody(BaseModel):
    video_id: int
    model: Optional[str] = None
    force: bool = False


@app.post("/api/runs", status_code=202, tags=["runs"])
def create_run(body: RunBody, s: Session = SessionDep):
    run, reused = _submit(body.video_id, body.model, body.force)
    d = run_out(s, s.get(Run, run.id))
    d["reused"] = reused
    return d


@app.get("/api/runs", tags=["runs"])
def list_runs(model: Optional[str] = None, status: Optional[str] = None,
              has_gt: Optional[bool] = None, video_id: Optional[int] = None,
              q: Optional[str] = None, sort: str = "-created",
              limit: int = Query(200, le=1000), offset: int = Query(0, ge=0), s: Session = SessionDep):
    stmt = select(Run, Video, Model, RunMetrics).join(Video, Run.video_id == Video.id) \
        .join(Model, Run.model_id == Model.id).join(RunMetrics, RunMetrics.run_id == Run.id, isouter=True)
    if model:
        stmt = stmt.where(Model.key == model)
    if status:
        stmt = stmt.where(Run.status == status)
    if video_id:
        stmt = stmt.where(Run.video_id == video_id)
    if q:
        stmt = stmt.where(Video.filename.contains(q))
    if has_gt is not None:
        stmt = stmt.where(Video.gt_json.is_not(None) if has_gt else Video.gt_json.is_(None))
    rows = s.exec(stmt).all()
    key, desc = sort.lstrip("-"), sort.startswith("-")

    def sk(row):
        r, v, m, mt = row
        val = {"created": r.created_at.timestamp(), "duration": v.duration,
               "auc": (mt.auc_c if mt else None), "ap": (mt.ap_c if mt else None),
               "time": r.total_s, "max": (mt.max_score if mt else None)}.get(key)
        return (val is None, -(val or 0) if desc else (val or 0))
    rows = sorted(rows, key=sk)
    total = len(rows)
    rows = rows[offset:offset + limit]
    out = []
    for r, v, m, mt in rows:
        out.append({"id": r.id, "status": r.status, "error": r.error, "config": r.config_key,
                    "created_at": r.created_at.isoformat(), "total_s": r.total_s,
                    "n_snippets": r.n_snippets,
                    "video": {"id": v.id, "filename": v.filename, "source": v.source, "label": v.label,
                              "duration": v.duration, "has_gt": v.gt_json is not None,
                              "gt": v.gt, "label_vi": LABELS_VI.get(v.label, v.label) if v.label else None},
                    "model": {"key": m.key, "name": m.name}, "metrics": metrics_out(mt)})
    return {"runs": out, "total": total, "offset": offset, "limit": limit}


@app.get("/api/runs/{run_id}", tags=["runs"])
def get_run(run_id: str, s: Session = SessionDep):
    return run_out(s, _get_run(s, run_id))


@app.get("/api/runs/{run_id}/result", tags=["runs"])
def get_result(run_id: str, s: Session = SessionDep):
    r = _get_run(s, run_id)
    res = load_result(r)
    if res is None:
        raise HTTPException(409 if r.status != "done" else 410, "Chưa có kết quả")
    return res


@app.get("/api/runs/{run_id}/analysis", tags=["runs"])
def get_analysis(run_id: str, threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0, le=1),
                 branch: str = Query("c", pattern="^(c|a)$"), s: Session = SessionDep):
    """Chỉ số + phân tích lỗi ở ngưỡng/nhánh tuỳ chọn (tính lại tức thì)."""
    r = _get_run(s, run_id)
    res = load_result(r)
    if res is None:
        raise HTTPException(409, "Chưa có kết quả")
    return metrics.compute(res, s.get(Video, r.video_id).gt, threshold, branch)


@app.get("/api/runs/{run_id}/export.csv", tags=["export"])
def export_csv(run_id: str, threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0, le=1),
               branch: str = Query("c", pattern="^(c|a)$"), s: Session = SessionDep):
    """CSV theo snippet: thời gian, điểm hai nhánh, cảnh báo theo ngưỡng, GT, xác suất 14 lớp."""
    r = _get_run(s, run_id)
    res = load_result(r)
    if res is None:
        raise HTTPException(409, "Chưa có kết quả")
    v = s.get(Video, r.video_id)
    body = report.snippet_csv(res, v.gt, threshold, branch)
    name = f"{Path(v.filename).stem}_{s.get(Model, r.model_id).key}_{run_id}.csv"
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=\"vadclip_%s.csv\"; filename*=UTF-8''%s"
                             % (run_id, quote(name))})


@app.get("/api/runs/{run_id}/report", response_class=HTMLResponse, tags=["export"])
def export_report(run_id: str, threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0, le=1),
                  branch: str = Query("c", pattern="^(c|a)$"), print_: bool = Query(False, alias="print"),
                  bare: bool = False, download: bool = False, s: Session = SessionDep):
    """Báo cáo HTML tự chứa. ?print=1 mở hộp thoại in, ?bare=1 bỏ nút in (để nhúng trong web),
    ?download=1 trả về dạng file tải xuống."""
    r = _get_run(s, run_id)
    res = load_result(r)
    if res is None:
        raise HTTPException(409, "Chưa có kết quả")
    v = s.get(Video, r.video_id)
    analysis = metrics.compute(res, v.gt, threshold, branch)
    html = report.html_report(run_out(s, r), res, analysis, threshold, branch, print_, bare=bare or download)
    headers = {}
    if download:
        name = f"baocao_{Path(v.filename).stem}_{s.get(Model, r.model_id).key}.html"
        headers["Content-Disposition"] = "attachment; filename=\"baocao_%s.html\"; filename*=UTF-8''%s" % (run_id, quote(name))
    return HTMLResponse(html, headers=headers)


def _delete_run(s: Session, r: Run) -> None:
    m = s.get(RunMetrics, r.id)
    if m:
        s.delete(m)
        s.flush()   # xoá bảng con trước để không vi phạm khoá ngoại
    if r.result_path and Path(r.result_path).parent == config.RESULTS_DIR:
        Path(r.result_path).unlink(missing_ok=True)
    s.delete(r)


@app.delete("/api/runs/{run_id}", tags=["runs"])
def delete_run(run_id: str, s: Session = SessionDep):
    r = _get_run(s, run_id)
    if r.status in ("queued", "running"):
        raise HTTPException(409, "Lần chạy đang xử lý, chưa xoá được")
    _delete_run(s, r)
    s.commit()
    hooks.persist()
    return {"ok": True}


# ================================================================ comparisons
class ComparisonBody(BaseModel):
    video_id: int
    models: List[str] = []       # chạy (hoặc dùng lại) các mô hình này
    run_ids: List[str] = []      # hoặc chọn sẵn các lần chạy
    name: str = ""


@app.post("/api/comparisons", status_code=201, tags=["comparisons"])
def create_comparison(body: ComparisonBody, s: Session = SessionDep):
    _get_video(s, body.video_id)
    ids = list(body.run_ids)
    for key in body.models:
        run, _ = _submit(body.video_id, key)
        if run.id not in ids:
            ids.append(run.id)
    if len(ids) < 2:
        raise HTTPException(422, "Cần ít nhất 2 lần chạy để so sánh")
    for rid in ids:
        r = _get_run(s, rid)
        if r.video_id != body.video_id:
            raise HTTPException(422, "Các lần chạy phải cùng một video")
    c = Comparison(video_id=body.video_id, name=body.name, run_ids_json=__import__("json").dumps(ids))
    s.add(c)
    s.commit()
    hooks.persist()
    return get_comparison(c.id, s)


@app.get("/api/comparisons", tags=["comparisons"])
def list_comparisons(s: Session = SessionDep):
    out = []
    for c in s.exec(select(Comparison).order_by(Comparison.created_at.desc())).all():
        v = s.get(Video, c.video_id)
        runs = [r for r in (s.get(Run, i) for i in c.run_ids) if r]
        items = []
        for r in runs:
            mt = s.get(RunMetrics, r.id)
            items.append({"run_id": r.id, "name": s.get(Model, r.model_id).name, "status": r.status,
                          "auc_c": mt.auc_c if mt and mt.has_gt else None})
        out.append({"id": c.id, "name": c.name,
                    "video": {"id": v.id, "filename": v.filename, "duration": v.duration, "gt": v.gt,
                              "label": v.label, "label_vi": LABELS_VI.get(v.label, v.label) if v.label else None},
                    "models": [x["name"] for x in items], "runs": items, "created_at": c.created_at.isoformat()})
    return {"comparisons": out}


@app.get("/api/comparisons/{cid}", tags=["comparisons"])
def get_comparison(cid: str, s: Session = SessionDep):
    c = s.get(Comparison, cid)
    if c is None:
        raise HTTPException(404, "Không tìm thấy phiên so sánh")
    runs = [run_out(s, r) for r in (s.get(Run, i) for i in c.run_ids) if r]
    return {"id": c.id, "name": c.name, "created_at": c.created_at.isoformat(),
            "video": video_out(s.get(Video, c.video_id)), "runs": runs}


def _comparison_data(s: Session, cid: str, threshold: float, branch: str, base: Optional[str]) -> dict:
    comp = get_comparison(cid, s)
    comp["runs"] = [r for r in comp["runs"] if r["status"] == "done"]
    if not comp["runs"]:
        raise HTTPException(409, "Phiên so sánh chưa có lần chạy nào hoàn tất")
    results = [load_result(s.get(Run, r["id"])) for r in comp["runs"]]
    ids = [r["id"] for r in comp["runs"]]
    return compare_report.build(comp, results, threshold, branch, ids.index(base) if base in ids else 0)


def _compare_name(d: dict, ext: str) -> str:
    return f"so_sanh_{Path(d['video']['filename']).stem}_{d['comp']['id']}.{ext}"


def _attachment(name: str, fallback: str) -> dict:
    return {"Content-Disposition": "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (fallback, quote(name))}


@app.get("/api/comparisons/{cid}/report", response_class=HTMLResponse, tags=["export"])
def compare_report_html(cid: str, threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0, le=1),
                        branch: str = Query("c", pattern="^(c|a)$"), base: Optional[str] = None,
                        bare: bool = False, download: bool = False, s: Session = SessionDep):
    """Báo cáo so sánh dạng HTML; ?base=<run_id> chọn mô hình làm mốc."""
    d = _comparison_data(s, cid, threshold, branch, base)
    body = compare_report.html_report(d, bare=bare or download)
    return HTMLResponse(body, headers=_attachment(_compare_name(d, "html"), f"so_sanh_{cid}.html") if download else {})


@app.get("/api/comparisons/{cid}/export.csv", tags=["export"])
def compare_csv(cid: str, threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0, le=1),
                branch: str = Query("c", pattern="^(c|a)$"), base: Optional[str] = None, s: Session = SessionDep):
    d = _comparison_data(s, cid, threshold, branch, base)
    return Response(compare_report.csv_export(d), media_type="text/csv; charset=utf-8",
                    headers=_attachment(_compare_name(d, "csv"), f"so_sanh_{cid}.csv"))


@app.get("/api/comparisons/{cid}/export.xlsx", tags=["export"])
def compare_xlsx(cid: str, threshold: float = Query(config.DEFAULT_THRESHOLD, ge=0, le=1),
                 branch: str = Query("c", pattern="^(c|a)$"), base: Optional[str] = None, s: Session = SessionDep):
    d = _comparison_data(s, cid, threshold, branch, base)
    return Response(compare_report.xlsx_export(d),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers=_attachment(_compare_name(d, "xlsx"), f"so_sanh_{cid}.xlsx"))


@app.delete("/api/comparisons/{cid}", tags=["comparisons"])
def delete_comparison(cid: str, s: Session = SessionDep):
    c = s.get(Comparison, cid)
    if c:
        s.delete(c)
        s.commit()
    return {"ok": True}


# ===================================================================== static
EXPORT_DIR = config.DATA_DIR / "exports"
_EXPORT_NAMES: dict = {}


async def _stage_pdf(request: Request, name: str) -> dict:
    """Nhận file PDF do trình duyệt dựng (html2pdf.js) rồi trả về đường dẫn tải xuống.
    Đi vòng qua server vì nhiều trình duyệt nhúng không lưu được file tạo bằng JavaScript."""
    body = await request.body()
    if not body.startswith(b"%PDF") or len(body) > 50 * 1048576:
        raise HTTPException(400, "Dữ liệu PDF không hợp lệ")
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    for old in EXPORT_DIR.glob("*.pdf"):   # dọn file cũ còn sót
        try:
            if old.stat().st_mtime < __import__("time").time() - 3600:
                old.unlink()
        except OSError:
            pass
    token = uuid.uuid4().hex
    (EXPORT_DIR / f"{token}.pdf").write_bytes(body)
    _EXPORT_NAMES[token] = name
    return {"url": f"/api/exports/{token}"}


@app.post("/api/runs/{run_id}/report.pdf", tags=["export"])
async def stage_report_pdf(run_id: str, request: Request, s: Session = SessionDep):
    r = _get_run(s, run_id)
    v, m = s.get(Video, r.video_id), s.get(Model, r.model_id)
    return await _stage_pdf(request, f"baocao_{Path(v.filename).stem}_{m.key}.pdf")


@app.post("/api/comparisons/{cid}/report.pdf", tags=["export"])
async def stage_compare_pdf(cid: str, request: Request, s: Session = SessionDep):
    c = s.get(Comparison, cid)
    if c is None:
        raise HTTPException(404, "Không tìm thấy phiên so sánh")
    return await _stage_pdf(request, f"so_sanh_{Path(s.get(Video, c.video_id).filename).stem}_{cid}.pdf")


@app.get("/api/exports/{token}", tags=["export"])
def get_export(token: str):
    path = EXPORT_DIR / f"{token}.pdf"
    if not token.isalnum() or not path.exists():
        raise HTTPException(404, "File đã hết hạn, hãy tạo lại")
    name = _EXPORT_NAMES.pop(token, "baocao.pdf")
    return FileResponse(path, media_type="application/pdf", filename=name,
                        background=BackgroundTask(lambda: path.unlink(missing_ok=True)))


@app.middleware("http")
async def no_stale_frontend(request, call_next):
    # Giao diện được cập nhật thường xuyên: buộc trình duyệt kiểm tra lại file tĩnh mỗi lần tải
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")

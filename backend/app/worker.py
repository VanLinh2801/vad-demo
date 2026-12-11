"""Hàng đợi chạy mô hình: trạng thái lưu trong bảng runs, tiến độ chi tiết giữ trong bộ nhớ.
Một worker duy nhất vì GPU chỉ nên xử lý một video một lúc."""
import json
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Optional, Tuple

from sqlmodel import select

from . import config, db, hooks, metrics
from .db import Model, Run, RunMetrics, Video
from .detectors.registry import Registry
from .pipeline import analyze
from .video_io import VideoError

CONFIG_KEY = f"{config.FRAME_SAMPLING}/{config.CROP}"


def load_result(run: Run) -> Optional[dict]:
    if not run.result_path or not Path(run.result_path).exists():
        return None
    return json.loads(Path(run.result_path).read_text(encoding="utf-8"))


def store_metrics(s, run: Run, video: Video, result: dict) -> RunMetrics:
    m = metrics.compute(result, video.gt, run.threshold, "c")
    row = s.get(RunMetrics, run.id) or RunMetrics(run_id=run.id)
    row.has_gt, row.threshold = m["has_gt"], run.threshold
    for k in ("auc_c", "ap_c", "auc_a", "ap_a", "iou", "delay_s", "false_alarm_rate"):
        setattr(row, k, m.get(k))
    row.n_segments, row.max_score = m["n_segments"], m["max_score"]
    row.n_false_alarm, row.n_missed = m.get("n_false_alarm", 0), m.get("n_missed", 0)
    tc = result.get("top_classes") or []
    row.top_class = tc[0]["label"] if tc else None
    s.add(row)
    return row


class Worker:
    def __init__(self, registry: Registry) -> None:
        self.registry = registry
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.live: Dict[str, Tuple[str, float, str]] = {}
        self._lock = threading.Lock()

    def recover(self) -> None:
        """Run đang dở khi server tắt -> đánh dấu lỗi để người dùng chạy lại."""
        with db.session() as s:
            for r in s.exec(select(Run).where(Run.status.in_(["queued", "running"]))).all():
                r.status, r.error = "error", "Server đã khởi động lại trong lúc xử lý. Hãy chạy lại."
                s.add(r)
            s.commit()

    def submit(self, video_id: int, model_key: str, force: bool = False) -> Tuple[Run, bool]:
        """Trả về (run, reused). Cùng video + mô hình + cấu hình đã chạy xong thì dùng lại."""
        with self._lock, db.session() as s:
            model = s.exec(select(Model).where(Model.key == model_key)).first()
            if model is None:
                raise KeyError(model_key)
            video = s.get(Video, video_id)
            if video is None:
                raise LookupError(video_id)
            if not force:
                prev = s.exec(select(Run).where(Run.video_id == video_id, Run.model_id == model.id,
                                                Run.config_key == CONFIG_KEY,
                                                Run.status.in_(["done", "queued", "running"]))
                              .order_by(Run.created_at.desc())).first()
                if prev:
                    return prev, True
            if not video.path or not Path(video.path).exists():
                raise FileNotFoundError("File video không còn trên server (đã bị xoá do giới hạn dung lượng).")
            run = Run(video_id=video_id, model_id=model.id, config_key=CONFIG_KEY,
                      device=self.registry.device)
            video.last_used_at = db.now()
            s.add(run)
            s.add(video)
            s.commit()
            self.live[run.id] = ("queued", 0.0, "Đang chờ trong hàng đợi…")
        self.pool.submit(self._run, run.id)
        return run, False

    def queue_position(self, run_id: str) -> int:
        with db.session() as s:
            q = s.exec(select(Run.id).where(Run.status == "queued").order_by(Run.created_at)).all()
        return q.index(run_id) + 1 if run_id in q else 0

    def _run(self, run_id: str) -> None:
        def progress(stage: str, p: float, msg: str) -> None:
            self.live[run_id] = (stage, p, msg)

        with db.session() as s:
            run = s.get(Run, run_id)
            video, model = s.get(Video, run.video_id), s.get(Model, run.model_id)
            run.status = "running"
            s.add(run)
            s.commit()
            try:
                progress("loading", 0.0, "Đang nạp mô hình…")
                det = self.registry.get(model.key)
                result = analyze(video.path, det, progress, threshold=run.threshold)
                path = config.RESULTS_DIR / f"{run.id}.json"
                path.write_text(json.dumps(result), encoding="utf-8")
                t = result["timing"]
                run.result_path, run.n_snippets = str(path), len(result["times"])
                run.extract_s, run.model_s, run.total_s = t["extract_s"], t["model_s"], t["total_s"]
                run.status, run.finished_at = "done", db.now()
                store_metrics(s, run, video, result)
            except VideoError as exc:
                run.status, run.error = "error", str(exc)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                run.status, run.error = "error", f"{type(exc).__name__}: {exc}"
            finally:
                run.finished_at = run.finished_at or db.now()
                s.add(run)
                s.commit()
                self.live.pop(run_id, None)
        hooks.persist()

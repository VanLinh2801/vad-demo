"""Đồng bộ thư mục checkpoints/ và samples/ vào CSDL khi khởi động."""
import json
from pathlib import Path

from sqlmodel import select

from . import config, db
from .db import Model, Run, Video
from .detectors.registry import Registry
from .samples import manifest_entries
from .video_io import VideoError, probe
from .worker import CONFIG_KEY, store_metrics


def sync_models(registry: Registry) -> None:
    with db.session() as s:
        known = {m.key: m for m in s.exec(select(Model)).all()}
        for key, det in registry.detectors.items():
            m = known.pop(key, None) or Model(key=key, name=det.display_name)
            m.name, m.description, m.available = det.display_name, det.description, True
            m.kind = "mock" if key.startswith("mock") else getattr(det, "kind", "vadclip")
            m.checkpoint_path = str(getattr(det, "checkpoint", "") or "") or None
            s.add(m)
        for m in known.values():  # checkpoint đã bị gỡ: giữ lịch sử, ẩn khỏi danh sách chọn
            m.available = False
            s.add(m)
        s.commit()


def sync_samples() -> None:
    sdir = Path(config.SAMPLES_DIR)
    with db.session() as s:
        for e in manifest_entries():
            f = sdir / e["file"]
            if not f.exists():
                continue
            v = s.exec(select(Video).where(Video.sample_id == e["id"])).first()
            if v is None:
                try:
                    info = probe(str(f))
                except VideoError:
                    continue
                v = Video(sha256=f"sample:{e['id']}", filename=e.get("title", e["file"]), source="sample",
                          sample_id=e["id"], size_bytes=f.stat().st_size, duration=round(info.duration, 3),
                          fps=info.fps, frames=info.frame_count, width=info.width, height=info.height)
            fps = e.get("fps") or v.fps
            v.path, v.label = str(f), e.get("label")
            # gt_frames: danh sách đoạn [đầu, cuối) theo khung; [] = video bình thường;
            # null = không có ground truth (vd video thuộc tập train của UCF-Crime)
            gf = e.get("gt_frames", [])
            v.gt_json = None if gf is None else json.dumps([[round(a / fps, 3), round(b / fps, 3)] for a, b in gf])
            s.add(v)
            s.commit()
            _attach_precomputed(s, v)
        s.commit()


def _attach_precomputed(s, v: Video) -> None:
    rdir = Path(config.SAMPLES_DIR) / "results"
    for m in s.exec(select(Model).where(Model.available == True)).all():  # noqa: E712
        p = rdir / f"{v.sample_id}__{m.key}.json"
        if not p.exists():
            continue
        exists = s.exec(select(Run).where(Run.video_id == v.id, Run.model_id == m.id,
                                          Run.status == "done")).first()
        if exists:
            continue
        result = json.loads(p.read_text(encoding="utf-8"))
        t = result.get("timing", {})
        run = Run(video_id=v.id, model_id=m.id, status="done", config_key=CONFIG_KEY,
                  result_path=str(p), n_snippets=len(result["times"]), extract_s=t.get("extract_s"),
                  model_s=t.get("model_s"), total_s=t.get("total_s"), finished_at=db.now(),
                  device="precomputed")
        s.add(run)
        s.commit()
        store_metrics(s, run, v, result)

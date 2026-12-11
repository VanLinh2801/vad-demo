"""Lưu video tải lên: chống trùng theo sha256, giới hạn tổng dung lượng."""
import os
import shutil
from pathlib import Path
from typing import Optional

from sqlmodel import select

from . import config, db
from .db import Video
from .video_io import VideoError, probe


def ingest_upload(tmp_path: Path, filename: str, sha: str, size: int) -> Video:
    with db.session() as s:
        existing = s.exec(select(Video).where(Video.sha256 == sha)).first()
        if existing and existing.path and Path(existing.path).exists():
            tmp_path.unlink(missing_ok=True)
            existing.last_used_at = db.now()
            s.add(existing)
            s.commit()
            return existing
        try:
            info = probe(str(tmp_path))
        except VideoError:
            tmp_path.unlink(missing_ok=True)
            raise
        if info.duration > config.MAX_DURATION_S:
            tmp_path.unlink(missing_ok=True)
            raise VideoError(f"Video dài {info.duration:.0f}s, vượt giới hạn {config.MAX_DURATION_S}s.")
        v = existing or Video(sha256=sha, filename=filename)
        v.filename, v.size_bytes = filename, size
        v.duration, v.fps, v.frames = round(info.duration, 3), info.fps, info.frame_count
        v.width, v.height = info.width, info.height
        v.last_used_at = db.now()
        s.add(v)
        s.commit()
        dest = config.UPLOADS_DIR / f"{v.id}{tmp_path.suffix}"
        shutil.move(str(tmp_path), dest)
        v.path = str(dest)
        s.add(v)
        s.commit()
        keep_id = v.id
    enforce_cap(keep_id)
    return v


def enforce_cap(keep_id: Optional[int] = None) -> None:
    limit = config.MAX_STORAGE_GB * 1024 ** 3
    with db.session() as s:
        vids = s.exec(select(Video).where(Video.source == "upload", Video.path.is_not(None))
                      .order_by(Video.last_used_at)).all()
        total = sum(v.size_bytes for v in vids)
        for v in vids:
            if total <= limit:
                break
            if v.id == keep_id:
                continue
            try:
                os.remove(v.path)
            except OSError:
                pass
            total -= v.size_bytes
            v.path = None
            s.add(v)
        s.commit()


def delete_video_file(v: Video) -> None:
    if v.source == "upload" and v.path:
        try:
            os.remove(v.path)
        except OSError:
            pass

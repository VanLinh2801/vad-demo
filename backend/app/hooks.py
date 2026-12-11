"""Điểm móc cho môi trường deploy. Trên Modal, deploy/modal_app.py gán
after_write = volume.commit để dữ liệu ghi vào Volume được lưu bền."""
import threading
import time
from typing import Callable, Optional

after_write: Optional[Callable[[], None]] = None
_lock = threading.Lock()
_last = 0.0


def persist(min_interval: float = 2.0) -> None:
    global _last
    if after_write is None:
        return
    with _lock:
        if time.time() - _last < min_interval:
            time.sleep(min_interval)
        try:
            after_write()
        except Exception as exc:  # noqa: BLE001
            print(f"[persist] lỗi commit: {exc}")
        _last = time.time()

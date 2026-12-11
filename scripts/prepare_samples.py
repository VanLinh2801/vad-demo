"""Chuẩn bị video mẫu cho demo từ tập test UCF-Crime.

  python scripts/prepare_samples.py --ucf-dir /content/UCF_Crimes/Videos \
      --names Robbery050_x264 Fighting033_x264 Explosion033_x264 Normal_Videos_003_x264 \
      --precompute

- Chép video vào samples/ (chuyển sang H.264 mp4 bằng ffmpeg nếu có, để trình duyệt phát được)
- Đọc ground truth từ third_party/VadCLIP/list/Temporal_Anomaly_Annotation.txt
- Ghi samples/manifest.json
- --precompute: chạy sẵn mọi mô hình trong checkpoints/ và lưu samples/results/<id>__<model>.json,
  để lúc bảo vệ bấm là có kết quả ngay.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("PRELOAD", "0")

from app import config  # noqa: E402


def load_annotations(path: Path) -> dict:
    ann = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) < 6:
            continue
        name, label, s1, e1, s2, e2 = parts[:6]
        frags = [[int(a), int(b)] for a, b in ((s1, e1), (s2, e2)) if int(a) != -1 and int(b) != -1]
        ann[name] = {"label": label, "gt_frames": frags}
    return ann


def find_video(ucf_dir: Path, name: str) -> Path:
    hits = [p for p in ucf_dir.rglob(f"{name}.*") if p.suffix.lower() in (".mp4", ".avi", ".mkv", ".mov")]
    if not hits:
        raise FileNotFoundError(f"Không thấy video {name} trong {ucf_dir}")
    return hits[0]


def to_browser_mp4(src: Path, dst: Path) -> None:
    if shutil.which("ffprobe") and shutil.which("ffmpeg"):
        codec = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=codec_name,pix_fmt", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True).stdout.strip()
        if codec == "h264,yuv420p":   # đã phát được trên trình duyệt: chỉ đóng gói lại, không mã hoá lại
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c", "copy", "-an",
                            "-movflags", "+faststart", str(dst)], check=True)
            return
    if shutil.which("ffmpeg"):
        # Giữ nguyên số khung (không -r) để chỉ số khung của ground truth vẫn đúng
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-an",
                        "-movflags", "+faststart", str(dst)], check=True)
    else:
        shutil.copy(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ucf-dir", required=True)
    ap.add_argument("--names", nargs="+", required=True, help="tên video không đuôi, vd Robbery050_x264")
    ap.add_argument("--annotation", default=str(config.VADCLIP_ROOT / "list" / "Temporal_Anomaly_Annotation.txt"))
    ap.add_argument("--precompute", action="store_true")
    args = ap.parse_args()

    import cv2
    ann = load_annotations(Path(args.annotation))
    out_dir = Path(config.SAMPLES_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    manifest = {m["id"]: m for m in json.loads(manifest_path.read_text())} if manifest_path.exists() else {}

    for name in args.names:
        src = find_video(Path(args.ucf_dir), name)
        dst = out_dir / f"{name}.mp4"
        print(f"→ {name}: {src} -> {dst.name}")
        to_browser_mp4(src, dst)
        fps = cv2.VideoCapture(str(dst)).get(cv2.CAP_PROP_FPS) or 30
        a = ann.get(name)
        if a is None:   # không có trong chú thích tập test -> thường là video tập train, không có mốc thời gian
            label = "Normal" if name.startswith("Normal") else "".join(ch for ch in name.split("_")[0] if ch.isalpha())
            a = {"label": label, "gt_frames": None}
        manifest[name] = {"id": name.replace("_x264", ""), "title": name, "file": dst.name,
                          "label": a["label"], "fps": round(fps, 3), "gt_frames": a["gt_frames"],
                          "split": "test" if name in ann else "train"}
    manifest_path.write_text(json.dumps(list(manifest.values()), indent=2, ensure_ascii=False))
    print(f"Đã ghi {manifest_path} ({len(manifest)} video)")

    if args.precompute:
        from app.detectors.registry import Registry
        from app.pipeline import analyze
        reg = Registry()
        res_dir = out_dir / "results"
        res_dir.mkdir(exist_ok=True)
        for key in reg.detectors:
            det = reg.get(key)
            for m in manifest.values():
                print(f"  precompute {m['id']} × {key} …", end=" ", flush=True)
                r = analyze(str(out_dir / m["file"]), det, lambda *a: None)
                (res_dir / f"{m['id']}__{key}.json").write_text(json.dumps(r))
                print(f"{r['timing']['total_s']}s")


if __name__ == "__main__":
    main()

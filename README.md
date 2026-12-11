# VadCLIP Demo – Web demo phát hiện bất thường trong video

Web demo cho khóa luận *Phát hiện bất thường trong video dựa trên mô hình ngôn ngữ thị giác*. Web cho phép tải video lên hoặc chọn video mẫu UCF-Crime, chạy VadCLIP và các biến thể, xem điểm bất thường đồng bộ với video, tính chỉ số khi có ground truth, so sánh nhiều mô hình và xuất báo cáo.

## Cài đặt nhanh (Windows)

1. Tải [`cai-dat.bat`](https://github.com/VanLinh2801/vad-demo/raw/main/cai-dat.bat) về một thư mục trống.
2. Nhấp đúp để chạy.

Script tự cài Git, Python nếu máy chưa có (khi đó chạy lại script sau khi cài), clone mã nguồn web và VadCLIP, tạo môi trường Python, cài PyTorch (bản CUDA nếu có GPU NVIDIA), tải checkpoint và video mẫu từ [Releases](https://github.com/VanLinh2801/vad-demo/releases), rồi mở web tại http://localhost:8000.

Lần đầu cần tải khoảng 2,5 GB (thư viện, 3 checkpoint, video mẫu). Các lần sau chạy `chay-web.bat` trong thư mục `vad-demo`; sau khi sửa mã nguồn thì chạy `chay-lai-web.bat`.

## Cài đặt thủ công (Linux, macOS)

```bash
git clone https://github.com/VanLinh2801/vad-demo.git && cd vad-demo
git clone --depth 1 https://github.com/nwpu-zxr/VadCLIP third_party/VadCLIP
python -m venv .venv && source .venv/bin/activate
pip install torch torchvision          # hoặc bản CUDA theo pytorch.org
pip install -r requirements.txt "setuptools<81"
R=https://github.com/VanLinh2801/vad-demo/releases/download/v1.0
for f in model_ucf.pth vadclip_p5_weighted_prompts.pth vadclip_temporal_cnn_k3.pth; do curl -L -o checkpoints/$f $R/$f; done
curl -L -o samples.zip $R/samples.zip && unzip samples.zip -d samples && rm samples.zip
uvicorn app.main:app --app-dir backend --port 8000
```

## Kiến trúc

```
Trình duyệt (HTML/JS + Chart.js)
   │ REST/JSON
FastAPI ──► Worker (1 luồng, hàng đợi) ──► OpenCV: đọc khung, resize 340×256, crop 224
   │                                        CLIP ViT-B/16: đặc trưng [T, 512]
   │                                        Mô hình VAD: chia khối 256 → logits1 / logits2
   ├── SQLite (SQLModel): models, videos, runs, run_metrics, comparisons
   └── Tệp: video tải lên, kết quả JSON theo lần chạy
```

## Thêm mô hình

Chép checkpoint vào `checkpoints/` và khai báo trong `checkpoints/models.json` (các trường `key`, `file`, `name`, `kind`, `description`, cùng tham số riêng của kiến trúc nếu có). Các loại `kind` hiện có: `vadclip`, `multi_prompt`, `temporal_cnn`.

## Kiểm thử

```bash
cd backend && pytest -q
# Đặt VADCLIP_ROOT trỏ tới mã VadCLIP để chạy thêm test so khớp với ucf_test.py
```

## Dành cho người duy trì repo

`day-len-github.bat` đẩy mã nguồn lên GitHub và tải checkpoint, `samples.zip` lên Release `v1.0` bằng GitHub CLI. Checkpoint (~650 MB mỗi tệp) vượt giới hạn 100 MB của git nên không nằm trong repo.

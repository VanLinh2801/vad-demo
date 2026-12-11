Mã mô hình của các phương pháp cải tiến (Nguyễn Văn Linh), chép nguyên văn từ repo
`D:\Finetune VadCLIP\VadCLIP\src` để web nạp đúng kiến trúc của checkpoint:

- `model_multi_prompt.py`  – Năm prompt có trọng số (P5, Hướng 2a), gộp bằng weighted log-sum-exp
- `model_cnn_vadclip.py`   – Temporal CNN thay bộ phân loại (two_block / single_conv)
- `ucf_weighted_class_prompts.json` – prompt bank 14 lớp × 5 prompt + trọng số

Hai file .py import `from model import CLIPVAD` từ repo VadCLIP gốc (VADCLIP_ROOT/src).

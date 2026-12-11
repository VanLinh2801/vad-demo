# Tư liệu cho Chương 6 – Xây dựng web demo

Tài liệu này gom các nội dung có thể đưa thẳng vào Chương 6: tác nhân và use case, kiến trúc, cơ sở dữ liệu, API, luồng xử lý và các số liệu cần đo. Số liệu thực nghiệm phải đo lại với checkpoint thật, không dùng số ở chế độ mock.

## 6.1. Tác nhân và use case

**Tác nhân**
- *Người dùng*: người xem demo hoặc thành viên hội đồng, thao tác qua trình duyệt.
- *Người vận hành*: người cài đặt và cấu hình hệ thống (mô hình, video mẫu, triển khai).

| Mã | Use case | Tác nhân | Mô tả |
|---|---|---|---|
| UC01 | Tải video lên | Người dùng | Tải tệp mp4/avi/mov/mkv/webm. Hệ thống kiểm tra định dạng, dung lượng, thời lượng và chống lưu trùng theo SHA-256 |
| UC02 | Chọn video mẫu | Người dùng | Chọn video thuộc tập kiểm thử UCF-Crime, có sẵn ground truth |
| UC03 | Phân tích video | Người dùng | Chọn mô hình và chạy. Lần chạy vào hàng đợi; kết quả có sẵn thì được dùng lại |
| UC04 | Theo dõi tiến độ | Người dùng | Xem bước đang chạy (nạp mô hình, trích đặc trưng, chạy VadCLIP) và vị trí trong hàng đợi |
| UC05 | Xem điểm bất thường đồng bộ video | Người dùng | Đồ thị điểm theo thời gian đồng bộ với video. Bấm vào đồ thị để tua. Chế độ xem gốc / overlay / song song |
| UC06 | Điều chỉnh ngưỡng và nhánh điểm | Người dùng | Chọn nhánh C hoặc A, kéo ngưỡng. Các đoạn cảnh báo và chỉ số được tính lại ngay |
| UC07 | Xem các đoạn cảnh báo | Người dùng | Danh sách đoạn vượt ngưỡng kèm loại bất thường dự đoán và đối chiếu ground truth |
| UC08 | Nhập ground truth | Người dùng | Nhập các đoạn bất thường thật cho video tải lên, hoặc đánh dấu video bình thường |
| UC09 | Xem chỉ số | Người dùng | AUC, AP (2 nhánh), IoU thời gian, tỉ lệ cảnh báo sai, độ trễ phát hiện |
| UC10 | Phân tích lỗi | Người dùng | Liệt kê đoạn cảnh báo sai, bỏ sót, phát hiện đúng; tua tới từng đoạn |
| UC11 | Xem lịch sử phân tích | Người dùng | Lọc, sắp xếp, mở lại, xoá các lần chạy |
| UC12 | So sánh mô hình | Người dùng | So sánh 2 hoặc nhiều mô hình trên cùng video: đồ thị chồng, dải cảnh báo, bảng chênh lệch chỉ số so với mốc |
| UC13 | Xuất kết quả | Người dùng | Báo cáo HTML/PDF, CSV theo snippet, JSON, CSV so sánh |
| UC14 | Xem hướng dẫn sử dụng | Người dùng | Hướng dẫn từng bước tự hiện ở lần đầu, mở lại được |
| UC15 | Cấu hình mô hình | Người vận hành | Thêm checkpoint, đặt tên hiển thị, đăng ký loại mô hình mới |
| UC16 | Chuẩn bị video mẫu | Người vận hành | Chuyển mã video, lấy ground truth, tính sẵn kết quả |
| UC17 | Kiểm tra đặc trưng | Người vận hành | So đặc trưng tự trích với đặc trưng tác giả để chọn cách lấy khung và crop |
| UC18 | Triển khai hệ thống | Người vận hành | Chạy local, Docker, hoặc Modal (GPU T4, serverless) |

```mermaid
flowchart LR
  U((Người dùng))
  O((Người vận hành))
  U --- UC01[Tải video lên] & UC02[Chọn video mẫu] & UC03[Phân tích video]
  U --- UC05[Xem điểm đồng bộ video] & UC06[Ngưỡng / nhánh] & UC07[Đoạn cảnh báo]
  U --- UC08[Nhập ground truth] & UC09[Xem chỉ số] & UC10[Phân tích lỗi]
  U --- UC11[Lịch sử] & UC12[So sánh mô hình] & UC13[Xuất báo cáo] & UC14[Hướng dẫn]
  O --- UC15[Cấu hình mô hình] & UC16[Chuẩn bị video mẫu] & UC17[Kiểm tra đặc trưng] & UC18[Triển khai]
  UC03 -. include .-> UC04[Theo dõi tiến độ]
  UC09 -. extend .-> UC08
```

### Đặc tả mẫu: UC03 – Phân tích video

| Mục | Nội dung |
|---|---|
| Tác nhân | Người dùng |
| Tiền điều kiện | Đã chọn video (UC01 hoặc UC02); có ít nhất một mô hình khả dụng |
| Luồng chính | 1. Người dùng chọn mô hình và bấm *Phân tích*. 2. Hệ thống kiểm tra đã có kết quả cho cùng video, mô hình và cấu hình chưa. 3. Nếu chưa, tạo lần chạy trạng thái *đang chờ* và đưa vào hàng đợi. 4. Worker đọc khung, trích đặc trưng CLIP, chạy VadCLIP, lưu kết quả và chỉ số. 5. Giao diện chuyển sang trang kết quả |
| Luồng thay thế | 2a. Đã có kết quả: hiển thị ngay, không chạy lại. 4a. Video lỗi hoặc quá dài: lần chạy chuyển sang *lỗi* kèm thông báo, người dùng có thể chạy lại |
| Hậu điều kiện | Lần chạy được lưu trong CSDL, xem lại được trong Lịch sử |

## 6.2. Kiến trúc hệ thống

| Thành phần | Công nghệ | Vai trò |
|---|---|---|
| Giao diện | HTML, CSS, JavaScript module, Chart.js | Tải video, phát video có overlay (canvas), đồ thị, bảng chỉ số, so sánh, sáng/tối |
| API | FastAPI (Python) | REST API, phục vụ giao diện, phát video hỗ trợ tua (HTTP Range) |
| Hàng đợi | ThreadPoolExecutor 1 luồng | Mỗi lần xử lý một video để không tranh chấp GPU |
| Trích đặc trưng | OpenCV + CLIP ViT-B/16 | Resize 340×256, crop giữa 224×224, 1 vector 512 chiều / snippet 16 khung |
| Mô hình | VadCLIP (PyTorch), mã gốc của tác giả | Điểm theo snippet (nhánh C, A) và xác suất 14 lớp |
| Chỉ số | scikit-learn, NumPy | AUC, AP như `ucf_test.py`; IoU, độ trễ, phân tích lỗi |
| CSDL | SQLite qua SQLModel | Lưu mô hình, video, lần chạy, chỉ số, phiên so sánh |
| Triển khai | Modal (GPU T4 serverless) hoặc Docker | Container tự tắt khi không dùng |

## 6.3. Cơ sở dữ liệu

```mermaid
erDiagram
  models ||--o{ runs : "được chạy trong"
  videos ||--o{ runs : "được phân tích trong"
  runs ||--o| run_metrics : "có"
  videos ||--o{ comparisons : "được so sánh trong"
  models {
    int id PK
    string key UK
    string name
    string kind
    string checkpoint_path
    bool available
  }
  videos {
    int id PK
    string sha256
    string filename
    string path
    string source
    float duration
    float fps
    int frames
    string label
    json gt_json
  }
  runs {
    string id PK
    int video_id FK
    int model_id FK
    string status
    string config_key
    float threshold
    float extract_s
    float model_s
    string result_path
  }
  run_metrics {
    string run_id PK
    bool has_gt
    float auc_c
    float ap_c
    float auc_a
    float ap_a
    float iou
    float delay_s
    float false_alarm_rate
    int n_false_alarm
    int n_missed
  }
  comparisons {
    string id PK
    int video_id FK
    string name
    json run_ids_json
  }
```

Mảng điểm theo snippet và xác suất 14 lớp không lưu trong CSDL mà ở file JSON (`runs.result_path`), vì chúng lớn và không cần truy vấn. Lớp truy cập dữ liệu dùng SQLModel nên có thể chuyển sang PostgreSQL bằng cách đổi `DB_URL`.

## 6.4. API

| Method | Đường dẫn | Chức năng |
|---|---|---|
| GET | `/api/health` | Trạng thái server, thiết bị, hàng đợi, dung lượng |
| GET | `/api/models` | Danh sách mô hình |
| POST | `/api/videos` | Tải video lên |
| GET | `/api/videos`, `/api/videos/{id}` | Danh sách / chi tiết video |
| GET | `/api/videos/{id}/file` | Phát video (hỗ trợ tua) |
| PUT | `/api/videos/{id}/gt` | Cập nhật ground truth, tính lại chỉ số |
| DELETE | `/api/videos/{id}` | Xoá video và các lần chạy |
| POST | `/api/runs` | Tạo lần chạy (dùng lại nếu đã có) |
| GET | `/api/runs` | Lịch sử, lọc và sắp xếp |
| GET | `/api/runs/{id}` | Trạng thái, tiến độ, chỉ số |
| GET | `/api/runs/{id}/result` | Kết quả đầy đủ |
| GET | `/api/runs/{id}/analysis?threshold&branch` | Chỉ số và phân tích lỗi theo ngưỡng/nhánh |
| GET | `/api/runs/{id}/export.csv`, `/report` | Xuất CSV, báo cáo HTML |
| DELETE | `/api/runs/{id}` | Xoá lần chạy |
| POST / GET / DELETE | `/api/comparisons[/{id}]` | Tạo, xem, xoá phiên so sánh |

## 6.5. Luồng xử lý một video

1. Người dùng tải video lên. Server tính SHA-256: video đã có thì dùng lại, chưa có thì đọc thông tin (FPS, số khung, độ phân giải) và lưu.
2. Tạo lần chạy và đưa vào hàng đợi.
3. Worker đọc tuần tự video, mỗi 16 khung lấy một khung, resize 340×256, crop giữa 224×224, chuẩn hoá theo CLIP.
4. Bộ mã hóa ảnh CLIP trích đặc trưng [T, 512] theo lô 64 ảnh. Khi đánh giá dùng 10 crop; demo dùng 1 crop để giảm thời gian. *[ghi cosine đo được ở bước kiểm tra đặc trưng]*
5. Chia thành các khối 256 snippet, đệm 0 khối cuối, chạy VadCLIP, ghép điểm theo thứ tự: nhánh C = sigmoid(logits1), nhánh A = 1 − softmax(logits2)[Normal].
6. Lưu kết quả JSON, tính chỉ số nếu video có ground truth, ghi CSDL.
7. Giao diện vẽ đồ thị, overlay và bảng; khi người dùng đổi ngưỡng hoặc nhánh, các đoạn cảnh báo được tính lại trên trình duyệt còn chỉ số được tính lại qua API.

Phần suy luận được kiểm thử tự động là cho kết quả trùng với vòng lặp gốc trong `ucf_test.py` (sai khác < 1e-5), kể cả khi video dài hơn 256 snippet.

## 6.6. Thử nghiệm – các số liệu cần đo

- [ ] Ảnh chụp: trang Phân tích, trang kết quả (Song song, có ground truth) với một video bất thường và một video Normal, tab Chỉ số, tab Phân tích lỗi, trang So sánh (VadCLIP gốc vs cải tiến Chương 3), báo cáo PDF.
- [ ] Thời gian xử lý (giây xử lý / phút video) trên GPU T4 và trên CPU, lấy ở khung *Thông tin xử lý*.
- [ ] Cosine giữa đặc trưng demo và đặc trưng tác giả (`validate_features.py`).
- [ ] AUC trên một số video mẫu so với AUC toàn tập, để minh họa khác biệt 1 crop / 10 crop.

## 6.7. Hạn chế

- Mô hình huấn luyện trên UCF-Crime nên có thể hoạt động kém với bối cảnh hoặc góc quay khác xa.
- Demo dùng 1 crop thay vì 10 crop nên điểm số có thể khác nhẹ so với khi đánh giá.
- Ngưỡng cảnh báo do người dùng chọn, chưa hiệu chỉnh tự động theo từng camera.
- Xử lý theo lô trên video đã quay, chưa hỗ trợ luồng camera thời gian thực.
- Hàng đợi và tiến độ nằm trong một tiến trình; mở rộng nhiều máy cần hàng đợi riêng (Redis, Celery) và PostgreSQL.

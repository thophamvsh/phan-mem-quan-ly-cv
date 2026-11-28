# Đánh giá B0 và thử nghiệm offline ngày 13/11/2026

## Phạm vi và nguồn

Đọc bộ xuất `E:/SangKien/backups/inflow-review/inflow-review-qFOCTycE`.
Đã đối chiếu SHA256 của 10 file với manifest. Không gọi API, không ghi database,
không sửa dự báo cũ, không triển khai model.
SHA256 chứng minh file tải về khớp manifest, không chứng minh dữ liệu đo đúng.

Kết quả chi tiết nằm tại `review-analysis.json` trong thư mục trên.
Công cụ tái lập: `research/inflow_sh/review_bundle.py --bundle <folder> --output <new-file>`.
Đầu ra từ chối ghi đè. Các bản export khác thời điểm không phải một snapshot
giao dịch chung; cần lưu ý khi có cập nhật đồng thời.

## 2. Tách báo cáo B0

| Nhóm | Tổng dự báo | Đã đánh giá | MAE m³/s | Bias m³/s |
|---|---:|---:|---:|---:|
| Đúng giờ trong cửa sổ 07:30–07:45 | 17 | 15 | 72.262 | -42.521 |
| Muộn | 2 | 2 | 6.612 | +6.612 |
| Nguồn D−1 so với ngày phát hành | 9 | 7 | 127.032 | -73.579 |
| Nguồn D−2 | 10 | 10 | 20.793 | -10.953 |

Các nhóm khác ngày: không kết luận phát hành muộn/nguồn cũ tốt hơn.
Nhóm D−1 chứa đợt tăng Qvề mạnh. Timing chỉ phản ánh giờ ghi issued_at,
không tự chứng minh dự báo là prospective hay backfill; cần cờ nguồn nếu có.

## 3. Đối chiếu mục tiêu 08–12/11

Tại các mốc phát hành đã chọn revision dự báo có received_at không muộn hơn
issued_at; lấy ID từ audit ở 07:30, không chọn bản dự báo mới nhất hiện tại.
Ví dụ điểm đập, bản trước 07:30 ngày 09/11 dự báo tổng mưa ngày 09/11 là
25.7 mm và ngày 10/11 là 40.6 mm. B0 cho 10/11 là 59.28 m³/s,
thực tế 427.281 m³/s. Đây là tín hiệu mưa dự báo có sẵn mà B0 không sử dụng,
KHÔNG chứng minh mô hình mưa sẽ dự báo đúng đỉnh.

Tổng mưa quan trắc lưu nhãn 08/11 tại đập là 5 mm; nhãn 09/11 là 15.2 mm;
nhãn 10/11 là 50.6 mm. Không dùng tổng ngày tương lai làm đầu vào quá khứ.
Export mưa không có thời điểm nhận hoặc cửa sổ đo từng dòng: đánh dấu
`prior_day_observed_rain_not_proven_asof`, không khẳng định sẵn có trước 07:30.
Không so trực tiếp mưa dự báo ngày lịch với mưa quan trắc chưa rõ cửa sổ.

Giao ngày mục tiêu ghép được cả 6 điểm theo giả định audit:
06, 07, 08, 09, 10, 11, 12/11/2026 — chỉ 7 ngày, không phải 42 mẫu độc lập.
Chưa đủ đánh giá mô hình Open-Meteo; tiếp tục tích lũy.

## 4. Thử nghiệm offline đã chạy

Dùng lại protocol Delta Ridge cố định: chọn nhóm đặc trưng/alpha bằng các
fold thời gian 2023/2024/2025, fit preprocessing trong tập train; 2026 đã được
xem trước nên chỉ là đánh giá khám phá. Có thử nhóm Qvề và nhóm thêm mưa;
nhóm được chọn vẫn là Qvề, alpha=1000. Không mở rộng tìm kiếm mô hình cây
sau khi xem kết quả 2026 để tuyên bố thắng trên cùng tập này.

| Giả định độ trễ | Số ngày 2026 | B0 MAE | Trung bình 3 ngày MAE | Delta Ridge MAE |
|---|---:|---:|---:|---:|
| 1 ngày | 316 | 9.334 | 9.759 | 16.670 |
| 2 ngày | 316 | 10.937 | 11.124 | 20.681 |

Đơn vị m³/s. Các số này là hồi cứu trên 316 ngày, KHÔNG so trực tiếp với
MAE 64.538 của 17 dự báo thật. Delta Ridge cải thiện phần sai số hai ngày
Qvề >300 nhưng kém tổng thể; chỉ hai ngày không đủ kết luận khả năng bắt lũ.
Không có mô hình nào mới đủ điều kiện thay B0.

Kết quả: `research/inflow_sh/runs/review-20261113-lag1` và `...-lag2`.
Đây là output nghiên cứu bị gitignore, không phải artifact triển khai.
Giả định nhận dữ liệu ngày không được coi là chứng cứ lịch sử. Zero mưa
được chủ dữ liệu xác nhận là không mưa; null vẫn thiếu. Cửa sổ mưa theo giai
đoạn và thời điểm nhận vẫn cần hoàn thiện.

## Kiểm tra và bước tiếp theo

14 bài unittest báo cáo, audit, review manifest và Delta Ridge đạt.
`git diff --check` đạt. Chưa chạy toàn bộ test backend.

Giữ B0 shadow. Hoàn thiện provenance mưa và ghi thời điểm tiếp nhận Qvề,
đối chiếu số 0/cực trị/ngày khuyết. Đóng băng protocol thử mô hình cây trên
các fold phát triển trước khi chạy; giữ các ngày tương lai chưa dùng chọn
mô hình làm kiểm tra độc lập. Chưa dùng cho vận hành tự động.

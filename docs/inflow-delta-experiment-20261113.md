# Thí nghiệm ΔQ Sông Hinh — 13/11/2026

## Phạm vi và kết luận

Chỉ chạy offline, không thay B0, lịch Celery, database hoặc artifact production.
Snapshot: `sh-production-corrected-20261113-090337.json`.
SHA256: `0a29cd922182859cb060d490ae709427cc8d27b08887410b16d99e315ba3f7b2`.
Kết luận: **giữ B0; ΔQ Ridge chưa đạt để triển khai**.

## Kiểm tra dữ liệu toàn bộ snapshot

- Khoảng ngày sản xuất: 02/01/2021–12/11/2026.
- Không có ngày trùng ở ba nguồn; không có Qvề/Qcm âm, null hoặc không hữu hạn trong các dòng hiện có.
- Thiếu Qvề hai ngày: 01/01/2022 và 06/03/2022. Không tự điền bằng 0.
- Mưa: 36 dòng finalized, 2092 dòng unknown. Không được suy ra toàn bộ số 0 là ngày khô, cũng không tự đổi số 0 thành missing.
- Các giá trị lớn nhất được liệt kê để đối chiếu, không tự loại bỏ: 2170.34 ngày 19/11/2025; 1641.072 ngày 30/11/2021; 1601.46 ngày 20/11/2025.
- Đã sửa mô tả khoảng train trong train.py: toàn bộ ngày trước 2025, không chỉ 2023–2024; thêm khoảng ngày thực tế vào báo cáo.
- Audit số học không chứng minh dữ liệu đúng nghiệp vụ hoặc thực sự có sẵn lúc 07:30.

## Giao thức ứng viên

`delta_experiment.py` huấn luyện Ridge với nhãn `actual_Qve - B0`.
Đầu ra = `max(0, B0 + delta_prediction)`. Không cắt ΔQ âm thành 0.
Điền thiếu bằng median và chuẩn hóa chỉ fit trên tập train của từng fold.

Chốt sáu ứng viên trước khi chạy: nhóm qve hoặc rain_no_alias × alpha 1/100/1000.
Validation cuốn chiếu theo năm 2023, 2024, 2025; train chỉ dùng các năm trước fold.
Loại nhãn chưa có theo giả định tại thời điểm fit và trước lần phát hành năm kế tiếp.
Chọn bằng MAE gộp các fold phát triển (trọng số theo số ngày), không dùng 2026.
Fit cuối bằng dữ liệu trước 2026 đã qua purge. Năm 2026 đã được xem trước nên chỉ
là đánh giá thăm dò; không gọi là kiểm định mù độc lập.

Mô hình chọn: nhóm qve, alpha=1000 cho cả lag1/lag2. Điều này không chứng minh mưa
không hữu ích: chất lượng mưa và bộ đặc trưng hiện tại còn giới hạn.

## Kết quả 316 ngày, lag1

| Mô hình | MAE | RMSE | Bias | NSE |
|---|---:|---:|---:|---:|
| B0 | 9.3341 | 31.6361 | -1.5077 | 0.2816 |
| B1 | 9.7593 | 30.1331 | -2.1549 | 0.3483 |
| Ridge trực tiếp trước đó | 21.1667 | 34.7163 | 15.4139 | 0.1350 |
| ΔQ Ridge | 16.6696 | 31.9528 | 11.2522 | 0.2672 |

Ridge trực tiếp và ΔQ dùng giao thức chọn khác nhau: không thể quy toàn bộ chênh
lệch cho việc thay nhãn ΔQ. Đây không phải ablation kiểm soát mọi yếu tố.
Lag2: B0 MAE 10.9374; ΔQ MAE 20.6815. Cả hai giả định đều chưa vượt B0.

## Phân tích sai số

Phân theo quý lịch, chưa gán tên mùa mưa/khô khi chưa chốt định nghĩa địa phương.
Quý IV mới tới 12/11, không so trực tiếp như một quý đủ ngày.

| Nhóm | n | MAE Ridge trực tiếp | MAE ΔQ |
|---|---:|---:|---:|
| Quý I | 90 | 19.38 | 17.66 |
| Quý II | 91 | 8.51 | 4.35 |
| Quý III | 92 | 20.33 | 16.51 |
| Quý IV một phần | 43 | 53.48 | 41.02 |
| Qvề ≤30 | 217 | 19.05 | 13.92 |
| 30<Qvề≤100 | 96 | 20.20 | 16.18 |
| 100<Qvề≤300 | 1 | 67.57 | 43.68 |
| Qvề>300 | 2 | 273.73 | 325.09 |

ΔQ giảm sai số chung so với Ridge cũ nhưng vẫn dự báo cao ở nhóm dòng chảy thấp;
hai ngày >300 vẫn dự báo thấp mạnh. Không suy ra năng lực dự báo lũ từ hai ngày.
Các nhóm theo actual chỉ dùng phân tích sau sự kiện, không phải bộ chọn mô hình online.

## Chạy lại trên PowerShell

```powershell
cd E:\SangKien\phan-mem-quan-ly-cv
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
.\.venv-inflow\Scripts\python.exe research/inflow_sh/delta_experiment.py --source research/inflow_sh/runs/sh-production-corrected-20261113-090337.json --output "research/inflow_sh/runs/delta-$stamp-lag1" --lag-days 1
.\.venv-inflow\Scripts\python.exe research/inflow_sh/delta_experiment.py --source research/inflow_sh/runs/sh-production-corrected-20261113-090337.json --output "research/inflow_sh/runs/delta-$stamp-lag2" --lag-days 2
```

Output mới hoàn toàn; từ chối ghi đè. report.json lưu hash, audit, folds, search,
phân nhóm và giới hạn; predictions.json lưu từng ngày. Không xuất model production.
Các file dữ liệu/kết quả trong runs/ được Git ignore.

## Bước tiếp theo

1. Xác minh hai ngày thiếu và các số 0 mưa unknown với nguồn gốc; không sửa tự động.
2. Đối chiếu mốc tích lũy mưa 19:00 với nhãn Qvề ngày; lưu dữ liệu mưa dự báo as-of.
3. Nếu đổi đặc trưng/loss, đăng ký giao thức phát triển mới trước; không tối ưu bằng 2026.
4. Chỉ đưa ứng viên sang shadow khi có bằng chứng phát triển phù hợp; cần giai đoạn
   tương lai chưa xem để đánh giá cuối. B0 production hiện vẫn giữ nguyên.

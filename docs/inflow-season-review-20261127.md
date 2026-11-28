# Sông Hinh: thử nghiệm ưu tiên tháng 10–3

## Kết luận

Đã bổ sung báo cáo B0 theo mùa và chạy hai phương án offline. Chưa có căn cứ
thay B0 production. Học riêng mùa không thắng ổn định; mô hình cây với mưa có
triển vọng ở một số mùa nhưng suy giảm ở mùa khác, kể cả ngày Qvề cao.

Không thay lịch Celery, không thay công thức B0, không ghi database hoặc
artifact model production. Các thay đổi mới trong báo cáo chỉ đọc dữ liệu.

## Dữ liệu và phạm vi

- Ngày thực hiện: 27/11/2026, giờ Việt Nam.
- Nguồn: bản xuất Orange Pi ngày 13/11, Qvề cuối 12/11/2026; không có dữ liệu
  trực tiếp mới tới 27/11. Manifest của bộ xuất đã được kiểm tra qua review_bundle.
- Nguồn Qvề: ThongsoSanxuat.cot_i. Các giá trị và ngày lịch sử đã được xem trong
  các lần nghiên cứu trước; đây không phải tập kiểm tra mù mới.
- Mục tiêu: trung bình Qvề ngày D+1, phát hành 07:30 D; không dự báo đỉnh tức thời.
- Mùa do người dùng chọn: ngày mục tiêu 01/10 N đến hết 31/03 N+1. Không áp đặt
  đây là mùa mưa khí hậu chuẩn cho toàn miền Trung.
- Không cập nhật hay suy diễn số ngày Open-Meteo hiện tại từ bản xuất cũ.

## Giao thức A/B

1. A học tất cả tháng trước mùa đánh giá. B chỉ học các ngày mục tiêu tháng
   10–3 trước mùa đánh giá. Cả hai vẫn có đầu vào trễ tháng 9 cho đầu tháng 10.
2. Mỗi mùa fit một lần trước lần phát hành đầu tiên. Loại nhãn huấn luyện chưa
   được giả định nhận tại mốc fit. Không refit bằng kết quả giữa mùa.
3. So sánh cùng ngày với B0 hồi cứu và trung bình 3 ngày. B0 hồi cứu không phải
   các dự báo production đã phát hành.
4. Hai nhóm: Qvề + mùa; và Qvề + mùa + Qcm + mưa (loại Xa_Ea_M_doan do lịch sử
   mã trạm chưa rõ). Không gọi nhóm sau là thử nghiệm tác động riêng của mưa.
5. Ridge alpha=1000, median và StandardScaler chỉ fit tập train. Cây nhỏ dùng
   HistGradientBoostingRegressor: 100 vòng, 7 lá, min_samples_leaf=30,
   learning_rate=0.05, l2=10, early_stopping=False, random_state=42.
6. Cấu hình cố định trước khi chạy; không chọn lại tham số từ kết quả các mùa.
   Các mùa 2022–2025 dùng so sánh phát triển, 2025–2026 và 2026–2027 được đánh
   dấu exploratory vì dữ liệu đã xem. Không tuyên bố người thắng production.
7. Chạy độ nhạy với giả định dữ liệu đến trễ 1 và 2 ngày. Không phải bằng chứng
   thời điểm nhận lịch sử. Window mưa và receipt time vẫn cần xác nhận theo dòng.

## Kết quả MAE (m³/s), độ trễ giả định 1 ngày

Đây là hai cấu hình cây cố định, không phải chọn cấu hình tốt nhất từng mùa.

| Mùa | Ngày đánh giá | B0 | A: cây + Qcm/mưa | B: cây + Qcm/mưa |
|---|---:|---:|---:|---:|
| 2022–2023 | 182 | 55.41 | 62.22 | 70.78 |
| 2023–2024 | 183 | 33.93 | 45.95 | 48.06 |
| 2024–2025 | 182 | 36.83 | 41.62 | 45.09 |
| 2025–2026 | 182 | 66.78 | 56.65 | 56.48 |
| 2026–2027, đến 12/11 | 43 | 32.62 | 29.23 | 40.02 |

Không so trực tiếp các số này với MAE 64.54 của 17 dự báo production.
Ridge Qvề học cả năm có MAE 47.54 ở mùa 2022–2023 nhưng 40.60/42.20 ở hai
mùa kế tiếp so với B0 33.93/36.83: cũng chưa thắng ổn định.

Độ trễ 2 ngày: mùa 2025–2026, B0=82.30, cây A=65.89 và cây B=67.68;
mùa 2026–2027 chưa đầy đủ, B0=36.44, A=37.53 và B=50.00. Lợi ích không bền
vững khi thay giả định thời điểm có dữ liệu.

## Các ngày Qvề cao

Ngưỡng >300 m³/s chỉ phục vụ nghiên cứu, không phải giới hạn vận hành.
Ngày thiếu tách sự kiện; các chuỗi liên tiếp không tự chứng minh trận lũ độc lập.

- Mùa 2024–2025: 7 ngày cao; MAE B0=209.39, cây A=257.88. B0 bỏ sót ngưỡng
  5 ngày, cây A bỏ sót 6 ngày — không đạt tiêu chí cải thiện ngày quan trọng.
- Mùa 2025–2026: 12 ngày cao; MAE B0=642.26, cây A=510.22 nhưng cả hai vẫn
  bỏ sót ngưỡng 7 ngày.
- Mùa 2026–2027 hiện chỉ 2 ngày cao; cả B0 và cây A đều dự báo dưới ngưỡng.

Report JSON gồm MAE/RMSE/bias/NSE, sai số ngày cao, missed/hit/false_alarm,
nhóm ngày tăng/giảm theo thực tế (chỉ phân tích sau sự kiện), sai số từng đợt
và độ lệch ngày đỉnh trong phạm vi đợt. Không dùng peak_shift để tuyên bố độ
trễ ngoài cửa sổ đợt hoặc khả năng dự báo đỉnh tức thời.

## Chạy lại trên PowerShell

```powershell
cd E:\SangKien\phan-mem-quan-ly-cv
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$source = 'E:\SangKien\backups\inflow-review\inflow-review-qFOCTycE\source.json'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
foreach ($lag in 1,2) {
    .\.venv-inflow\Scripts\python.exe research/inflow_sh/season_experiment.py `
      --source $source --lag-days $lag `
      --output "research/inflow_sh/runs/season-$stamp-lag$lag"
    if ($LASTEXITCODE -ne 0) { throw 'Thử nghiệm thất bại' }
}
```

Kết quả đã chạy tại `research/inflow_sh/runs/season-review-20261127-final-lag1`
và `...-lag2`: report.json, predictions.json; không ghi đè thư mục cũ.

Báo cáo B0 sau khi triển khai phần báo cáo mới:

```bash
sudo docker compose -f docker-compose.prod.yml exec -T app \
  python manage.py report_inflow_b0_sh
```

Các trường mới nằm trong diagnostics: groups.season và season_details,
tách publication/source_age, high_day_metrics/events. File tổng hợp từ bản xuất
cũ: `backups/inflow-review/inflow-review-qFOCTycE/review-seasons-20261127.json`.

## Quyết định tiếp theo

Giữ B0 shadow. Lấy bản xuất mới, xác nhận provenance/cửa sổ mưa, kiểm tra đợt
Qvề cao trên các mùa độc lập. Trước vòng tìm tham số mới phải chốt giao thức
phát triển và giữ dữ liệu tương lai chưa dùng chọn mô hình. Không deploy cây
chỉ vì thắng ở mùa 2025–2026 hoặc 43 ngày đầu mùa hiện tại.

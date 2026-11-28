# Quy ước mưa Excel dùng trong nghiên cứu Qvề

Đã xác nhận với người quản lý dữ liệu:

- ĐÍNH CHÍNH sau kiểm tra mã: không gán một cửa sổ cho toàn bảng. Đồng bộ ngày
  tự động cũ truy vấn 00:00:00–23:59:59 D; realtime từ 19:00 gần nhất đến hiện tại.
  Excel theo quy ước nguồn/giai đoạn, chưa đủ provenance để tự phân loại từng dòng.
- Số 0 trong Excel là không mưa; không được chuyển thành missing.
- Ô trống/NULL là thiếu; không được tự điền 0.
- Các bản ghi lịch sử được người quản lý xác nhận nhập Excel. `unknown` chỉ
  là trạng thái chưa xác định, không phải bằng chứng thiếu/sai dữ liệu.
  Database chưa có provenance riêng nên không suy ra mọi unknown tương lai đều từ Excel.

## Kết quả kiểm tra mã import admin

TramDoMuaVrainResource dùng SafeFloatWidget: số 0 và chuỗi 0 giữ thành 0.0;
ô trống, chuỗi khoảng trắng, None thành None. Các cột mưa nullable.
FlexibleDateTimeWidget giữ ngày D (00:00 VN làm nhãn), không lùi sang D−1.
Ngày lưu là nhãn; không suy ra cửa sổ quan trắc chỉ từ timestamp 00:00.
Resource không import sync_status/synced_at: dòng mới mặc định unknown;
không tự đổi dòng cũ sang finalized. Cột vắng trong file không được cập nhật;
ô trống có mặt trong cột có thể xóa giá trị cũ thành NULL, cần xem preview import.

Không thay parser số dùng chung trong lượt này. SafeFloatWidget có quy tắc đoán
dấu phân cách: chuỗi có dấu phẩy và 3 chữ số cuối có thể bị coi là hàng nghìn.
Ưu tiên ô Excel dạng số thật; chưa chứng minh mọi định dạng chuỗi đều an toàn.
Không tự sửa những số đã lưu theo quy tắc chia 1000.

## Ghép thời gian dự báo

Lúc 07:30 D, dự báo Qvề trung bình ngày D+1:
- Có thể dùng mưa nhãn D−1 nếu cửa sổ đã kết thúc và đã nhận trước 07:30 D.
  Cửa sổ ngày lịch kết thúc 00:00 D; cửa sổ 19–19 nhãn ngày cuối kết thúc 19:00 D−1.
- Không dùng tổng mưa nhãn D (chưa kết thúc).
- Pipeline offline hiện giả định nhận lúc 07:00, ngày nhãn + lag (1 hoặc 2 ngày).
  Đây là giả định hồi cứu, không chứng minh thời điểm Excel thực sự được nhận.
- Unknown không loại số mưa khỏi đặc trưng. Bộ đếm rain_unverified_days7 vẫn
  là đặc trưng chất lượng cũ; không đổi tên/giá trị để tránh thay artifact âm thầm.

Metadata trong export mới và build_dataset mô tả riêng các luồng, đánh dấu lịch
sử chưa xác định quy ước từng dòng. Helper rain_day_window bắt buộc truyền loại
cửa sổ; không mặc định Excel là 19–19. Không thay công thức số.
Snapshot/model cũ vẫn giữ nguyên. Hạn chế về zero trong các báo cáo đã đóng băng
là nhận định ở thời điểm chạy; tài liệu này bổ sung xác nhận nghiệp vụ, không sửa
ngược báo cáo cũ. Kiểm chứng từng file nguồn/ô trống vẫn là việc riêng.

## Kiểm thử

```bash
python manage.py test thongsothuyvan.tests.test_rain_excel_contract thongsothuyvan.tests.test_inflow_forecasting
```

Test resource không save model/không dùng DB: giữ zero, blank, ngày VN, status;
test đặc trưng: unknown+zero vẫn có coverage đầy đủ, NULL làm thiếu sum,
ngày D chưa kết thúc không ảnh hưởng đặc trưng lúc 07:30 D.

## Biên mẫu 10 phút và giới hạn triển khai

Mục tiêu ngày lịch là đủ [00:00 D, 00:00 D+1), không mặc định dừng 23:50.
Nếu timestamp là cuối khoảng, mẫu 00:00 D+1 bao phủ 23:50–00:00 và thuộc ngày D.
Nếu timestamp là đầu khoảng, cách chọn mẫu khác. Chưa có bằng chứng hợp đồng
  VRAIN xác nhận timestamp, nên không tự bật cờ hợp đồng trên production.

summarize_intervals đã nối vào mã đồng bộ ngày có chốt xác nhận hợp đồng. Chỉ cho
tổng đầy đủ khi contract_verified=True, có đủ 144 khoảng 10 phút hợp lệ, không
trùng/chồng lặp/NULL. Zero được cộng bình thường; thiếu khoảng trả tổng None.
Đã test ngày liền kề và khoảng cuối kết thúc 00:00; không tự lấp thiếu bằng 0.

Luồng legacy _sum_station_totals vẫn khởi tạo trạm vắng bằng 0 và bỏ qua giá trị
không phân tích được. Vì vậy finalized của luồng đó chỉ là ngày đã kết thúc,
KHÔNG chứng minh đủ mẫu. Không dùng trạng thái này làm bằng chứng chất lượng
để train. Cần xác minh payload/timestamp rồi thiết kế chuyển đổi riêng trước khi
nối tổng khoảng chuẩn vào database. Không migration, backfill hoặc ghi đè lịch sử.

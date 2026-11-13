# Tổng mưa ngày: kiểm tra độ phủ

Đồng bộ ngày dùng cửa sổ 00:00 D đến 00:00 D+1. Nếu timestamp là cuối khoảng và depth là lượng mưa riêng của 10 phút, mẫu 00:00 D+1 thuộc ngày D: đủ 144 mẫu. Không dùng 23:50 làm điểm kết thúc tổng ngày.

Chỉ bật `VRAIN_INTERVAL_CONTRACT_VERIFIED` sau khi xác nhận hai quy ước này với nguồn VRAIN. Khi chưa xác nhận, đồng bộ ngày báo lỗi và không ghi database. Không bật cờ chỉ vì truy vấn trả HTTP 200.

Truy vấn chia tối đa 12 giờ; lọc theo timestamp thực tế, không tin rằng API luôn tuân thủ start_time. Các bản sao cùng trạm/thời điểm và cùng giá trị được gộp; hai mã 957833/036606 được coi là một trạm. Giá trị khác nhau tại cùng thời điểm làm toàn bộ lần đồng bộ thất bại.

Chỉ ghi sau khi cả 9 trạm đủ mẫu hợp lệ. Thiếu trạm, mẫu null, âm, sai timestamp, mất mẫu cuối ngày hoặc trùng xung đột đều không ghi đè tổng đã có. Số 0 thực đo vẫn hợp lệ. Ngày hiện tại chỉ xét đến mốc 10 phút đã hoàn tất và giữ trạng thái provisional.

Không tự chuyển đổi hay sửa tổng lịch sử, không thay đổi cửa sổ realtime 19:00. Hàm cộng realtime cũ chưa được chuyển sang kiểm tra độ phủ này.

Kiểm tra không ghi DB:

```sh
docker compose exec -T app python manage.py test thongsothuyvan.tests.test_vrain_daily_coverage thongsothuyvan.tests.test_rain_periods
```

Các kiểm tra này dùng dữ liệu giả lập; chưa chứng minh quy ước thực tế của nhà cung cấp. Bộ test test_vrain_daily_sync đã được cập nhật fixture đủ timestamp, gồm kiểm tra ghi/cập nhật, provisional/finalized và không ghi đè khi mất mẫu cuối ngày trên database kiểm thử riêng.

Người quản lý đã xác nhận depth là lượng mưa riêng của chu kỳ 10 phút. Kiểm tra API thật qua Postman phù hợp với cách hiểu timestamp cuối chu kỳ, nhưng không chứng minh chắc chắn điều này. Cờ xác nhận vẫn giữ nguyên, không tự bật. Khi chưa bật, tác vụ tổng ngày sẽ báo lỗi có chủ đích thay vì tiếp tục ghi tổng theo cách cũ.

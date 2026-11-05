# B0 production readiness — 05/11/2026

## Lịch Việt Nam (INFLOW_B0_SH_ENABLED=true)

| Giờ | Tác vụ |
|---|---|
| 07:15 | Kiểm tra sản xuất D−1; cảnh báo nếu thiếu, trùng hoặc Qvề không hợp lệ |
| 07:30 | Phát hành B0 D+1, ưu tiên D−1, cho phép D−2 có cờ nguồn cũ |
| 07:45 | Reconcile + kiểm tra phục hồi dữ liệu |
| 09:15 | Reconcile lại + kiểm tra phục hồi dữ liệu |

Nguồn duy nhất Qvề là ThongsoSanxuat.cot_i; không gọi Sheet để tự điền dữ liệu.
Mưa và realtime giữ lịch riêng. Dự báo đã phát hành không thay đổi.

## Cảnh báo

Dùng TELEGRAM_BOT_TOKEN và TELEGRAM_CHAT_ID hiện có trong môi trường backend.
Không đưa giá trị vào Git/log/chat. Thiếu cấu hình được ghi not_configured trong
InflowB0Run.details và InflowB0InputCheck; tác vụ B0 vẫn hoạt động.
Mỗi ngày/loại lỗi gửi một lần sau khi nhận phản hồi thành công. Phục hồi gửi một lần.
Gửi thất bại sẽ thử lại ở lần kiểm tra sau. Timeout có thể đã gửi thành công ở phía
Telegram nên không bảo đảm exactly-once trong trường hợp mất phản hồi.

Lệnh sau mặc định chỉ kiểm tra và lưu log, KHÔNG gửi Telegram:

```bash
python manage.py check_inflow_b0_sh
# Chỉ khi muốn gửi cảnh báo thật và đã cấu hình:
python manage.py check_inflow_b0_sh --notify
```

Máy mất điện không thể tự gửi Telegram. Chưa tạo check giám sát bên ngoài trong
thay đổi này; dùng Healthchecks riêng nếu cần phát hiện preflight không chạy.
Thông báo backup hiện có không chứng minh tác vụ B0 đang chạy.

## Lịch sử sản xuất

0027 thêm updated_at, InflowB0InputCheck, ProductionQveRevision.
0028 tạo trigger PostgreSQL: insert/update/delete, kể cả bulk_update/bulk_create
và SQL trực tiếp đều ghi phiên bản khi Qvề/ngày/nhà máy thay đổi, trong cùng
transaction. Rollback cũng rollback lịch sử. updated_at được cập nhật ở database.
Dữ liệu cũ có revision baseline tại lúc triển khai, updated_at=null; không
giả định đã biết thời điểm sửa trong quá khứ.

row_actor_id là updated_by của dòng dữ liệu, không phải bằng chứng danh tính
người chạy SQL trực tiếp. Các audit nghiệp vụ hiện có tiếp tục giữ thông tin
nguồn thao tác. Trigger không chống người có quyền chủ database sửa/xóa lịch sử.
SQLite không có trigger này; kiểm thử và vận hành lịch sử đầy đủ yêu cầu PostgreSQL.
Admin các bảng lịch sử chỉ đọc. Không khôi phục Qvề cũ tự động.

## Export và nghiên cứu

export_inflow_sh xuất sh-production-source-v2, Qvề=cot_i, MNH=cot_g,
Qcm=cot_j; hydrology là tên nhóm dữ liệu chuẩn hóa, không phải bảng thủy văn.
Audit v2 và sự kiện audit SH dùng sản xuất. Audit SH giữ so sánh thủy văn cũ
chỉ để đối chiếu, không dùng nó làm nhãn hay fallback.

train.py mặc định từ chối schema cũ. Chỉ tái lập v1 đã đóng băng mới dùng
--allow-legacy-hydrology. Artifact mới ghi source_schema/qve_source; predict
từ chối ghép artifact và nguồn khác nhau. Dùng thư mục output mới.
Lịch sử mới không biến dữ liệu quá khứ thành tập as-of hoàn chỉnh. Chưa train
lại mô hình thật; chưa có kết luận độ chính xác mới.

## Triển khai Orange Pi

Backup DB trước. Sau khi pull, build app thành công và tag cùng image cho worker/beat:

```bash
cd /var/www/backend/phan-mem-quan-ly-cv
sudo docker compose -f docker-compose.prod.yml stop worker celery-beat
sudo docker compose -f docker-compose.prod.yml run --rm --no-deps --entrypoint python app manage.py migrate --plan
sudo docker compose -f docker-compose.prod.yml run --rm --no-deps --entrypoint python app manage.py migrate --noinput
# Chỉ tiếp tục khi migration thành công:
sudo docker compose -f docker-compose.prod.yml up -d --no-build --no-deps --force-recreate app worker celery-beat
sudo docker compose -f docker-compose.prod.yml exec app python manage.py check_inflow_b0_sh
sudo docker compose -f docker-compose.prod.yml exec app python manage.py publish_inflow_b0_sh --dry-run
sudo docker compose -f docker-compose.prod.yml exec app python manage.py reconcile_inflow_b0_sh
sudo docker compose -f docker-compose.prod.yml logs --tail=80 worker celery-beat
```

Migration có khóa bảng ngắn khi cài trigger/baseline; chọn thời điểm ít thao tác,
không xóa database/volume. Nếu migration lỗi, dừng triển khai và xem lỗi.
Không tự xóa migration hoặc quay lui làm mất các bảng lịch sử.

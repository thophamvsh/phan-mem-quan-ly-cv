# Sông Hinh: chuyển nguồn lưu lượng xả tràn sang Qtranbt

## Hợp đồng dữ liệu

- `Qtranbt` thay thế, **không cộng** `Qtran` cho xả tràn Sông Hinh.
- API realtime trả thêm `Qxatran` (giá trị hợp lệ không âm hoặc null),
  `qxatran_source = Qtranbt`; vẫn giữ nguyên `Qtran` từ nguồn.
- Snapshot giữ `qtran` cũ, thêm `qtranbt`, `mntlcnn` nullable; serializer
  trả `qxatran` hiệu dụng. Với snapshot cũ, chỉ dùng `raw_data.Qtranbt`
  nếu thực sự có và hợp lệ; không dùng `qtran` thay thế.
- `MNTLCNN` là mực nước cửa nhận nước, không thay `MNTL` để tra dung tích.
- Vĩnh Sơn tiếp tục dùng Qtran, không thay đổi nghiệp vụ.

## Công thức

Qvề = (Vcuối − Vđầu) × 1.000.000 / số giây thực tế
      + trung bình Qcm hai đầu + trung bình Qtranbt hai đầu.

Giá trị 0 hợp lệ; thiếu/null/âm/không hữu hạn không được đổi thành 0.
Khoảng chuyển từ mẫu thiếu Qtranbt sang mẫu có Qtranbt không tính Qvề.
Metadata ghi `spill_source` để đối chiếu. Qvề lịch sử không tự tính lại.
Frontend không công bố Qvề trung bình đủ ngày nếu thiếu khoảng chuyển tiếp.
Qvề trung bình ngày Sông Hinh còn yêu cầu tất cả khoảng có metadata
`spill_source = Qtranbt`, không trộn kết quả cũ tính bằng Qtran vào ngày mới.
Lịch sử Qtràn thiếu nguồn Qtranbt hiển thị dấu thiếu dữ liệu, không giả lập
số xả lịch sử bằng số hiện tại. Chỉ backfill khi có bằng chứng nguồn thực tế.

## Triển khai

1. Backup database và ghi nhận commit đang chạy.
2. Review/commit riêng nhánh `fix/songhinh-qtranbt` backend và frontend.
3. Pull/build image backend mới; chạy `python manage.py migrate` bằng image
   mới trước khi khởi động app/worker/beat với mã mới (migration 0029).
4. Triển khai frontend cùng thay đổi này. Không đưa frontend mới lên trước
   backend nếu cần hiển thị lịch sử `qxatran` đầy đủ.
5. Kiểm tra snapshot mới có qtranbt/mntlcnn, qxatran đúng Qtranbt, metadata
   spill_source đúng; hai mẫu hợp lệ mới tính Qvề. Không gọi lưu thủ công
   nhiều lần liên tiếp chỉ để tạo đủ hai mẫu giả chu kỳ.

## Nhánh dự báo chưa commit

Các thay đổi dự báo trước đó được giữ trong stash có nhãn
`wip-forecast-before-qtranbt-20261128` (bao gồm file untracked).
Không pop stash vào nhánh Qtranbt. Sau khi commit/cất riêng sửa Qtranbt,
chuyển về main, xem `git stash list`, rồi `git stash apply` đúng stash đó
để tiếp tục công việc dự báo. Chỉ xóa stash sau khi xác minh đã phục hồi đủ.

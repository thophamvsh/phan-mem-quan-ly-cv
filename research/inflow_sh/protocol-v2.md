# Đề xuất giao thức Qvề Sông Hinh v2

Ngày: 26/10/2026. **Chưa huấn luyện v2 hoặc thay thế B0 đang theo dõi.** Kết quả v1 được giữ nguyên; tập test 2026 đã được xem nên không còn là tập kiểm tra cuối độc lập cho các lựa chọn mới được gợi ý từ kết quả đó.

## 1. Chất lượng mã và encoding

`train.py`, `predict.py`, `report.py` được format bằng Black, tách các câu lệnh nối dấu chấm phẩy thành dòng riêng, tách import và chuẩn hóa khoảng trắng. AST trước/sau format được so sánh để bảo đảm không đổi thuật toán v1. `report.py` và Markdown kết xuất dùng UTF-8 không BOM; có test kiểm tra chữ Việt trong template và không có ký tự thay thế. Không đổi logic, split, alpha hoặc số liệu v1 trong đợt format.

## 2. Mùa vụ, điều chuẩn và loss

Quan sát v1 cho thấy Ridge có thể bị lệch mức nền giữa giai đoạn phát triển và 2026. Đây là dấu hiệu cần kiểm tra drift và khả năng khái quát, chưa chứng minh hệ số chặn do mùa lũ là nguyên nhân duy nhất.

Đăng ký trước các nhóm thí nghiệm trên development, với ngân sách cấu hình hữu hạn:

- Mở dải alpha theo log, ví dụ từ 10^-4 đến 10^6. Đây là dải **đề xuất**, chưa thay `ALPHAS` của v1. Thử dải rộng theo vòng validation lồng, không quét để tìm kết quả đẹp trên 2026.
- Ridge với mùa vụ hiện tại làm đối chứng; thêm số hạng Fourier bậc thấp hoặc tương tác mùa–Qvề/mưa để thử phi tuyến có kiểm soát.
- Thử mô hình riêng mùa khô/mùa mưa sau khi nghiệp vụ chốt mùa và số sự kiện đủ. Không chia theo mức Qvề thực tế tương lai, không mặc định tháng cố định hay cho mỗi mùa nhiều tham số khi mẫu ít. Ghi rõ cách chuyển mùa và fallback khi một mùa thiếu dữ liệu.
- So sánh dự báo phần thay đổi so với Persistence thay vì trực tiếp Qvề, dùng cùng bộ thông tin đã biết tại T. Đây là cấu trúc ứng viên, không phải cải thiện đã được chứng minh.
- Thử Huber để đánh giá độ nhạy với nhãn nhiễu, đồng thời kiểm tra việc giảm trọng số đỉnh lũ thật. Không tự coi đỉnh lớn là lỗi hoặc xóa nó.
- Thử quantile q=0,5/0,75/0,9 bằng pinball loss. P90 không phải cận bảo đảm an toàn; cần kiểm tra độ bao phủ, underforecast đỉnh, dự báo thừa và quantile crossing.

Chỉ chọn cấu hình bằng rolling/event-forward hoặc nested validation trên dữ liệu phát triển. LOFEO có train từ sự kiện sau trận đang giữ chỉ được báo cáo như đánh giá hồi cứu. Mọi preprocessing đều fit lại trong từng fold; purge theo lookback/chân trời. Tập kiểm tra cuối phải là giai đoạn/sự kiện tương lai chưa dùng thiết kế và chọn mô hình. Báo cáo cả kết quả kém hơn baseline, không nâng model chỉ vì MAE trung bình giảm.

## 3. Mưa dự báo D và D+1

NWP/Open-Meteo là hướng ưu tiên để bổ sung thông tin các cơn mưa chưa xảy ra. **Không gọi đây là “chìa khóa duy nhất” hoặc bảo đảm thắng Persistence.** Giá trị còn phụ thuộc sai số mưa, độ đại diện lưu vực, trạng thái ẩm/dòng chảy, chất lượng nhãn, chân trời và cách đánh giá. Có thể cải thiện các mô hình khác bằng dữ liệu trạng thái hoặc phương pháp tốt hơn, nhưng đều phải kiểm chứng ngoài mẫu.

Mỗi lần phát hành 07:30 D:

1. Chọn đúng forecast revision đã nhận không muộn hơn T; lưu ID, thời điểm nhận/phát hành và mô hình nguồn nếu có. Không lấy bản mới hơn để sửa ngược đặc trưng.
2. Tạo đặc trưng mưa cho phần còn lại của D và toàn D+1. Tổng forecast cả D nếu được dùng phải ghi đúng là tổng ngày, không diễn giải thành lượng còn lại. Nếu ghép quan trắc trước T với forecast sau T, khoảng thời gian không được chồng lấn và chỉ dùng mẫu đã nhận tại T.
3. Giữ mưa thực đo quá khứ làm nhóm riêng. Xác suất giáng thủy cực đại không phải khoảng tin cậy của tổng mm ngày; không dùng sai ý nghĩa.
4. Điểm Đập Tràn chưa phải mưa bình quân lưu vực. Chỉ tổng hợp nhiều ô/trạm bằng trọng số khi có ranh giới/phương pháp đã xác minh; không cộng mm các điểm thành mưa lưu vực.
5. Đánh giá đối chứng: không NWP, thêm mưa D, thêm D+1, thêm cả hai; cùng issue_time và dữ liệu có sẵn. Giữ cờ thiếu/stale, không đổi forecast thiếu thành 0.

Cần các lần forecast được lưu trước quan trắc, có nhiều sự kiện độc lập để chia train/calibration/test; số hàng hourly trong một revision không thay thế số lần phát hành hoặc số trận mưa. Nếu chưa đủ archive, tiếp tục thu thập và chạy shadow; không dùng mưa tương lai thực đo để giả mưa dự báo lịch sử. Nếu lấy archive từ nhà cung cấp khác phải kiểm tra đó là dự báo được phát hành khi đó, không phải tái phân tích, và ghi rõ khác phiên bản/mô hình.

## 4. Điều kiện trước triển khai

- Nguồn Qvề chuẩn và đơn vị/mốc ngày đã chốt; cần tiếp tục theo dõi giờ duyệt/nhận thực tế và quy ước Qcm/mưa.
- Có dữ liệu prospective để đối chiếu B0 và v2 trên cùng đích/giờ phát hành.
- Có lợi ích ổn định theo mùa/sự kiện/chân trời, không chỉ giảm sai số trên các ngày nước thấp.
- Kiểm tra artifact/runtime tương đương, thiếu dữ liệu và tài nguyên trên Orange Pi thực tế. Không mặc định ONNX hoặc model theo mùa tự động nhẹ/chính xác hơn.
- Mặc định tắt; không thay forecast hoặc evaluation đã lưu. Nếu chưa đạt thì tiếp tục B0 thử nghiệm và báo cáo giới hạn.

# MUSE AI Personal Studio

Web tạo video AI chạy trên máy Windows của chủ dự án: vừa tự dùng, vừa bán lại cho khách (khách nạp tiền vào ví, trả theo giây video).

## Đọc trước khi làm
1. `docs/PROJECT.md`: mục tiêu, hiện trạng, cách chạy và kiểm thử.
2. `docs/WORKLOG.md`: lịch sử theo ngày và việc đang chờ.
3. `BAN_GIAO_CLAUDE.md` (nếu có): ghi chú riêng của chủ dự án. File này không nằm trong git, đừng đưa nội dung của nó vào file được git theo dõi.

## Sau mỗi buổi làm
Thêm vào đầu `docs/WORKLOG.md` một mục theo ngày: đã làm gì, kiểm tra thế nào, còn dở gì. Cập nhật `docs/PROJECT.md` nếu hiện trạng đổi.

## Cách làm việc
- Trả lời bằng tiếng Việt, từ dễ hiểu, vào thẳng việc. Chủ dự án hay gõ tắt.
- Commit và push tự động: hook `.claude/hooks/worklog_check.py` chạy khi agent dừng, nhắc ghi nhật ký rồi đẩy lên GitHub (chủ dự án yêu cầu ngày 31/12/2026). Không đưa `.env`, dữ liệu, bản sao lưu hay ghi chú riêng lên.

## Luật phải giữ
**Tiền và khoá**
- Không hỏi, đọc, in, ghi log hay lưu API Key dạng chữ thường. Chỉ chủ nhập key trong Cài đặt.
- Chỉ chủ hoặc khách bấm mới được tạo video trả tiền. Agent không tự tạo, kể cả để thử. Thử bằng máy chủ giả.
- Gửi lại yêu cầu tạo phải cùng mã chống trùng và cùng khoá. Video lỗi không tự chạy lại.
- Không bật tự nạp tiền, không đổi thanh toán hay hạn mức bên nhà cung cấp. Mở Studio không được tự tạo video.
- Tạo hàng loạt trả tiền chỉ ở trang Hàng loạt và nút Chạy của trang Quy trình (chủ dự án yêu cầu ngày 01/01/2027), sau khi xác nhận tổng tiền. `POST /api/jobs/batch` không nhận tác vụ trả tiền.
- Đổi giá hay khuyến mãi phải tính lại lãi.

**Khách hàng**
- Khách không được thấy tên nhà cung cấp, giá gốc, số dư gốc hay lỗi kỹ thuật.
- Thu tiền bằng QR tự tạo có hạn, không dùng QR tĩnh.
- Không người mua giả, đánh giá giả, đếm ngược giả hay giá gốc bịa.

**Mã nguồn**
- Không viết lại từ đầu, không bỏ chức năng cũ, không thay Wan 2.2 Local, không tự đổi công nghệ, không tự tải model hay cài gói toàn cục.
- Không sửa hay xoá kiểm thử cũ chỉ để cho đạt. Báo riêng kết quả máy chủ giả và kết quả thật.
- Không báo "xong" khi chưa kiểm tra. Không bịa số liệu hay trạng thái.
- Sao lưu vào `backups/` trước khi sửa lớn. Không xoá file thật khi chưa hỏi.
- `frontend/` không chứa đường dẫn ngoài hay tài nguyên ngoài.
- Trước khi khởi động lại Studio, kiểm tra không có video đang chạy (video chưa gửi sẽ bị huỷ và hoàn tiền).

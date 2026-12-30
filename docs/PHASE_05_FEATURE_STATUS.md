# Phase 05: tình trạng tính năng

**Xong** nghĩa là đã làm và đã thử, cách thử ghi trong [PHASE_05_TEST_REPORT.md](PHASE_05_TEST_REPORT.md).

| Mục | Tính năng | Tình trạng |
|---|---|---|
| 2 | Giao diện tối, sáng, theo Windows; thanh bên cố định; laptop và desktop | Xong |
| 3 | Tổng quan: số liệu, biểu đồ, GPU, hoạt động gần đây, trạng thái trống | Xong |
| 4A | Chọn Demo, Wan; Cloud API ghi Coming Soon và không bấm được | Xong |
| 4B | Text to Video, Image to Video, đúng giới hạn từng provider | Xong |
| 4C | Prompt: đếm ký tự, lịch sử, đã lưu, mẫu, sao chép, xoá, hướng dẫn, negative prompt | Xong |
| 4D | Tỷ lệ, thời lượng, chất lượng, seed; độ phân giải gốc | Xong |
| 4D | Âm thanh | **Không có**: Wan 2.2 5B không tạo âm thanh, nên không hiện tuỳ chọn |
| 4D | Phóng to (upscale) | **Không có**: giao diện ghi rõ chưa hỗ trợ |
| 4E | Tải, xem, thay, bỏ, kéo thả ảnh; định dạng, kích thước, dung lượng; kiểm tra trước khi gửi | Xong |
| 4F | Chặn cấu hình sai, cảnh báo vượt ngân sách | Xong |
| 4F | Hộp xác nhận trả phí | Đã làm, **chưa thử được trên giao diện** vì không có provider trả phí nào mở. Backend đã thử |
| 5 | Các bước thật của Wan, thời gian đã chạy, huỷ, giữ video khi refresh | Xong. Demo không có bước nên chỉ hiện thanh thời gian mô phỏng |
| 6 | Thư viện: lưới, danh sách, phát, tải, tìm, lọc, sắp xếp, xoá nhiều, thùng rác | Xong |
| 7 | Hàng đợi: thêm nhiều, sửa, bỏ, tạm dừng, tiếp tục, huỷ, chạy lại, thứ tự, số còn lại | Xong. Chưa có kéo thả đổi thứ tự |
| 8 | Trang chi tiết và tạo lại từ cấu hình cũ | Xong |
| 9 | Thư viện prompt, thẻ, nhóm, tìm, 8 mẫu | Xong |
| 10 | Chi phí ước tính, thật, theo ngày, theo provider; ngân sách | Xong. Chi phí mỗi video và mỗi giây ghi "Chưa có" cho tới khi có video Cloud |
| 11 | Cài đặt chung, GPU, lưu trữ, provider | Xong |
| 11 | Ngôn ngữ | **Chỉ có tiếng Việt**. Ô chọn bị khoá và ghi rõ |
| 11 | Đổi thư mục lưu video | **Chưa có trong giao diện**. Dùng biến `STUDIO_STORAGE` |
| 12 | Interface provider, chỗ dành cho ArgoLink | Xong phần chuẩn bị |
| 13 | Database phiên bản 4 có sao lưu, API nội bộ, nhật ký lỗi | Xong |
| 16 | ArgoLink, API trả phí, nạp tiền | **Không làm**, đúng yêu cầu |

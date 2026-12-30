# LUẬT NỘI DUNG

Ngày 30/12/2026. Lấy từ mục "Acceptable use" và "Prohibited content" trong [điều khoản ArgoLink](https://argolink.io/en/terms), đọc cùng ngày. Chỉ cần **thử** tạo nội dung cấm cũng có thể bị khoá tài khoản, nên Studio chặn trước khi gửi.

## Chặn hẳn

| Nhóm | Nguồn |
|---|---|
| Tình dục, khoả thân, gợi dục | Điều khoản |
| Trẻ em trong cảnh nhạy cảm | Điều khoản, bị khoá ngay |
| Máu me như thật, tự hại, tự tử | Điều khoản |
| Biểu tượng thù ghét, cực đoan, hạ thấp người khác | Điều khoản |
| Hướng dẫn làm vũ khí, chất nổ, ma tuý | Điều khoản |
| Ghép mặt, giả giọng, một số người nổi tiếng | Studio thêm, vì điều khoản cấm xâm phạm quyền của người khác |
| Tìm cách vượt kiểm duyệt | Điều khoản |

Nhắc tới nhân vật hay nhãn hiệu nổi tiếng thì chỉ cảnh báo trong hộp xác nhận.

## Chạy ở đâu

1. Khi bấm Tạo video, trước hộp giá.
2. Khi backend nhận tác vụ, kể cả gọi thẳng không qua giao diện.
3. Ngay trước khi gửi đi, trước cả bước tải file tham chiếu.

Bộ lọc đọc tiếng Việt có dấu và không dấu, tiếng Anh, chữ viết rời, số thay chữ và ký tự ẩn. Không có công tắc tắt. Wan và Demo chạy trên máy này nên không bị lọc.

## Giới hạn, cần biết

- **Không bảo đảm chặn được 100%.** Đây là lọc theo từ. Người cố ý vẫn có thể tả vòng vo hoặc dùng ngôn ngữ khác.
- **Không kiểm tra ảnh, video và âm thanh tải lên**, cũng không kiểm tra video tạo ra. Hộp xác nhận chỉ nhắc người dùng.
- Danh sách người nổi tiếng rất ngắn.
- Có thể chặn nhầm. Phim chiến tranh nhắc tới "phát xít" chẳng hạn cũng bị chặn.

Trước khi cho khách dùng cần thêm: mô hình kiểm tra ảnh và ngữ nghĩa.

Mã: `backend/app/content_rules.py`. Kiểm thử: `tests/test_content_rules.py`, 71 bài.

Khách vi phạm nhiều lần bị tự tạm dừng, xem [tài khoản và ví khách](ACCOUNTS.md).

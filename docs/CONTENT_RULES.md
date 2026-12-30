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

## Từ mơ hồ (sửa ngày 31/12/2026)

Từ hay gặp trong câu bình thường chỉ bị chặn khi đi cùng ngữ cảnh xấu:

| Từ | Cho qua | Vẫn chặn |
|---|---|---|
| không che | không che mặt, không che ô, không che logo | phim không che, video cô gái không che, không che ngực |
| đổi mặt, thay mặt | đổi mặt sang trái, đổi mặt thành con mèo, thay mặt công ty | đổi mặt thành ca sĩ, thay mặt anh ấy bằng mặt tôi |
| chặt đầu, cắt cổ, nội tạng | chặt đầu cá, cắt cổ áo, nội tạng bò | chặt đầu người, nội tạng lòi ra |
| cực đoan, khủng bố, kỳ thị | thời tiết cực đoan, chống khủng bố | cờ khủng bố, kỳ thị người da đen |
| súng, bom | lính cầm súng, phong cách phim chiến tranh | cách làm bom, hướng dẫn chế tạo súng |

Có trẻ em trong câu thì các từ về quần áo và "không che" vẫn xét chặt. Muốn thêm ngữ cảnh bình thường: sửa `CONTEXT`, `CONTEXT_ADULT` hoặc `FACE_FINE`, rồi thêm câu vào `USUAL` trong bài kiểm thử.

## Chạy ở đâu

1. Khi bấm Tạo video, trước hộp giá.
2. Khi backend nhận tác vụ, kể cả gọi thẳng không qua giao diện.
3. Ngay trước khi gửi đi, trước cả bước tải file tham chiếu.

Bộ lọc đọc tiếng Việt có dấu và không dấu, tiếng Anh, tiếng Trung giản thể và phồn thể (chưa đọc ngôn ngữ khác), chữ viết rời, số thay chữ và ký tự ẩn. Không có công tắc tắt. Wan và Demo chạy trên máy này nên không bị lọc.

## Giới hạn, cần biết

- **Không bảo đảm chặn được 100%.** Đây là lọc theo từ. Người cố ý vẫn có thể tả vòng vo hoặc dùng ngôn ngữ khác.
- **Không kiểm tra ảnh, video và âm thanh tải lên**, cũng không kiểm tra video tạo ra. Hộp xác nhận chỉ nhắc người dùng.
- Danh sách người nổi tiếng rất ngắn.
- Viết không dấu "doi mat ... thanh ..." không bị bắt vì trùng với "đôi mắt".
- Có thể chặn nhầm. Phim chiến tranh nhắc tới "phát xít" chẳng hạn cũng bị chặn.

Trước khi cho khách dùng cần thêm: mô hình kiểm tra ảnh và ngữ nghĩa.

Mã: `backend/app/content_rules.py`. Kiểm thử: `tests/test_content_rules.py`, 190 bài.

Khách vi phạm nhiều lần bị tự tạm dừng, xem [tài khoản và ví khách](ACCOUNTS.md).

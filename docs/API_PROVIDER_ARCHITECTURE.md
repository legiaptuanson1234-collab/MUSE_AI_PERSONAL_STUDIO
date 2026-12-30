# API PROVIDER ARCHITECTURE

Phase 04 chỉ dựng khung. **Chưa có API trả tiền nào được nối, và không cái nào bật được.** Studio không có mã gọi mạng, không có chỗ nhập API key và không có API giả lập.

## Ba loại nhà cung cấp

| Loại | Hiện có | Kết quả | Tiền |
|---|---|---|---|
| `demo` | Demo (Mock) | Video mẫu có sẵn, luôn ghi rõ là Demo | 0₫ |
| `local` | Wan 2.2 Local | Video AI thật, tạo trên GPU của máy | 0₫ |
| `cloud` | Meta, fal.ai, OpenRouter | Chưa nối, chỉ có tên và giá | Trả theo giây |

Loại được hiển thị ở trang Provider, kèm danh sách những gì cloud còn thiếu.

## Provider Manager

`backend/app/providers/manager.py` là nơi duy nhất quyết định một nhà cung cấp có được dùng hay không. Một tác vụ cloud phải qua đủ các cổng sau:

| # | Cổng | Ở đâu | Hiện tại |
|---|---|---|---|
| 1 | Khoá trong mã | `REAL_API_LOCKED` trong `config.py` | **Đóng** |
| 2 | Đã viết phần kết nối | `VideoProvider.integrated` | Chưa có |
| 3 | Có API key | `CredentialSource.has()` | Chưa có nơi cất, luôn trả lời "không" |
| 4 | Người dùng đã bật | cài đặt `enabled_cloud`, mặc định rỗng | Chưa bật |
| 5 | Đã xác nhận chi phí của từng video | `confirmed_cost_usd`; thiếu hoặc thấp hơn giá dự kiến thì HTTP 402 | Sẵn sàng |
| 6 | Còn ngân sách | giới hạn mỗi video, mỗi ngày, mỗi tháng; vượt thì HTTP 409 | Sẵn sàng |

Các cổng 1–4 được kiểm tra khi thêm tác vụ và kiểm tra lại ngay trước khi gửi, nên khoá lại lúc tác vụ đang chờ vẫn chặn được. Cài đặt, SQLite và biến môi trường không mở được cổng 1.

Tắt một API khi video đang chạy thì Studio vẫn theo dõi và tải video đó về, vì tiền đã bị trừ.

## Theo dõi chi phí từng tác vụ

| Cột | Ý nghĩa |
|---|---|
| `est_cost_usd` | Giá dự kiến. Với Demo và Wan là giá tham khảo nếu dùng API thật |
| `confirmed_cost_usd` | Mức người dùng đã đồng ý, để trống nếu miễn phí |
| `charged_cost_usd` | Tiền bị trừ. Luôn 0 với Demo và Wan |

- Thêm nhiều video một lần thì ngân sách tính cho cả nhóm. Vượt thì không video nào được thêm.
- Tác vụ thất bại vẫn tính vào ngân sách, vì Meta không nói rõ có tính tiền hay không. Tác vụ bị huỷ trước khi gửi thì không tính.
- Trang Chi phí có bảng tổng theo từng nhà cung cấp.
- `charged_cost_usd` của cloud hiện lấy theo giá niêm yết. Khi nối API thật, phải thay bằng số trong hoá đơn hoặc phản hồi của họ nếu có.

## Nối một API thật sau này

1. Viết lớp con của `VideoProvider` với `create`, `get_status`, `download`, `is_real_api=True` và `poll_seconds=15` (Meta khuyên hỏi mỗi 10–20 giây).
2. Viết `CredentialSource` thật. Đề xuất dùng Windows Credential Manager. Key không được nằm trong mã, SQLite, log hay phản hồi HTTP.
3. Nới `netguard` cho đúng tên miền của API đó.
4. Thêm hộp xác nhận chi phí ở giao diện; backend đã đòi sẵn.
5. Chạy một video ngắn, đối chiếu tiền bị trừ với trang thanh toán.
6. Đổi `REAL_API_LOCKED` chỉ khi bạn duyệt riêng việc dùng API trả tiền.

Yêu cầu bị ngắt giữa chừng lúc đang gửi sẽ thành Failed và không tự gửi lại, để không bị tính tiền hai lần.

## Đã kiểm thử

`tests/test_queue.py` dùng một nhà cung cấp trả tiền giả, chỉ tồn tại trong bài test và không gọi mạng, để thử từng cổng, việc ghi chi phí, khoá lại giữa chừng và huỷ trước khi gửi. Chưa có gì được thử với API thật.

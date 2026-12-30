# PHASE 02 REPORT

Ngày: 30/12/2026. Trạng thái: **hoàn thành, chờ phê duyệt Phase 03**. Chi phí: 0₫.

## Đã làm

- Giao diện tối, 5 trang: Studio, Thư viện, Lịch sử, Chi phí, Provider.
- Text to Video, Image to Video (tối đa 10 ảnh), 5 tỷ lệ, 4 thời lượng.
- MockProvider mô phỏng chờ, tiến trình, thành công, thất bại, ngẫu nhiên.
- 20 video mẫu, có chữ "VIDEO MẪU · DEMO" ngay trên hình.
- SQLite, lưu video trong `storage/videos`.
- Bảng ước tính, giới hạn ngày và tháng, thống kê.
- Khoá API thật nhiều lớp.
- `START_STUDIO.bat`.

## Khác với bản kế hoạch Phase 01

- Không cài PyAV, theo yêu cầu của bạn.
- Không viết sẵn mã gọi Meta API. Kế hoạch cũ có phần này, nhưng bạn yêu cầu khoá hoàn toàn nên Meta, fal và OpenRouter chỉ có tên và giá.

## Quyết định tôi tự chọn

| Quyết định | Lý do |
|---|---|
| Ảnh chỉ dùng ở Image to Video | Giữ Text to Video đơn giản |
| Không có ô nhập API key | Phase 02 không dùng key |
| Giới hạn mặc định 1 USD/ngày, 10 USD/tháng | Mức thận trọng, sửa được ở trang Chi phí |
| Tỷ giá 26.300₫ | Giả định từ Phase 01, sửa được |
| Giới hạn không chặn Demo | Demo không tốn tiền; có ô bật để thử |

## Giới hạn hiện tại

- Video mẫu không liên quan tới prompt hay ảnh của bạn.
- Chưa có nút xoá tác vụ, video hay ảnh. Muốn dọn thì phải xoá trong `storage/` khi Studio đã tắt.
- Ảnh đã tải lên nhưng không dùng vẫn nằm trong `storage/uploads`.

## Quy tắc đã giữ

- 5 tài liệu Phase 01 giữ nguyên, so bằng SHA-256.
- Mọi file mới nằm trong `MUSE_AI_PERSONAL_STUDIO`.
- Không cài gói toàn cục, không dùng key, không gọi API.

## Cần bạn quyết định cho Phase 03

1. Nối Wan 2.2 local (miễn phí, chất lượng thấp hơn), fal.ai (mua credit trước) hay Meta (trả sau, không có trần chi cứng)?
2. Nếu dùng API trả tiền: số tiền tối đa bạn chấp nhận cho lần thử đầu?

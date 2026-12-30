# API RESEARCH — Phase 01

Ngày đọc tài liệu: 30/12/2026. Chưa gọi API lần nào, chưa tạo tài khoản. Mọi hành vi dưới đây là **theo tài liệu**, chưa kiểm chứng bằng request thật.

## 1. Kết luận

Meta **có API chính thức** cho tạo video: model `muse-video-2.0`. Meta công bố giá ngày 16/12/2026. README của moonreel nói "Meta không có API video"; câu đó viết theo tình hình tháng 10/2026 và nay đã lỗi thời.

## 2. Endpoint

Base URL: `https://api.meta.ai/v1`

| Việc | Request |
|---|---|
| Tạo job | `POST /videos` (body JSON) |
| Xem trạng thái | `GET /videos/{video_id}` |
| Tải MP4 | `GET /videos/{video_id}/content` |
| Liệt kê video | `GET /videos` (`limit`, `cursor`, `has_more`) |

**Xác thực:** header `Authorization: Bearer <key>`. Tài liệu dùng biến môi trường `MODEL_API_KEY`.

**Lưu ý:** không dùng `videos.create` của OpenAI SDK. SDK gửi multipart và endpoint từ chối. Phải gửi HTTP JSON trực tiếp.

## 3. Request schema

| Trường | Giá trị |
|---|---|
| `model` | `muse-video-2.0` |
| `prompt` | Mô tả cảnh. Gọi tham chiếu bằng `@Image1`, `@Video1`, `@Audio1` (phân biệt hoa thường, đếm từ 1) |
| `reference_images` | Tối đa 20 ảnh, mỗi ảnh là `file_id` hoặc `image_url` (URL công khai hoặc base64) |
| `reference_videos` | Tối đa 5 video: `video_url`, `file_id` hoặc `video_id`. Dùng để sửa, đổi phong cách, chép chuyển động máy quay |
| `reference_audios` | Tối đa 5 clip, tổng tối đa 128 MiB |
| `previous_video` | Clip cần nối tiếp từ khung hình cuối |
| `duration` | Số nguyên 4–30 giây, mặc định 10 |
| `ratio` | `16:9` (mặc định), `9:16`, `4:3`, `3:4`, `1:1`, `21:9` |
| `resolution` | Chỉ có `720p` |
| `safety_identifier` | Tuỳ chọn, tối đa 64 ký tự. Không cần khi tự dùng |

Ví dụ:

```json
{
  "model": "muse-video-2.0",
  "prompt": "A lighthouse keeper climbs the spiral stairs at dawn, lantern in hand.",
  "duration": 5,
  "ratio": "16:9"
}
```

## 4. Response schema

```json
{
  "type": "video",
  "id": "video_abc123",
  "object": "video",
  "model": "muse-video-2.0",
  "status": "queued",
  "progress": 0,
  "created_at": 1797465600,
  "size": "1280x720",
  "seconds": "10"
}
```

- `status`: `queued` → `in_progress` → `completed` hoặc `failed`.
- `progress`: chỉ là 0 rồi 100, không tăng dần. Giao diện không nên vẽ thanh phần trăm.
- `seconds` là chuỗi, không phải số.
- Khi xong có thêm `completed_at` và `prompt`.
- Khi `failed` có `error` gồm `code`, `message`, `retryable`; có thể kèm `block_reasons`.

## 5. Quy trình

1. `POST /videos`, lưu `id` xuống đĩa ngay để không tạo trùng khi app bị tắt.
2. Hỏi trạng thái mỗi 10–20 giây. Render thường mất 1–4 phút.
3. Khi `completed`, tải MP4. Video được giữ **30 ngày** rồi xoá.

Đầu ra: MP4, H.264, 24 fps, âm thanh AAC.

## 6. Giới hạn

| Giới hạn | Giá trị |
|---|---|
| Thời lượng mỗi clip | 4–30 giây. Meta khuyên khoảng 10 giây |
| Tốc độ gọi | 20 request/phút mỗi team |
| Video đầu vào | MP4/MOV, đúng một kích thước đầu ra, đúng 24 fps, không có cờ xoay |
| Độ dài video đầu vào | Mỗi clip ít nhất 4 giây, tổng tối đa 30 giây |

Kích thước theo tỷ lệ: 16:9 = 1280x720, 9:16 = 720x1280, 4:3 = 960x720, 3:4 = 720x960, 1:1 = 720x720, 21:9 = 1680x720.

## 7. Xử lý lỗi

| Lỗi | Cách xử lý |
|---|---|
| 400 `content_policy_violation` | Ảnh tham chiếu bị từ chối, đổi ảnh hoặc prompt |
| 400 có `param` | Sửa trường được nêu tên |
| `failed` + `service_overloaded` | Đợi vài phút rồi gửi lại |
| `failed` + `retryable: true` | Có thể gửi lại, nhưng đó là video mới. App phải hỏi trước |
| 429 | Vượt giới hạn, giãn thời gian |

Đã tìm trong trang giá và trang Muse Video: không nêu job `failed` (kể cả bị chặn nội dung sau khi render) có bị tính tiền hay không.

## 8. Thanh toán và miễn phí

- Giá: **0,08 USD/giây** video tạo ra, cộng **0,08 USD/giây** video đầu vào. Ảnh tham chiếu và âm thanh đã gồm trong giá.
- Trả theo mức dùng, không có mức tối thiểu.
- Trả sau: Meta trừ thẻ khi chạm ngưỡng thanh toán hoặc ngày 1 hằng tháng. **Rủi ro phát sinh phí nằm ở đây.**
- **Meta không có trần chi cứng.** Chỉ có email cảnh báo khi chạm mức bạn đặt; phần vượt vẫn phải trả.
- Meta không hoàn tiền.
- Cần thêm thẻ và thông tin tên, địa chỉ để thiết lập thanh toán.
- **Hạn mức miễn phí của API: không tìm thấy.** Trang giá không có từ "free", "credit" hay "trial". Tin "tặng 20 USD" chỉ có ở nguồn bên thứ ba và các nguồn mâu thuẫn nhau.
- Gói thuê bao Muse Code không thay thế được: điều khoản không cho dùng nó ngoài công cụ code.

## 9. Nội dung và khu vực

- **Chặn:** người nổi tiếng hạng A, chính trị gia quốc gia và nhân vật biểu tượng của các hãng phim lớn, kể cả khi chỉ có trong ảnh tham chiếu. Vì vậy nhân vật Marvel của dự án phim gần như chắc chắn bị chặn.
- **Việt Nam:** không nằm trong danh sách vùng bị hạn chế (bản 17/12/2026). Trang trợ giúp nói API có ở "hầu hết" nơi có Meta AI và hỗ trợ thanh toán, nhưng không liệt kê nước nào. Vì vậy **có khả năng dùng được, chưa xác nhận**. Cấm lách kiểm soát vùng.
- Muse Video 2 bị chặn riêng ở Illinois và Texas.
- Người dùng phải từ 18 tuổi.
- Không áp dụng zero data retention: Meta lưu đầu vào và video của job.

## 10. Nguồn

- https://dev.meta.ai/docs/muse-video
- https://dev.meta.ai/docs/pricing-rate-limits
- https://dev.meta.ai/docs/skills/muse-video-2-guide.md
- https://dev.meta.ai/legal/geographic-use-policy
- https://dev.meta.ai/legal/terms-of-service
- https://dev.meta.ai/help/billing/set-up-billing
- https://dev.meta.ai/help/billing/api-bill
- https://dev.meta.ai/help/billing/spend-limit-alert
- https://dev.meta.ai/help/billing/refunds
- https://dev.meta.ai/help/accounts-and-login/supported-countries
- https://research.meta.ai/blog/muse-video2-and-image2

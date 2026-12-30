# ARGOLINK API INTEGRATION

Tài liệu ArgoLink đọc ngày 30/12/2026. Mọi điều dưới đây lấy từ tài liệu chính thức hoặc từ lệnh đọc công khai, trừ chỗ ghi rõ là chưa biết.

## Luồng một video

1. Trang Tạo video gọi `POST /api/argolink/quote`. Studio đọc giá và số dư mới rồi hiện hộp xác nhận.
2. Bạn bấm trả tiền. Studio lưu tác vụ vào database trước khi gửi.
3. Có ảnh hoặc file tham chiếu thì tải lên trước. Bước này không mất tiền.
4. `POST /v1/videos/generations`, với `Idempotency-Key` là mã tác vụ.
5. Hỏi trạng thái mỗi 10 tới 15 giây tới khi `done`, `failed` hoặc `expired`.
6. Tải MP4, giải mã toàn bộ, kiểm tra tiếng, tạo ảnh xem trước, lưu vào `storage/videos`.
7. Đọc số dư, so với số giây bị tính tiền.

## Endpoint được dùng

| Lệnh | Để làm gì | Mất tiền |
|---|---|---|
| `GET /api/catalog/v1/models` | Giá, không cần key | Không |
| `GET /v1/account/balance` | Kiểm tra kết nối, số dư | Không |
| `POST /v1/media/uploads` rồi `PUT` | Gửi ảnh, video, âm thanh tham chiếu | Không |
| `POST /v1/videos/generations` | Tạo video | **Có** |
| `GET /v1/videos/{id}` | Trạng thái | Không |
| `GET /v1/videos/{id}/content` | Tải MP4 | Không |

Chỉ `backend/app/providers/argolink_client.py` gọi được ra ngoài.

## Khả năng

| Mục | Giá trị |
|---|---|
| Độ phân giải | 720p gốc, 24 fps. Không có 1080p, Studio không phóng to |
| Thời lượng | 4 tới 30 giây, số nguyên |
| Tỷ lệ | 21:9, 16:9, 4:3, 1:1, 3:4, 9:16. Khi có ảnh thêm "Theo ảnh" (`adaptive`) |
| Text to Video, Image to Video | Có. Ảnh đầu là `start_image` |
| Reference | Tối đa 20 ảnh, 5 video, 5 âm thanh, tổng 30. Không chỉ dùng âm thanh |
| Âm thanh | Luôn gửi rõ `generate_audio` đúng hoặc sai |

Seed, negative prompt, watermark và ảnh cuối không được gửi. Studio từ chối thay vì bỏ qua trong im lặng.

## Khi mạng lỗi

| Tình huống | Studio làm gì |
|---|---|
| Gửi xong nhưng mất câu trả lời | Gửi lại đúng nội dung, đúng key, đúng `Idempotency-Key`, trong 30 phút. Sau đó dừng và báo bạn xem mục Requests |
| ArgoLink từ chối rõ ràng | Dừng, không gửi lại |
| Hỏi trạng thái bị lỗi | Hỏi lại, không bao giờ tạo tác vụ mới |
| Video `failed` | Dừng. Muốn thử nữa bạn phải xác nhận lại, với mã mới |
| Tải bị đứt hoặc file hỏng | Tải lại tối đa 8 lần, sau đó có nút **Tải lại từ ArgoLink**, không mất thêm tiền |
| Studio bị tắt giữa chừng | Mở lại thì theo dõi tiếp. Tác vụ chưa gửi thì bị huỷ, không tự gửi |

Mốc 30 phút là lựa chọn của Studio: ArgoLink không ghi `Idempotency-Key` cho video được giữ bao lâu.

## Điều ArgoLink không có hoặc không ghi rõ

- Không có lệnh huỷ video đã gửi. Nút **Ngừng theo dõi** chỉ dừng ở phía Studio.
- Lệnh đọc số dư không cho biết key có phải loại chỉ đọc hay không. Điều này chỉ lộ ra khi gửi video, và lúc đó không mất tiền.
- Video được giữ 7 ngày trên ArgoLink.

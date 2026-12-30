# REAL CLOUD VIDEO TEST

**Trạng thái: ĐẠT.** Bạn tự tạo video này từ Studio ngày 30/12/2026, lúc 15:22. Đây là video ArgoLink thật, đúng một yêu cầu trả tiền.

## Cách chạy

1. Trên ArgoLink: tự nạp ví, tạo **Standard Key** với tổng hạn mức 0,05 USD. Để tắt tự nạp tiền.
2. Mở Studio, vào **Cài đặt**. Mục đầu tiên là **ArgoLink, Muse Video 2**.
3. Dán key vào ô **API Key**, bấm **Lưu key**. Không dán key vào chat.
4. Studio tự kiểm tra kết nối. Phải thấy "Đã kết nối (Connected)" và số dư đúng với ví.
5. Bật **Cho phép tạo video trả tiền**. Giữ nguyên **Chế độ thử**.
6. Vào **Tạo video**, chọn **ArgoLink**, viết prompt, bấm **Generate Video**.
7. Hộp xác nhận hiện giá. Với giá ngày 30/12/2026 là 0,03024 USD. Bấm trả tiền thì video mới được gửi.

Đừng tắt Studio khi video đang chạy. Nếu lỡ tắt, mở lại thì Studio theo dõi tiếp.

## Kết quả

| Mục | Giá trị |
|---|---|
| Request ID | `81e9e799-ba75-42e2-a754-9c5323c7dfcc` |
| Trạng thái, thời gian tạo | `done`, 75 giây ở ArgoLink; 91 giây từ lúc gửi tới lúc lưu xong |
| MP4 đã tải | 6.823.003 byte, tải một lần, giải mã đủ 96 khung hình, H.264, 24 fps |
| Độ phân giải | 1280×720 |
| Đường tiếng | AAC, 48 kHz, 2 kênh, 4 giây, đỉnh +2,4 dB. Người dùng cần tự nghe để đánh giá |
| Tiền thật trừ, số dư, số đang giữ | 0,03024 USD; còn 4,96976 USD; đang giữ 0 |

Các mục này cũng hiện trên trang chi tiết của video.

## Phần đã kiểm tra với ArgoLink thật, không mất tiền

- Đọc bảng giá công khai qua đúng đường mạng của Studio: 0,00756 USD mỗi giây, bản `3da08579d366bc7f`, 4 giây là 0,03024 USD.
- Gửi một key bịa tới lệnh đọc số dư: ArgoLink trả 401 `INVALID_API_KEY`, Studio hiểu đúng là Authentication failed.

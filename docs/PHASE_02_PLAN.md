# PHASE 02 PLAN — Chờ phê duyệt

Trạng thái: **đề xuất, chưa triển khai**. Các thư mục hiện đang trống, trừ `docs/`.

## Mục tiêu

App chạy trên `http://127.0.0.1`, đi hết luồng tạo → chờ → xem → lưu video bằng **provider giả lập**, chi phí 0 đồng.

## Kiến trúc

| Phần | Chọn | Lý do |
|---|---|---|
| Backend | Python 3.12 + FastAPI, venv riêng trong dự án | Python có sẵn, không cần Docker |
| Frontend | HTML/CSS/JS tĩnh | Không phải cài Node |
| Dữ liệu | SQLite | Có sẵn trong Python |
| Xử lý video | PyAV | Thay FFmpeg |
| Key | Biến môi trường | Không nằm trong mã nguồn |

```
MUSE_AI_PERSONAL_STUDIO/
  frontend/   giao diện tĩnh
  backend/    app, providers/, bộ chặn chi phí, hàng đợi
  storage/    video, ảnh tham chiếu, SQLite
  docs/       báo cáo
  tests/      kiểm thử, không gọi mạng
```

## Lớp provider

Mỗi provider có 4 hàm: `estimate_cost`, `create`, `get_status`, `download`.

| Provider | Phase 02 |
|---|---|
| `mock` | Làm, mặc định |
| `meta` | Viết và kiểm thử bằng response giả theo tài liệu, khoá sẵn |
| `fal` | Để Phase 03 |
| `local_wan` | Để Phase 03 |

## Các bước

1. Tạo venv, cài FastAPI, Uvicorn, HTTPX, PyAV, pytest.
2. Schema request, kiểm tra 4–30 giây, 6 tỷ lệ, 20 ảnh.
3. Provider `mock` trả MP4 mẫu tự tạo.
4. Hàng đợi, lưu `video_id`, tiếp tục sau khi khởi động lại.
5. Bộ chặn chi phí: tắt sẵn, trần ngày/tháng, xác nhận từng lần.
6. Giao diện: prompt, ảnh, tỷ lệ, thời lượng, giá dự kiến, thư viện.
7. Kiểm thử, gồm một bài chứng minh không có request nào ra ngoài.

## Điều kiện hoàn thành

- Tạo và xem được video giả lập từ giao diện.
- Tắt app giữa chừng rồi mở lại không tạo trùng job.
- Chế độ trả tiền từ chối chạy khi chưa bật hoặc vượt trần.
- Không có key trong mã nguồn, log hay SQLite.

## Cần bạn quyết định

1. Duyệt Phase 02 theo kiến trúc này?
2. Cho phép cài 5 gói Python ở bước 1 vào venv riêng trên ổ D:? Trình quản lý gói vẫn có thể ghi cache lên ổ C: nếu không đổi; kế hoạch là đặt cache trên D:.
3. Phase 03 ưu tiên Wan local (miễn phí) hay fal/Meta (trả tiền)?

## Ngoài phạm vi

Không tích hợp muse2api, không dùng cookie, không xoay tài khoản, không gọi API trả tiền.

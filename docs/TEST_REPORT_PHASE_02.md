# TEST REPORT — Phase 02

Ngày: 30/12/2026. Kết quả tự động: **57 đạt, 0 lỗi** (khoảng 11 giây).

## Theo yêu cầu

| Yêu cầu | Cách kiểm tra | Kết quả |
|---|---|---|
| Khởi động ứng dụng | Tự động, và chạy thật bằng `START_STUDIO.bat` | Đạt |
| Tạo tác vụ Demo | Tự động và trên trình duyệt | Đạt |
| Hiển thị tiến trình | Waiting → Processing → Completed, phần trăm tăng dần | Đạt |
| Mô phỏng thất bại | Hiện Failed kèm lý do | Đạt |
| Lưu lịch sử | Đọc lại trực tiếp từ SQLite | Đạt |
| Phát video mẫu | Trình duyệt phát 1280x720, đủ 5 giây, tua được | Đạt |
| Tắt mở không mất dữ liệu | Tự động, và tắt đột ngột tiến trình khi tác vụ đang chạy | Đạt, tác vụ chạy tiếp tới Completed |
| Không có request API thật | Xem dưới | Đạt |

## Không có request ra ngoài

- Bật API thật hoặc chọn Meta, fal, OpenRouter đều trả về 423 (bị khoá).
- Sửa thẳng SQLite để chọn Meta: vẫn bị từ chối, không tạo tác vụ.
- Thử nối tới `1.1.1.1` và `api.meta.ai` bằng 4 cách: bị chặn cả 4.
- Tiến trình Studio đang chạy có 0 kết nối tới máy khác tại lúc đo.
- Trang web chỉ tải tài nguyên từ `127.0.0.1:8765`.

## Kiểm tra trên trình duyệt

- 5 trang hiển thị đúng ở 1440x900; không tràn ngang ở 375x812.
- Khung xem trước đúng cả 5 tỷ lệ.
- Tải 2 ảnh, tạo Image to Video thành công. Thiếu ảnh thì báo lỗi.
- Prompt chứa HTML chỉ hiện như chữ.
- Nhấp file BAT lần hai không mở bản thứ hai.

## Lỗi đã tìm và sửa

- Hiệu ứng chuyển khung làm tỷ lệ sai trong chốc lát. Đã bỏ hiệu ứng và đo lại.

## Chưa kiểm tra

- Bước tự mở trình duyệt mặc định của file BAT: đã tắt khi kiểm thử.
- Kéo thả ảnh bằng chuột; nút chọn file đã được thử bằng script.
- Trình duyệt khác ngoài Chromium.
- Thư viện rất lớn. Giao diện hiện tối đa 500 tác vụ mới nhất.
- Mọi API thật.

## Cảnh báo

pytest báo Starlette sẽ thay `httpx` bằng `httpx2` cho công cụ kiểm thử. Không ảnh hưởng ứng dụng; phiên bản đã được ghim trong `requirements.txt`.

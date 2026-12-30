# ENVIRONMENT REPORT — Phase 01

Ngày kiểm tra: 30/12/2026. Chỉ đọc thông tin máy, không cài và không sửa gì.

## Kết quả

| Hạng mục | Kết quả | Trạng thái |
|---|---|---|
| Windows | Windows 11 Home Single Language, 10.0.26300, 64-bit | Đạt |
| CPU | Intel Core i7-13650HX | Đạt |
| RAM | 15,7 GB (trống 5 GB lúc đo) | Đủ cho app gọi API; chật khi chạy model local |
| GPU | NVIDIA RTX 4060 Laptop, 8 GB VRAM, driver 616.87 | Đủ cho model local nhỏ |
| Ổ C: | Trống 44,3 GB | Nên tránh cài thêm vào đây |
| Ổ D: | Trống 237,8 GB | Đạt, dự án đặt ở đây |
| Python | 3.12.16 (`D:\venv\dev`), 3.12.7 (bản cài gốc) | Đạt |
| uv | 0.13.13 (`D:\tools\uv.exe`) | Đạt |
| Git | 2.56.1 | Đạt |
| Node.js | **Không tìm thấy** | Thiếu |
| npm / pnpm | **Không tìm thấy** | Thiếu |
| FFmpeg / ffprobe | **Không tìm thấy** | Thiếu, có PyAV 19.1.0 thay thế |
| Docker | **Không tìm thấy** | Thiếu |
| WSL | **Chưa cài** | Thiếu |
| Biến `MODEL_API_KEY` | Chưa đặt | Đúng với Phase 01 |

"Không tìm thấy" nghĩa là không có trong PATH. Riêng FFmpeg đã tìm thêm ở `D:\Apps`, `D:\venv`, thư mục WinGet và Programs.

## Đã có sẵn cho phương án local

- ComfyUI tại `D:\AICR\ComfyUI_repo`, venv riêng dùng Python 3.12.16.
- Model Wan 2.2 TI2V 5B (9,31 GB), text encoder (6,27 GB), VAE (1,31 GB).

## Ảnh hưởng tới thiết kế

1. **App gọi API chính thức không cần cài Node, Docker hay FFmpeg.** Backend Python và frontend HTML/JS tĩnh là đủ.
2. PyAV có codec H.264 và AAC, dùng được để đọc, chuẩn hoá 24 fps và ghép MP4.
3. moonreel cần Node 20.9+, pnpm 9, Docker và FFmpeg. Máy đang thiếu cả bốn.

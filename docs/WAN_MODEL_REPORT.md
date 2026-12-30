# WAN MODEL REPORT

## Model đang dùng

**Wan 2.2 TI2V 5B**, một model làm cả Text to Video lẫn Image to Video. Đây không phải bản 14B. Có sẵn trên máy từ trước, Studio không tải gì.

| File trong `D:\AICR\ComfyUI_repo\models\` | Dung lượng | Vai trò |
|---|---|---|
| `diffusion_models\wan2.2_ti2v_5B_fp16.safetensors` | 9,31 GB | Tạo hình. 30 khối, 825 tensor |
| `text_encoders\umt5_xxl_fp8_e4m3fn_scaled.safetensors` | 6,27 GB | Đọc prompt |
| `vae\wan2.2_vae.safetensors` | 1,31 GB | Đọc ảnh và dựng khung hình |

Nhận dạng dựa trên cấu trúc bên trong file, không chỉ tên. Tôi không so mã băm với bản phát hành gốc.

## Cấu hình thật

| Thông số | Giá trị |
|---|---|
| Kiểu số | fp16 trên đĩa, chuyển ma trận trọng số sang **fp8** khi nạp để vừa 8 GB |
| Bộ lấy mẫu | uni_pc, lịch simple, shift 8, CFG 5 |
| Số bước | 30 (chuẩn) hoặc 15 (nháp nhanh) |
| Khung hình | 24 fps; 73 khung cho 3 giây, 121 khung cho 5 giây |
| Seed | Ngẫu nhiên mỗi lần, lưu trong lịch sử |
| Negative prompt | Cố định, tiếng Anh, trong `worker.py` |
| MP4 | H.264, yuv420p, CRF 17 |

| Tỷ lệ | Kích thước |
|---|---|
| 16:9 | 1024×576 |
| 9:16 | 576×1024 |
| 1:1 | 768×768 |
| 4:3 | 896×672 |
| 3:4 | 672×896 |

Đây là kích thước tôi chọn cho 8 GB VRAM: đúng tỷ lệ và chia hết cho 32. Thấp hơn mức 720p mà model nhắm tới, nên hình có thể kém chi tiết hơn.

fp8 có thể làm hình khác nhẹ so với fp16. Tôi chưa so trực tiếp hai bản.

## Hỗ trợ và không hỗ trợ

| Tính năng | |
|---|---|
| Text to Video, Image to Video | Có |
| Ảnh tham chiếu | 1 ảnh, làm khung mở đầu |
| Nhiều ảnh nhân vật | **Không**. Studio từ chối và nói rõ |
| 8, 10, 15 giây | **Không**. Studio từ chối và nói rõ |
| Âm thanh, lời thoại | **Không** |

## Môi trường

ComfyUI 0.49.0, Python 3.12.16, PyTorch 2.7.1 + CUDA 12.8, driver NVIDIA 616.87. Studio dùng thư viện của ComfyUI trực tiếp và không mở máy chủ ComfyUI. Nếu bạn cập nhật ComfyUI, hãy chạy lại `backend\tools\check_wan_failures.py` và tạo thử một video.

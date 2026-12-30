# PHASE 03 REPORT: Wan 2.2 Local

Ngày 30/12/2026. **Kết quả: Studio tạo được video AI thật trên máy này, chi phí 0₫.** Dừng tại đây, chờ phê duyệt.

## Kết quả thật

| | Text to Video | Image to Video | Text to Video, khung dọc |
|---|---|---|---|
| Độ phân giải | 1024×576 | 1024×576 | 576×1024 |
| Thời lượng | 3,04 giây, 73 khung | 5,04 giây, 121 khung | 3,04 giây, 73 khung |
| Số bước | 15 (nháp nhanh) | 30 (chuẩn) | 15 (nháp nhanh) |
| Thời gian tạo | 4 phút 11 giây | 13 phút 21 giây | 4 phút 17 giây |
| VRAM đỉnh, cả GPU | 7,50 GB | 7,55 GB | 7,51 GB |
| Âm thanh | không | không | không |
| Nơi lưu | Thư viện của bạn | Thư viện của bạn | kho thử, không giữ lại |

Cả ba file đã được giải mã hết từng khung bằng công cụ độc lập và xem hình: nội dung khớp prompt, I2V giữ đúng ảnh gốc ở khung đầu.

- Model: **Wan 2.2 TI2V 5B**, chi tiết ở [WAN_MODEL_REPORT.md](WAN_MODEL_REPORT.md)
- Tốc độ và bộ nhớ: [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md)
- Kiểm thử: [TEST_REPORT.md](TEST_REPORT.md)

## Đã làm

- `WanLocalProvider`: T2V, I2V, 5 tỷ lệ khung, 3 hoặc 5 giây, tiến trình thật theo từng bước, huỷ, báo lỗi.
- Giao diện giữ nguyên bố cục Phase 02. Thêm: mục **Tạo bằng** (Demo hoặc Wan), **Chất lượng**, nút **Huỷ tạo video**, dòng thông tin model và thời gian tạo.
- Mỗi lúc chỉ một video Wan chạy, phần còn lại xếp hàng. Mỗi video là một tiến trình riêng nên VRAM được trả lại hết khi xong.
- MockProvider giữ nguyên cách hoạt động.
- `studio.db` được nâng cấp để lưu thông tin model. Bản cũ được sao lưu ở `storage/studio.phase02.bak.db`.

Không tải model, không cài thêm gói, không gọi API ngoài, không sửa ComfyUI. Tài liệu Phase 01 không đổi (đã so mã băm).

## Lỗi quan trọng đã gặp và sửa

1. **Video đúng định dạng nhưng sai nội dung.** Bản 5 giây đầu tiên là MP4 hợp lệ nhưng vẽ một người đàn ông thay vì ngọn hải đăng: text encoder bị nạp thiếu hệ số tỷ lệ. Đã sửa, và vector prompt nay trùng hoàn toàn với hàm nạp chính thức của ComfyUI.
2. **I2V 5 giây chậm gấp 7 lần.** VAE nằm lại trên GPU làm tràn VRAM. Đã sửa: từ khoảng 170 xuống 23 giây mỗi bước.
3. **PyTorch sập khi nạp file model lớn thứ hai.** Đã thay bằng cách đọc file thường.

## Giới hạn cần biết

- Không có âm thanh. Tối đa khoảng 5 giây mỗi video. 8, 10, 15 giây chỉ có ở Demo.
- I2V dùng **một** ảnh làm khung mở đầu, không nhận nhiều ảnh nhân vật như Muse. Ảnh lệch tỷ lệ bị cắt giữa.
- Chuyển động khá nhẹ: ở mẫu I2V, máy quay gần như không tiến lên dù prompt có yêu cầu.
- Khuôn mặt, bàn tay và chữ là điểm yếu thường gặp của model cỡ này; tôi chưa thử riêng.
- Đóng cửa sổ Studio khi đang tạo thì video đó mất, phải tạo lại.

## Chưa kiểm tra

- Tỷ lệ 1:1, 4:3, 3:4 trên GPU thật (chỉ kiểm tra kích thước bằng test tự động).
- Prompt tiếng Việt: chưa so chất lượng. Các mẫu trên dùng tiếng Anh.
- Tạo nhiều video liên tục trong nhiều giờ.

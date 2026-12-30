# PHASE 04 REPORT: hiệu năng và ổn định

Ngày 30/12/2026. **Kết quả: hàng đợi chạy ổn định 6 video thật liên tiếp và VRAM không tăng dần. Nhưng ở cùng chất lượng, video dài gần như không nhanh hơn.**

## Kết quả đo

| | Phase 03 | Bây giờ |
|---|---|---|
| T2V 3 giây, 15 bước, trong hàng đợi | 285,5 giây | 247,4 giây (−13%) |
| I2V 5 giây, 30 bước, cùng chất lượng | 801 giây | 796 giây |
| I2V 5 giây, 30 bước, Tăng tốc | 801 giây | 446 giây (−44%), chi tiết nhỏ có thể nhoè |
| VRAM đỉnh, cả GPU | 7,50 tới 7,55 GB | 6,92 tới 7,55 GB |

Chi tiết: [PERFORMANCE_BENCHMARK.md](PERFORMANCE_BENCHMARK.md), [GPU_STABILITY_REPORT.md](GPU_STABILITY_REPORT.md).

## Vì sao I2V từng chậm hơn

Vì bài đo cũ dùng video dài hơn (5 so với 3 giây) và gấp đôi số bước. Cùng thời lượng, hai chế độ chỉ chênh 2 tới 3%.

## Đã làm

- **Worker dùng lại:** một tiến trình tạo nhiều video, tự tắt sau 15 giây rảnh. Đọc prompt của cả loạt một lần và nhớ lại.
- **Vòng đời VRAM:** theo dõi riêng allocated, reserved và cả GPU; kiểm tra trước mỗi video; dọn khi đổi giai đoạn; tự tắt nếu không trả hết bộ nhớ.
- **Hàng đợi:** thêm nhiều, tạm dừng, tiếp tục, huỷ, chạy lại, trạng thái Cancelled riêng.
- **Provider Manager:** các cổng kiểm soát cho API trả phí, tất cả vẫn khoá. Xem [API_PROVIDER_ARCHITECTURE.md](API_PROVIDER_ARCHITECTURE.md).
- **Chế độ Tăng tốc:** lựa chọn riêng, có ghi rõ hình thay đổi. Chất lượng mặc định không đổi, giống bản cũ từng điểm ảnh.

## Còn tồn tại

- Tự thử lại khi hết VRAM chưa lần nào thành công trên GPU thật. Lỗi vẫn được báo rõ và không treo.
- RAM trống có lúc xuống 0,5 GB khi đọc prompt.
- Tăng tốc mới so trên hai cảnh.
- Chưa thử chạy nhiều giờ liền.

Không đổi model, không tải model, không cài thêm gói. Mã nguồn trước khi sửa nằm ở `backups/phase03_source`.

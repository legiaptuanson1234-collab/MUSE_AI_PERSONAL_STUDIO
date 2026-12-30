# TEST REPORT: Phase 03

Ngày 30/12/2026. Báo cáo Phase 02 được giữ ở [TEST_REPORT_PHASE_02.md](TEST_REPORT_PHASE_02.md).

## 10 mục được yêu cầu

| # | Mục | Kết quả | Cách kiểm tra |
|---|---|---|---|
| 1 | Text to Video | Đạt | GPU thật, 2 video: 16:9 và 9:16. Đã xem hình |
| 2 | Image to Video | Đạt | GPU thật, 5 giây. Khung đầu khớp ảnh gốc |
| 3 | Lưu MP4 | Đạt | Giải mã đủ 73 và 121 khung bằng công cụ độc lập |
| 4 | Phát MP4 | Đạt | Phát trong Studio trên trình duyệt, không lỗi |
| 5 | Lưu lịch sử | Đạt | Prompt, model, kích thước, seed, thời gian tạo |
| 6 | Mở lại Studio | Đạt | Lịch sử và video còn nguyên |
| 7 | Lỗi GPU | Đạt | Giấu GPU khỏi worker thật: báo "không thấy GPU" |
| 8 | Thiếu VRAM | Đạt | Worker thật: chặn trước khi chạy, và báo hết VRAM giữa chừng khi bị giới hạn 40% |
| 9 | Không gọi API ngoài | Đạt | Theo dõi 45 giây lúc nạp model: 0 kết nối ra ngoài. Mã không có HTTP client, `netguard` bật ở cả hai tiến trình |
| 10 | Demo không hỏng | Đạt | Demo hoàn thành trong lúc Wan đang chạy; toàn bộ kiểm thử Phase 02 vẫn đạt |

## Kiểm thử tự động

**75 đạt, 0 lỗi, khoảng 20 giây.** 57 bài của Phase 02 và 18 bài mới cho Wan, dùng worker giả lập nên không cần GPU.

Hai bài cũ được sửa có chủ ý: số phase từ 02 thành 03, và danh sách provider bị khoá không còn gồm Wan. Bài cấm HTTP client nay quét thêm mã worker.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --basetemp=.venv/pytest_tmp
```

## Kiểm thử lỗi trên GPU thật

6/6 đạt, khoảng 2 phút: thiếu VRAM, thiếu RAM, không thấy GPU, hết VRAM giữa chừng, theo dõi tiếp khi mở lại Studio, huỷ và trả VRAM.

```powershell
.\.venv\Scripts\python.exe -X utf8 backend\tools\check_wan_failures.py
```

Mục "mở lại Studio" thử ở mức provider với Wan thật đang chạy, không phải tắt hẳn cả ứng dụng giữa chừng.

## Các lần chạy không đạt

- Video 5 giây đầu tiên sai nội dung do lỗi nạp text encoder. Không nằm trong thư viện, không tính là thành công.
- Lần I2V đầu tiên bị tràn VRAM; tôi đã huỷ ở bước 6 trên 30. Mục đó còn trong Lịch sử với trạng thái Failed.
- Lịch sử còn một mục T2V 3 giây tạo lúc 02:30:51 rồi bị huỷ. Mục này được tạo trên trang, không phải do bài kiểm tra.

## Chưa kiểm tra

Tỷ lệ 1:1, 4:3, 3:4 trên GPU; chất lượng với prompt tiếng Việt; chạy liên tục nhiều giờ; rút sạc hoặc máy ngủ khi đang tạo.

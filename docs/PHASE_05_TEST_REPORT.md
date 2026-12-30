# Phase 05: kiểm thử

Ngày 30/12/2026. "Trình duyệt" là bấm thật trên giao diện, chạy với bản sao dữ liệu. "GPU thật" là Wan tạo video thật. "Tự động" là pytest, trong đó Wan được thay bằng worker giả nên **chỉ chứng minh phần Studio, không chứng minh model**.

## Theo danh sách yêu cầu

| Mục | Kết quả | Cách thử |
|---|---|---|
| START_STUDIO.bat | Đạt | Chạy file BAT với dữ liệu thật của bạn. Database tự nâng cấp, có bản sao lưu |
| Tổng quan | Đạt | Trình duyệt, với dữ liệu thật và với kho trống |
| Tạo T2V | Đạt | Demo trên trình duyệt; Wan trên GPU thật (3 video) |
| Tạo I2V | Đạt | Demo trên trình duyệt, ảnh kéo thả; Wan trên GPU thật (3 video) |
| Demo Provider | Đạt | Trình duyệt: thành công, thất bại, chạy lại |
| Wan 2.2 Local | Đạt | GPU thật, xem bảng ở [PERFORMANCE_BENCHMARK.md](PERFORMANCE_BENCHMARK.md) |
| Hàng đợi | Đạt | Trình duyệt: thêm 3, tạm dừng, sửa, bỏ, tiếp tục, chạy lại. GPU thật: 6 video liên tiếp |
| Thư viện | Đạt | Trình duyệt: phát, dừng, chọn 2, xoá, xem thùng rác, khôi phục 1 |
| Tải MP4 | Đạt | File tải về giống hệt file gốc (cùng mã băm) với video Wan thật |
| Phát video | Đạt | Thời gian phát tăng thật trong trình duyệt |
| Lịch sử prompt | Đạt | Trình duyệt |
| Cài đặt | Đạt | Đổi tên và giao diện sáng, tải lại trang vẫn giữ |
| Ngân sách | Đạt | Đặt 0,10 USD và áp dụng cho Demo: hiện cảnh báo, và tạo video bị từ chối |
| Mở lại Studio | Đạt | Tắt đột ngột rồi mở lại: 2 video của bạn và 6 video đo còn nguyên. Tác vụ đang chạy dở: tự động |
| Lỗi GPU, thiếu VRAM | Đạt | Worker thật, xem [GPU_STABILITY_REPORT.md](GPU_STABILITY_REPORT.md) |
| Refresh trình duyệt | Đạt | Giữ video đang xem, prompt, ảnh, tỷ lệ. Đã thử cả khi Wan thật đang chạy: tiến trình hiện tiếp đúng bước |
| Trạng thái trống | Đạt | 7 trang với kho trống |
| Responsive | Đạt | 1440, 1100 và 800 px: 8 trang không tràn ngang |

## Kiểm thử tự động

**114 bài đạt, 0 lỗi.** Trong đó 20 bài mới cho Phase 05. Không bài cũ nào bị xoá.

Bài cũ bị sửa: chỉ số phase từ "04" thành "05" trong `test_studio.py`.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --basetemp=.venv/pytest_tmp
```

## Lỗi tìm thấy khi thử và đã sửa

1. **Wan treo khi khởi động, nghiêm trọng.** Worker mới của Phase 04 nhận việc qua đường ống; luồng đọc đường ống làm Windows chặn việc nạp thư viện numpy, nên Wan đứng mãi ở bước đầu. Bộ test với worker giả không thấy được. Đã sửa, và có bài test riêng: bài này trượt với bản cũ và đạt với bản mới.
2. Trang Tổng quan và Cài đặt không mở được vì thiếu dấu ngoặc trong mã.
3. Có thể chọn ArgoLink làm giá tham chiếu dù chưa có giá. Nay bị từ chối.
4. Nâng cấp từ database Phase 02 báo trùng bảng. Đã sửa.
5. Video đang chạy bị che khỏi mục Gần đây khi có nhiều video thêm sau. Nay luôn đứng đầu.
6. Mục đang chọn trên thanh bên không thấy rõ ở giao diện sáng.

## Chưa thử được

- Hộp xác nhận trả phí trên giao diện, vì không có provider trả phí nào mở. Backend đã có bài test.
- Trình duyệt khác ngoài trình duyệt trong ứng dụng (nhân Chromium).
- Nút Mở thư mục video: chưa bấm, để không mở cửa sổ trên máy bạn.
- Tự dọn thùng rác theo ngày: chỉ thử tự động.

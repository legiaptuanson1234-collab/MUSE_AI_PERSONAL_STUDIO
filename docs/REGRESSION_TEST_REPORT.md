# REGRESSION TEST REPORT

## Phase 06

Ngày 30/12/2026, sau khi thêm ArgoLink.

### Tự động: 355 bài đạt

| File | Số bài | Dùng gì |
|---|---|---|
| `test_studio.py` | 57 | Demo |
| `test_wan.py` | 19 | Worker Wan giả |
| `test_queue.py` | 19 | Demo và worker giả |
| `test_library.py` | 19 | Demo |
| `test_argolink.py`, mới | 85 | **Máy chủ ArgoLink giả** trên máy này |

Các bài này không chứng minh ArgoLink thật tạo được video.

Thêm `test_content_rules.py`, 71 bài, cho bộ lọc nội dung. Một bài trong `test_argolink.py` đổi theo tên nút mới "Tải lại video".

Thêm `test_accounts.py`, 41 bài, cho đăng nhập, phân quyền, ví, hàng chờ và báo lỗi. Tất cả dùng máy chủ giả.

Thêm `test_topup_qr.py` cho mã QR nạp tiền. `test_new_studio_follows_worker_that_survived` có thể rớt khi máy tải nặng vì chờ cố định 0,3 giây; chạy riêng thì đạt.

### Kiểm tra thật

| Chức năng | Kết quả |
|---|---|
| Wan T2V trên GPU | Đạt. 3 giây, 1024×576, 73 khung hình, 30 bước, 7 phút 33 giây khi máy chạy cùng lúc các bài kiểm thử. Đã xem hình |
| Demo qua Studio | Đạt |
| `START_STUDIO.bat` với kho thật | Đạt. Database lên phiên bản 5, có bản sao lưu |
| Video và tác vụ cũ | Đạt. 2 video cùng mã SHA-256 như trước, đủ 4 tác vụ |
| Mọi trang, tải lại trang, mở lại Studio | Đạt, trên trình duyệt với kho thử riêng |
| Giá ArgoLink trực tiếp | Đạt, lệnh công khai không cần key |
| Tạo video ArgoLink thật | Đạt, một video 4 giây do người dùng tạo. Xem [REAL_CLOUD_VIDEO_TEST.md](REAL_CLOUD_VIDEO_TEST.md) |

### Bài cũ có thay đổi

Cả hai đều trong `test_studio.py`:

- Số phase từ 05 thành 06.
- Bài cấm backend gọi HTTP nay chừa đúng một file, `argolink_client.py`, vì Phase 06 cần kết nối thật. Mọi file khác vẫn bị cấm, và danh sách kiểm tra thêm `media_worker`.

Không bài nào bị xoá.

---

## Phase 04

Ngày 30/12/2026. Kiểm tra các chức năng Phase 02 và 03 sau khi đổi worker, hàng đợi và Provider Manager. Giao diện sau đó được làm lại ở Phase 05 và kiểm thử lại, xem [PHASE_05_TEST_REPORT.md](PHASE_05_TEST_REPORT.md).

| Chức năng | Kết quả | Cách kiểm tra |
|---|---|---|
| Demo | Đạt | Trình duyệt và tự động |
| Wan T2V | Đạt | GPU thật. So với worker Phase 03, cùng seed: 73/73 khung giống từng điểm ảnh |
| Wan I2V | Đạt | GPU thật. So với video I2V Phase 03 trong thư viện, cùng seed: 121/121 khung giống từng điểm ảnh |
| Tải ảnh lên | Đạt | Trình duyệt và tự động |
| Lưu MP4 | Đạt | Worker đọc lại và đếm đủ khung trước khi báo xong |
| Thư viện, lịch sử | Đạt | Trình duyệt, với database thật đã nâng cấp |
| Thống kê chi phí, ngân sách | Đạt | Trình duyệt và tự động |
| Mở lại Studio | Đạt | Tự động: tác vụ dở được theo dõi tiếp hoặc thành Failed, không bao giờ thành Completed |
| Lỗi GPU, VRAM, RAM | Đạt | Worker thật, xem [GPU_STABILITY_REPORT.md](GPU_STABILITY_REPORT.md) |

### Kiểm thử tự động

| File | Số bài | Nội dung |
|---|---|---|
| `test_studio.py` | 57 | Phase 02: Demo, ngân sách, khoá API, bảo vệ |
| `test_wan.py` | 19 | Phase 03: Wan với worker giả. Thêm 1 bài cho lỗi treo |
| `test_queue.py` | 19 | Phase 04: hàng đợi, Provider Manager, chi phí |
| `test_library.py` | 19 | Phase 05 |

Tất cả đều đạt.

### Bài cũ có thay đổi

- Hai bài trong `test_wan.py` chờ tác vụ bị huỷ có trạng thái `failed`. Nay là `cancelled`, vì yêu cầu Phase 04 tách riêng trạng thái này.
- Số phase trong `test_studio.py`.

Không bài nào bị xoá hay nới lỏng.

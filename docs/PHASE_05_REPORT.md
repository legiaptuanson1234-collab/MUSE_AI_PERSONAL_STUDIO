# PHASE 05 REPORT: ứng dụng web hoàn chỉnh

Ngày 30/12/2026. **Kết quả: giao diện mới đủ 8 trang và trang chi tiết, chạy trên dữ liệu thật của bạn. Wan và Demo vẫn hoạt động.** Dừng tại đây, chờ phê duyệt.

## Đã sửa

- Wan treo lúc khởi động khi chạy qua Studio (lỗi nặng của worker Phase 04).
- Các lỗi khác tìm thấy khi thử: xem [PHASE_05_TEST_REPORT.md](PHASE_05_TEST_REPORT.md).

## Đã thêm

- Trang Tổng quan, Thư viện, Lịch sử, Prompt, Chi phí, Cài đặt; làm lại trang Tạo video và Hàng đợi; trang chi tiết từng video.
- Tiến trình theo bước thật của Wan. Studio không tự tạo phần trăm giả.
- Thùng rác: xoá video thì chuyển vào thùng rác, khôi phục được.
- Negative prompt, seed, sửa tác vụ đang chờ, tạo lại từ cấu hình cũ.
- Giao diện tối và sáng.
- Database phiên bản 4, có sao lưu tự động trước khi nâng cấp (`storage/studio.phase04.bak.db`).
- Chỗ dành sẵn cho ArgoLink: chỉ có tên, ghi Not configured, không có mã kết nối.

Từng tính năng: [PHASE_05_FEATURE_STATUS.md](PHASE_05_FEATURE_STATUS.md).

## File thay đổi

| Nơi | File |
|---|---|
| Backend, sửa | `config.py`, `db.py`, `main.py`, `service.py`, `run_studio.py`, `providers/` (`base`, `manager`, `mock`, `registry`, `wan_local`), `wan_worker/worker.py` |
| Backend, mới | `system.py`, `templates.py`, `tools/check_wan_memory.py`, `tools/queue_benchmark.py` |
| Frontend, sửa | `index.html`, `app.js`, `styles.css` |
| Frontend, mới | `ui`, `theme`, `dashboard`, `create`, `queue`, `library`, `video`, `prompts`, `costs`, `settings` (đều là `.js`) |
| Kiểm thử | `test_library.py` mới; `test_wan.py` thêm 1 bài; `test_studio.py` đổi số phase |

Mã nguồn trước Phase 05 nằm ở `backups/phase04_source`. Công nghệ giữ nguyên: FastAPI, SQLite, JavaScript thuần.

## Đã kiểm thử thật

- **GPU thật:** 6 video Wan liên tiếp, đã xem hình từng video. Thử thiếu VRAM, thiếu RAM, không GPU, huỷ, theo dõi lại.
- **Trình duyệt:** mọi trang, phát, tải, refresh khi Wan đang chạy, mở lại Studio.
- **Tự động:** 114 bài đạt. Các bài này dùng Wan giả, nên không tính là bằng chứng cho model.

## Còn tồn tại và chưa làm

- Không có âm thanh và không phóng to video: model này không hỗ trợ.
- Chỉ có tiếng Việt. Chưa kéo thả đổi thứ tự hàng đợi. Chưa đổi thư mục video trong giao diện.
- Hộp xác nhận trả phí chưa thử được trên giao diện.
- Các tồn tại về GPU: xem [PHASE_04_REPORT.md](PHASE_04_REPORT.md).

## Không làm, đúng yêu cầu

ArgoLink, API trả phí, nạp tiền, tài khoản nhà cung cấp, tải model, Phase 06.

# Muse AI Personal Studio

Ứng dụng cá nhân để tạo và quản lý video AI trên máy Windows.

**Hiện tại là Phase 06.** Studio có ba cách tạo. Hai cách đầu chạy trên máy này, chi phí 0₫:

- **Wan 2.2 Local**: tạo video AI thật trên GPU. 3 hoặc 5 giây, không có âm thanh, mất vài phút tới hơn 10 phút mỗi video.
- **Demo (Mock)**: đã ẩn khỏi giao diện, chỉ còn bên trong để chạy kiểm thử.
- **Muse Video 2** (qua ArgoLink): tạo trên mạng, 720p, 4 tới 30 giây, có tiếng. **Mất tiền thật** từ ví ArgoLink của bạn, và tắt cho tới khi bạn nhập key và tự bật. Xem [cách thử video đầu tiên](docs/REAL_CLOUD_VIDEO_TEST.md).

Chọn ở mục **Tạo bằng** trong trang Tạo video. Meta, fal.ai và OpenRouter vẫn bị khoá.

## Mở Studio

Nhấp đúp `START_STUDIO.bat`. Trình duyệt mở `http://127.0.0.1:8765/`. Đóng cửa sổ dòng lệnh để tắt.

Nhấp lần hai khi Studio đang chạy thì chỉ mở lại trang.

## Các trang

| Trang | Dùng để |
|---|---|
| Tổng quan | Số liệu và biểu đồ từ các tác vụ thật, GPU, hoạt động gần đây |
| Tạo video | Prompt, ảnh, tỷ lệ, thời lượng, chất lượng, seed, negative prompt; xem tiến trình và video |
| Hàng đợi | Tạm dừng, tiếp tục, sửa, huỷ, chạy lại; bảng VRAM |
| Thư viện | Xem, phát, tải MP4, tìm, lọc, xoá vào thùng rác và khôi phục |
| Lịch sử | Mọi tác vụ, kể cả thất bại và đã huỷ |
| Prompt | Prompt đã lưu và 8 mẫu theo thể loại |
| Việc cần xử lý | Khách nạp tiền, video lỗi kèm lý do, khách báo lỗi |
| Khách hàng | Ví, video, khoá, cấp lại mật khẩu |
| Video mẫu | Gắn video cho từng loại và video hướng dẫn |
| Giá và nhận tiền | Giá bán, tài khoản ngân hàng, quy định, sao lưu |
| Hướng dẫn | Năm bước cho người mới và những gì không được tạo |
| Chi phí | Tiền thật, ước tính, giá niêm yết, giới hạn ngân sách |
| Cài đặt | Tên, giao diện tối hoặc sáng, mặc định, GPU, lưu trữ, API Key và số dư ArgoLink |

## Dữ liệu của bạn

Tất cả nằm trong `storage/`:

- `studio.db`: lịch sử và cài đặt
- `videos/`: file MP4
- `trash/`: video bạn đã xoá, còn khôi phục được
- `logs/`: nhật ký lỗi
- `wan_prompts/`: kết quả đọc prompt, giữ lại để lần sau khỏi đọc lại. Xoá cũng không sao
- `thumbs/`: ảnh xem trước của video ArgoLink
- `uploads/`: ảnh, video và âm thanh tham chiếu
- `wan_jobs/`: file tạm khi Wan đang chạy, và log của lần chạy lỗi

API Key không nằm ở đây mà trong Windows Credential Manager.

Sao lưu: tắt Studio rồi chép cả thư mục `storage`.

## Tài liệu

- [Hướng dẫn cài đặt](docs/INSTALL_GUIDE.md)
- [Kiến trúc](docs/ARCHITECTURE.md)
- Phase 06: [tổng kết](docs/PHASE_06_REPORT.md), [kết nối ArgoLink](docs/ARGOLINK_API_INTEGRATION.md), [bảo mật](docs/ARGOLINK_SECURITY_REPORT.md), [video thật đầu tiên](docs/REAL_CLOUD_VIDEO_TEST.md), [âm thanh](docs/AUDIO_VALIDATION_REPORT.md), [đối chiếu tiền](docs/COST_RECONCILIATION_REPORT.md), [luật nội dung](docs/CONTENT_RULES.md), [tài khoản, ví khách và hàng chờ](docs/ACCOUNTS.md)
- Phase 05: [tổng kết](docs/PHASE_05_REPORT.md), [rà soát giao diện](docs/PHASE_05_UI_AUDIT.md), [tình trạng tính năng](docs/PHASE_05_FEATURE_STATUS.md), [kiểm thử](docs/PHASE_05_TEST_REPORT.md), [kiến trúc provider](docs/PHASE_05_PROVIDER_ARCHITECTURE.md)
- Phase 04: [tổng kết](docs/PHASE_04_REPORT.md), [đo hiệu năng](docs/PERFORMANCE_BENCHMARK.md), [GPU](docs/GPU_STABILITY_REPORT.md), [Provider Manager](docs/API_PROVIDER_ARCHITECTURE.md), [kiểm thử hồi quy](docs/REGRESSION_TEST_REPORT.md)
- Phase 03: [tổng kết](docs/PHASE_03_REPORT.md), [kiểm thử](docs/TEST_REPORT.md), [model Wan](docs/WAN_MODEL_REPORT.md), [hiệu năng](docs/PERFORMANCE_REPORT.md)
- Phase 02: [tổng kết](docs/PHASE_02_REPORT.md), [kiểm thử](docs/TEST_REPORT_PHASE_02.md)
- Phase 01: [API](docs/API_RESEARCH.md), [so sánh nhà cung cấp](docs/PROVIDER_COMPARISON.md), [chi phí](docs/COST_ESTIMATE.md)

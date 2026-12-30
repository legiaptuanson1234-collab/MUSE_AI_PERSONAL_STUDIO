# PHASE 06 REPORT: kết nối ArgoLink, Muse Video 2

Ngày 30/12/2026. **Kết nối đã xong. Video ArgoLink thật đầu tiên đã tạo, tải về và đối chiếu tiền thành công**, tốn 0,03024 USD. Bạn tự nhập key và tự xác nhận trả tiền.

Kết quả chi tiết: [REAL_CLOUD_VIDEO_TEST.md](REAL_CLOUD_VIDEO_TEST.md).

## Đã thêm

- ArgoLink ở trang Tạo video, cạnh Wan và Demo: Text to Video, Image to Video, Reference, 4 tới 30 giây, bật tắt âm thanh.
- Cài đặt: nhập, thay, xoá key; kiểm tra kết nối; số dư, số đang giữ, giá trực tiếp; công tắc trả tiền; chế độ thử.
- Hộp xác nhận với giá bằng USD và VND trước mỗi video.
- Tiến trình theo trạng thái thật của ArgoLink, tải về, kiểm tra hình và tiếng, lưu vào thư viện chung.
- Đối chiếu tiền với số dư ví.
- Mất mạng hoặc tắt Studio giữa chừng không tạo video thứ hai.

Chi tiết: [kết nối](ARGOLINK_API_INTEGRATION.md), [bảo mật](ARGOLINK_SECURITY_REPORT.md), [âm thanh](AUDIO_VALIDATION_REPORT.md), [đối chiếu tiền](COST_RECONCILIATION_REPORT.md), [hồi quy](REGRESSION_TEST_REPORT.md).

## Khác với yêu cầu, bạn nên biết

- **Không đọc được giá thì không tạo được video.** Yêu cầu chỉ cần cảnh báo và hỏi lại; Studio chặn hẳn. Giá đổi nhưng đọc được thì cảnh báo và hỏi lại.
- **Chế độ thử** chỉ tắt được sau khi video đầu tiên hoàn thành và lưu xong.
- **Không huỷ được video đã gửi**, vì ArgoLink không có lệnh huỷ.
- Database thêm một cột `cloud` (phiên bản 5). Bản cũ được sao lưu ở `storage/studio.phase05.bak.db`.

## File thay đổi

| Nơi | File |
|---|---|
| Backend, mới | `app/cloud.py`, `app/credentials.py`, `app/media_check.py`, `app/providers/argolink.py`, `app/providers/argolink_client.py`, `media_worker/inspect_video.py` |
| Backend, sửa | `app/` (`config`, `db`, `main`, `netguard`, `service`), `app/providers/` (`base`, `manager`, `registry`), `run_studio.py` |
| Frontend, mới | `argolink.js` |
| Frontend, sửa | `costs`, `create`, `dashboard`, `library`, `queue`, `settings`, `ui`, `video` (đều là `.js`), `styles.css` |
| Kiểm thử | `test_argolink.py`, `fake_argolink.py`, `fixtures/` mới; `test_studio.py` sửa 2 chỗ |
| Khác | `README.md`, một dòng ghi chú trong `requirements.txt`, `.gitignore` mới, tài liệu Phase 06 |

Không cài thêm gói nào. Worker Wan không đổi. Mã nguồn trước Phase 06 nằm ở `backups/phase05_source`.

## Lỗi tìm thấy khi thử trên trình duyệt, đã sửa

- Trang Cài đặt bị trắng khi ArgoLink là nhà cung cấp đang chọn.
- Trang Tạo video vẫn mời thử sau khi lượt thử đã dùng.
- Cảnh báo giới hạn ngày cộng nhầm cả ước tính của video Wan miễn phí.
- Chữ "null" hiện ở ô ảnh trống. Lỗi này có từ Phase 05.

## Còn tồn tại

- Image to Video, Reference, các tỷ lệ khác 16:9 và thời lượng trên 4 giây chưa thử với ArgoLink thật.
- Key loại chỉ đọc chỉ bị phát hiện khi gửi video. Lúc đó ArgoLink từ chối và không tính tiền.
- Không biết ArgoLink nhớ `Idempotency-Key` của video bao lâu, nên Studio chỉ gửi lại trong 30 phút.
- Tạo hàng loạt trả tiền vẫn bị khoá.

Dừng tại đây. Phase 07 chưa bắt đầu.

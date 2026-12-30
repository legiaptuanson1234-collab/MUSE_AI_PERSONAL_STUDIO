# Phase 05: rà soát giao diện

Rà soát mã, tài liệu, database, backend và test của Phase 02 tới 04 trước khi sửa, ngày 30/12/2026.

## Đã có và giữ nguyên

| Phần | Ghi chú |
|---|---|
| Demo Provider | Video mẫu theo tỷ lệ và thời lượng, mô phỏng thành công, thất bại, ngẫu nhiên |
| Wan 2.2 Local | T2V, I2V, 3 và 5 giây, 5 tỷ lệ, MP4 thật |
| Hàng đợi | Thêm hàng loạt, tạm dừng, tiếp tục, huỷ, tự tạm dừng khi máy lỗi, khôi phục sau restart |
| Ngân sách | Giới hạn mỗi video, ngày, tháng; Cloud bị khoá trong mã |
| Bảo vệ | `netguard` chặn mạng ra ngoài, CSP, chặn Origin lạ, chỉ nghe 127.0.0.1 |

## Còn thiếu so với yêu cầu, đã làm trong Phase 05

| Trước | Bây giờ |
|---|---|
| Thanh menu ngang, chỉ có giao diện tối | Thanh bên cố định, giao diện tối, sáng hoặc theo Windows |
| Không có trang tổng quan | 8 số liệu, biểu đồ theo ngày, GPU, hoạt động gần đây, trạng thái trống |
| Một dòng chữ mô tả tiến trình | 7 bước thật do worker báo, số bước tạo hình, thời gian đã chạy |
| Refresh trang mất video đang xem | Trang nhớ video và bản nháp |
| Seed luôn ngẫu nhiên, negative prompt cố định | Nhập được cả hai. Để trống thì hành vi như cũ |
| Ảnh chỉ kiểm tra dung lượng | Kiểm tra loại, dung lượng và mở thử ảnh trước khi gửi; thay ảnh; hiện định dạng, kích thước |
| Thư viện chỉ là lưới video | Lưới và danh sách, phát tại chỗ, tìm không dấu, lọc, sắp xếp, chọn nhiều, thùng rác |
| Không sửa, không chạy lại được tác vụ | Sửa tác vụ chưa chạy, chạy lại tác vụ lỗi |
| Không có trang chi tiết | Mỗi video một trang riêng, có địa chỉ riêng |
| Không có thư viện prompt | Lưu, sửa, xoá, thẻ, nhóm, tìm, 8 mẫu có sẵn |
| Không có trang cài đặt | Chung, GPU và model, lưu trữ, nhà cung cấp |
| Lỗi chỉ in ra cửa sổ dòng lệnh | Ghi thêm vào `storage/logs/studio.log`, tối đa 4 file, mỗi file 1 MB |

## Quyết định thiết kế

- **Vẫn là HTML, CSS, JavaScript thuần.** Không thêm framework hay bước build. `app.js` cũ 572 dòng được tách thành các module theo trang.
- **Nhận diện:** nền than ấm, một màu nhấn vàng đồng. Màu trạng thái (xanh, đỏ, xanh dương) chỉ dùng cho trạng thái.
- **Tuỳ chọn do provider khai báo.** Giao diện đọc `capabilities`, nên Demo không hiện seed và Wan không hiện âm thanh.
- **Xoá là chuyển vào thùng rác.** File chỉ mất khi người dùng bấm Xoá hẳn, hoặc tự bật thời hạn trong Cài đặt.
- **Không có phần trăm giả.** Thanh tiến trình của Wan chỉ hiện lúc tạo hình, theo số bước đã xong. Các giai đoạn khác chỉ hiện tên.
- **Link cũ vẫn mở được:** `#studio` tới Tạo video, `#provider` tới Cài đặt.

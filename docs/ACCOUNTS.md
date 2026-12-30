# TÀI KHOẢN, VÍ KHÁCH VÀ HÀNG CHỜ

Ngày 30/12/2026.

## Bắt đầu (chủ Studio)

1. Mở Studio, bấm **Tạo tài khoản chủ** ở cuối cột trái. Từ đó ai mở Studio cũng phải đăng nhập.
2. Vào **Giá và nhận tiền**: đặt giá mỗi giây, chọn ngân hàng, điền số tài khoản, số liên hệ. Quét thử mã QR hiện ra, tên phải đúng tên bạn. Chưa đặt giá thì khách chưa tạo được video.
3. Vào **Chi phí**, xem lại giới hạn chi mỗi ngày. Chạm giới hạn thì khách cũng dừng.
4. Vào **Video mẫu**, gắn video cho từng loại và video hướng dẫn khi đã có.

Quên mật khẩu chủ: chạy `QUEN_MAT_KHAU_CHU.bat` trên máy này.

## Tiền đi thế nào

1. Khách chọn số tiền. Studio tạo mã VietQR đã điền sẵn số tiền và nội dung `NAP…`, có đồng hồ đếm ngược (5 phút, đổi được tới 60).
   Chuyển xong khách bấm **Tôi đã chuyển tiền**.
2. Chủ xem ứng dụng ngân hàng, vào **Việc cần xử lý**, bấm **Đã nhận tiền**. Studio không nối với ngân hàng.
3. Khách tạo video: tiền được giữ ngay, trong cùng một lần ghi với tác vụ, nên không tiêu quá số dư.
4. Video hỏng và chắc chắn không có kết quả: tự hoàn. Chưa chắc (mất liên lạc, chưa tải được): chờ chủ bấm **Hoàn tiền** hoặc **Tải lại video**.

Hạn giờ là của yêu cầu nạp trên web. Mã QR ngân hàng tự nó không hết hạn: ảnh đã lưu vẫn chuyển được tiền. Vì vậy hiện lại mã thì nội dung `NAP…`
giữ nguyên, và tiền tới muộn vẫn cộng được trong 7 ngày ở mục **Mã nạp hết hạn, khách chưa báo chuyển**. Quá 7 ngày thì cộng tay ở trang khách.

Mã QR được vẽ ngay trên máy (`vietqr.py`), không gửi số tài khoản cho dịch vụ nào. Ngân hàng không có trong danh sách thì thêm ảnh QR riêng.

Thưởng khi nạp nhiều (đặt ở **Giá và nhận tiền**) tính trên số tiền thật nhận trong một lần, cộng cùng lúc và nằm ở dòng riêng, nên cột Đã nạp vẫn là tiền thật.

Lượt miễn phí ghi một dòng giữ tiền 0₫, nên đếm được và không trừ ví. Lượt = tiền đã tiêu chia cho mức đặt, chỉ khi tổng tiền thật đã nạp tới mức tối thiểu. Video hỏng được hoàn thì lượt trở lại. Giá gốc do chủ trả.

Mỗi IP tự tạo được một tài khoản (tắt được). IP 127.0.0.1 không tính. Khi đưa lên mạng sau một proxy, phải cấu hình để Studio thấy IP thật của khách, nếu không giới hạn này không có tác dụng.

Ví là sổ cái chỉ thêm dòng. Mỗi video có nhiều nhất một lần giữ và một lần hoàn.

## Hàng chờ và mã

- Mỗi video có mã 8 ký tự, tìm được bằng mã ở cả hai giao diện.
- Nhiều khách đặt cùng lúc được, nhưng mỗi lần chỉ gửi một video, đúng thứ tự, và chờ đối chiếu tiền xong mới gửi video sau.
- Studio khởi động lại: video chưa gửi bị huỷ và hoàn tiền, vì mở Studio không được tự tạo video mất tiền.

## Mã lỗi

| Mã | Nghĩa |
|---|---|
| ND | Nội dung bị cấm |
| FILE | File tải lên có vấn đề |
| VI | Ví nhà cung cấp hết tiền |
| HM | API Key hết hạn mức |
| GH | Chạm giới hạn chi do chủ đặt |
| KEY | API Key hoặc kết nối |
| GIA | Giá gốc vừa đổi |
| MC | Máy chủ không tạo được video |
| TAI | Tạo xong nhưng chưa tải được |
| RO | Chưa rõ kết quả, chủ phải kiểm tra |
| MANG | Mất kết nối |
| TAT | Studio khởi động lại |
| MAY | Lỗi máy tạo tại chỗ |
| KHAC | Khác, xem lời gốc |

Khách chỉ thấy lời giải thích đơn giản. Chủ thấy lời gốc và việc nên làm.

## Bảo mật

- Mật khẩu băm bằng scrypt; phiên đăng nhập trong database cũng chỉ là mã băm. Cookie HttpOnly, SameSite=Strict.
- Khách bị chặn mặc định, chỉ vào được các đường được liệt kê trong `portal.py`. Video của khách này khách khác không mở được.
- Thử sai 6 lần thì chờ tới 10 phút.
- Ứng dụng của khách là file riêng, không chứa tên nhà cung cấp, giá gốc hay lỗi kỹ thuật.
- 3 mô tả bị cấm khác nhau trong 24 giờ: tài khoản tự tạm dừng.

## Lưu ở đâu

| Gì | Ở đâu |
|---|---|
| Video, thùng rác, file tải lên | `storage/videos`, `trash`, `uploads` |
| Video mẫu, ảnh QR | `storage/samples` |
| Tài khoản, ví, lịch sử | `storage/studio.db` |
| Sao lưu mỗi ngày, 14 bản | `storage/backups`, và thêm một thư mục bạn chọn |

Bản sao lưu gồm database, không gồm file video.

## Chưa có

- **Chưa lên mạng.** Studio chỉ nhận kết nối từ chính máy này. Cần tên miền, HTTPS và máy chủ hoặc đường hầm, làm riêng.
- Chưa tự nhận biết tiền chuyển khoản. Chưa gửi thông báo ra điện thoại.
- Chưa kiểm tra được nội dung ảnh, video khách tải lên.
- Hướng dẫn mô phỏng là hoạt cảnh trên trang, không phải file video.

Mã: `accounts.py`, `portal.py`, `reasons.py`, `samples.py`, `vietqr.py`. Kiểm thử: `tests/test_accounts.py` 41 bài, `tests/test_topup_qr.py` 13 bài.

## Tạo hàng loạt

- Trang **Hàng loạt** của khách: ảnh người mẫu dùng chung, nhiều ảnh sản phẩm, nhiều kịch bản. Khách xem đủ từng video và tổng tiền, xác nhận quyền dùng ảnh, rồi mới tạo. Tối đa 30 video chưa xong mỗi khách.
- Cả loạt được nhận hoặc không video nào. Tiền giữ một lần, video nào hỏng thì hoàn riêng video đó. Đóng Studio thì video chưa gửi bị huỷ và hoàn tiền, không tự gửi khi mở lại.
- Hàng chờ chia lượt giữa các khách. **Số video tạo cùng lúc** đặt ở Giá và nhận tiền, mặc định 1. Đặt cao hơn thì không đối chiếu riêng được số dư của từng video.
- `POST /api/jobs/batch` vẫn không nhận tác vụ trả tiền.

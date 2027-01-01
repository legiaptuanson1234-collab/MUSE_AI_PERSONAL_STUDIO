# KẾ HOẠCH: Token, nạp tự động, phân quyền

Trạng thái: **chủ dự án duyệt ngày 31/12/2026. Bước 1 và 2 đã xong, chờ chủ xem trước khi làm bước 3.**

Chủ đã quyết: 1 token = **50₫** (gấp đôi số token so với bản nháp, tiền giữ nguyên); bỏ mức thưởng nạp cũ; giữ lượt miễn phí; làm SePay trước; mức lãi tối thiểu 40%. Chủ chưa trả lời về nhân viên nên phân quyền để sau cùng.

| Gói | Token |
|---|---|
| 50.000₫ | 1.000 |
| 100.000₫ | 2.100 (gồm 100 tặng) |
| 500.000₫ | 11.000 (gồm 1.000 tặng) |

Giá video: 8 token mỗi giây. Trang ví ghi giá này; các gói chỉ ghi token và giá tiền, không ghi số giây video (chủ yêu cầu 31/12/2026).

Viết lại từ bản yêu cầu gốc "Bổ sung Tài khoản, Phân quyền, Nạp tiền và Token", sau khi đối chiếu với mã đang chạy. Nguyên tắc: có rồi thì giữ, chưa đủ thì nâng cấp, thiếu thì thêm. Không viết lại từ đầu, không đổi tên bảng đang chạy tốt.

## 1. Đối chiếu với dự án

| Phần | Hiện trạng | Việc cần làm |
|---|---|---|
| Đăng ký, đăng nhập, đổi mật khẩu | Có. Dùng tên đăng nhập, mật khẩu băm scrypt | Giữ |
| Email, xác minh, quên mật khẩu | Chưa có. Chủ cấp mật khẩu tạm | Thêm, cần SMTP |
| Phiên, cookie, chặn gọi chéo trang | Có. HttpOnly, SameSite=Strict, kiểm tra Origin, khoá là mất phiên ngay | Giữ, thêm nút đăng xuất mọi thiết bị |
| Giới hạn số lần thử | Có cho đăng nhập, đăng ký, tải file. Nằm trong bộ nhớ, đủ cho một tiến trình | Thêm cho tạo đơn nạp và tạo video |
| Vai trò | Hai vai: chủ, khách | Nâng cấp |
| Bật tắt chức năng theo người | Chưa có | Thêm |
| Ví, sổ cái chỉ thêm dòng | Có, tính bằng đồng. Giữ tiền cùng lúc với tạo video, hoàn đúng một lần | Xong: hiện bằng token |
| Giá chốt lúc tạo, máy chủ tự tính giá | Có | Giữ |
| Chống bấm đúp khi tạo video | Có (`request_id`) | Giữ, thêm cho đơn nạp |
| Hàng chờ, quét video hỏng để hoàn | Có, chạy trong cùng tiến trình web | Giữ |
| QR nạp tiền | Có VietQR tự tạo, có hạn. **Chủ bấm xác nhận tay** | Thêm xác nhận tự động |
| Gói nạp | Có thưởng theo mức nạp, khách nhập số tiền tuỳ ý | Đổi thành gói token |
| Trang khách | Có tạo video, hàng loạt, video, ví, trợ giúp, 3 ngôn ngữ | Thêm lịch sử hoạt động, tách lịch sử nạp và lịch sử token |
| Trang quản lý | Có khách hàng, việc cần xử lý, giá, chi phí, chỉnh ví có lý do | Thêm lọc, phân trang, xuất CSV, doanh thu |
| Nhật ký quản trị | Chỉ biết ai chỉnh ví | Thêm |
| Khách không xem được dữ liệu của nhau | Có, có kiểm thử | Giữ, thêm kiểm thử cho phần mới |
| PostgreSQL, Docker không chạy bằng root | Có | Giữ |
| Nâng cấp bảng trên PostgreSQL | Có từ 31/12/2026 (`MIGRATIONS` trong `db.py`) | Xong |
| HTTPS, tên miền | Chưa có, chỉ chạy trên máy chủ dự án | Thêm khi đưa lên mạng |
| Sao lưu | Có, mỗi ngày, giữ 14 bản. Đã thử khôi phục vào PostgreSQL, 9 bảng khớp | Xong, xem `DOCKER.md` |
| Điều khoản, chính sách hoàn | Mới có danh sách nội dung cấm | Thêm, chủ duyệt nội dung |

## 2. Những chỗ sửa so với bản gốc

1. **Quá thời gian thì không hoàn ngay.** Nhà cung cấp có thể đã tạo xong và đã tính tiền. Chưa rõ kết quả thì giữ token và chuyển cho người xử lý, đúng như đang làm.
2. **Khởi động lại thì huỷ và hoàn video chưa gửi**, không tự gửi lại. Mở Studio không được tự tạo video mất tiền.
3. **Quản trị không bấm "thử lại" video lỗi của khách.** Video trả tiền chỉ do chủ hoặc khách tự bấm. Quản trị chỉ hoàn token hoặc tải lại video đã có.
4. **Chưa tách tiến trình worker, chưa dùng Redis.** Một tiến trình đang đủ, tách ra thêm rủi ro gửi trùng.
5. **Giữ sổ cái `ledger`, không tạo song song `wallets` và `credit_transactions`.** Số dư là tổng các dòng nên không thể lệch với sổ. Token đang giữ tính từ các video chưa xong. Thêm bảng số dư khi thật sự chậm.
6. **Giữ thời gian dạng số giây UTC** như các bảng hiện có, không đổi sang `timestamptz`.
7. **Bản Windows vẫn dùng SQLite** vì Wan 2.2 Local cần. Mọi thay đổi bảng phải chạy trên cả hai.
8. **Vai trò cố định trước:** chủ, kế toán, hỗ trợ, khách. Quyền kiểm tra ở máy chủ theo dạng `payments.reconcile`. Trang tự tạo vai trò để sau, khi có nhân viên thật.
9. **Tiền tới muộn nhưng đúng mã và đúng số tiền thì vẫn cộng.** Mã đơn không trùng nên không nhầm được. Chỉ chuyển người xử lý khi sai số tiền, sai mã hoặc đơn đã huỷ.
10. **Không cộng dồn hai loại khuyến mãi.** Gói token đã có phần tặng thì bỏ thưởng theo mức nạp cũ.
11. **OpenAPI chỉ chủ xem được**, không mở cho khách.
12. **Không cổng thanh toán giả trong bản chạy thật.** Chỉ có trong bộ kiểm thử.

## 3. Thêm vào vì bản gốc còn thiếu

- **Chặn lỗ:** không lưu được giá hay gói nào có giá mỗi giây thấp hơn giá gốc cộng mức lãi tối thiểu chủ đặt. Tính cả token tặng và lượt miễn phí.
- **Bộ lọc nội dung** giữ nguyên ở mọi đường tạo video, kể cả chức năng mới.
- **Khách không thấy** tên nhà cung cấp, giá gốc hay lỗi kỹ thuật, kể cả ở lịch sử token và CSV của họ.
- **Hoàn tiền thật:** chỉ hoàn phần token mua chưa dùng, thu lại token tặng, do chủ duyệt.
- **Mọi chữ mới** ở trang khách có đủ tiếng Việt, Anh, Trung.
- **Khách nước ngoài:** gói có trường tiền tệ để sau này bán bằng USD, CNY. Cổng thanh toán quốc tế là việc riêng.
- **Giới hạn mỗi IP một tài khoản:** thay bằng xác minh email khi có SMTP, để khách chung mạng vẫn đăng ký được.

## 4. Token

- **Khác bản nháp:** sổ cái `ledger` vẫn ghi bằng đồng, token chỉ là cách hiển thị (`TOKEN_VND = 50` trong `config.py`). Nhờ vậy không phải đổi dữ liệu tiền, không lệch sổ, không phải sửa kiểm thử cũ.
- Vì thế không được đổi `TOKEN_VND` khi khách đã có số dư: số token trong ví sẽ nhảy theo.
- Giá mỗi giây phải chia hết cho 50₫. Giá video ghi bằng token mỗi giây.
- Gói là các mức trong `bonus_tiers`, cộng gói 50.000₫ luôn có. Khách vẫn nhập được số khác, tròn nghìn.
- Các dòng sổ cái: nạp, tặng, giữ, hoàn, chỉnh tay. Dòng tặng tách khỏi dòng nạp.
- Chưa làm: đơn nạp chốt số token lúc tạo. Hiện phần tặng tính theo gói đang đặt lúc xác nhận tiền. Làm ở bước 3.
- Token không hết hạn. Không tặng khi đăng ký.

## 5. Nạp tự động

- Bắt đầu với **một** cổng, viết qua một lớp chung để thêm cổng khác sau.
- Chỉ cộng token từ webhook đã xác thực hoặc từ lần Studio tự hỏi cổng. Không tin trình duyệt.
- Webhook cần địa chỉ HTTPS công khai. Khi còn chạy trên máy chủ dự án thì dùng cách Studio tự hỏi cổng, nếu tài liệu chính thức của cổng có hỗ trợ.
- Mỗi giao dịch ngân hàng chỉ dùng một lần (unique theo cổng và mã giao dịch).
- Lưu nguyên nội dung cổng gửi về để đối soát.
- Nút xác nhận tay vẫn giữ làm dự phòng, và không cộng được lần hai.
- Khoá của cổng do chủ tự nhập trong Cài đặt, lưu mã hoá như API Key.

## 6. Thứ tự làm

Mỗi bước chạy được, có kiểm thử, có báo cáo, chủ xem rồi mới sang bước sau.

1. (Xong) **Nâng cấp database:** cơ chế đổi bảng có số phiên bản cho PostgreSQL và SQLite, sao lưu và thử khôi phục.
2. (Xong) **Token và gói nạp:** ví hiện bằng token, gói nạp, giá theo token, chặn lỗ, lịch sử token.
3. (Xong phần Studio ngày 01/01/2027, chờ chủ dán khoá và chuyển thử) **Nạp tự động** qua SePay. Trang đối soát riêng chưa làm, tạm dùng Việc cần xử lý.
4. **Nhật ký và quản lý:** nhật ký quản trị, lịch sử hoạt động, lọc và phân trang khách, doanh thu, CSV.
5. **Phân quyền:** bốn vai trò, bật tắt chức năng theo người.
6. **Đưa lên mạng:** tên miền, HTTPS, email, xác thực 2 lớp cho chủ, điều khoản sử dụng.

Bước 6 phải xong trước khi khách ngoài dùng. Để sau, khi cần: trang tự tạo vai trò, đăng nhập Google, MoMo, VNPay, tách worker.

## 7. Kiểm thử bắt buộc

Dùng máy chủ giả và cổng thanh toán giả. Chạy cả SQLite và PostgreSQL.

- 20 yêu cầu tạo video cùng lúc khi chỉ đủ token cho 1: đúng 1 video, số dư không âm.
- Cổng báo một giao dịch 5 lần, và chủ bấm xác nhận cùng lúc: cộng đúng 1 lần.
- Sai chữ ký, sai số tiền, sai mã đơn: không cộng.
- Video hỏng: hoàn đúng 1 lần, kể cả khi khởi động lại giữa chừng. Chưa rõ kết quả: chưa hoàn.
- Khách A không xem được đơn, video, lịch sử của khách B. Vai trò thiếu quyền nhận 403 trên mọi API quản lý.
- Không lưu được giá hay gói dưới mức lãi tối thiểu.
- Trang khách, lịch sử và CSV không lộ nhà cung cấp hay giá gốc.
- Khôi phục được từ bản sao lưu.
- Toàn bộ kiểm thử cũ vẫn đạt, không sửa kiểm thử cũ chỉ để cho đạt. Bài nào kiểm tra đơn vị đồng thì chủ duyệt trước khi đổi.

Không bật nạp tự động thật trước khi mục này đạt.

## 8. Còn chờ chủ

Có nhân viên dùng trang quản lý chưa? Chưa có thì bước 5 để sau cùng.

Chủ tự làm: đăng ký cổng thanh toán, mua tên miền, chuẩn bị SMTP, duyệt điều khoản, hỏi kế toán về thuế và hoá đơn.

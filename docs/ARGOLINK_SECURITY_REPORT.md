# ARGOLINK SECURITY REPORT

Ngày 30/12/2026. Kiểm tra bằng key giả và máy chủ giả. Chưa có key thật nào được nhập.

## API Key

| Yêu cầu | Cách làm | Kiểm tra |
|---|---|---|
| Lưu an toàn | Windows Credential Manager, tên `MuseAIPersonalStudio/argolink` | Lưu, đọc, thay, xoá trên Windows thật |
| Không có trong SQLite hay file | Không ghi ở đâu trong `storage` | Quét mọi file sau một video trọn vẹn |
| Không trả về trình duyệt | API chỉ trả `has_key` | Quét mọi phản hồi, gồm cả lỗi nhập sai |
| Không có trong log | Không ghi key | Quét log và màn hình dòng lệnh |
| Không lộ qua lời báo lỗi | Key bị thay bằng `***` trong lời của máy chủ | Máy chủ giả cố ý nhắc lại key |
| Không gửi sang nơi khác | Chỗ chứa file và địa chỉ chuyển hướng không nhận key | Máy chủ giả ghi lại header khi tải file lên; chỗ chuyển hướng kiểm tra bằng quy tắc cùng địa chỉ |

Database có lưu một dấu vân tay một chiều của key, chỉ để biết lần gửi lại có dùng đúng key hay không. Dấu này không trả về trình duyệt.

Giới hạn: chương trình khác chạy dưới tài khoản Windows của bạn vẫn đọc được Credential Manager. Hãy giữ hạn mức key thấp.

## Đường ra Internet

- Mặc định mọi kết nối ra ngoài bị chặn. Chỉ client ArgoLink được mở, chỉ tới `argolink.io`, bằng HTTPS.
- Địa chỉ tải file do ArgoLink cấp phải là HTTPS và là địa chỉ công cộng, không trỏ vào mạng nội bộ.
- Meta, fal.ai và OpenRouter vẫn bị khoá trong mã nguồn.

## Chống mất tiền ngoài ý muốn

Một video chỉ được gửi khi đủ tất cả:

1. Có key, đã kiểm tra kết nối, bạn đã bật công tắc trả tiền.
2. Giá đọc trực tiếp được, đúng USD và tính theo giây.
3. Số dư khả dụng đủ.
4. Chi phí không vượt mức bạn vừa đồng ý, và không vượt ngân sách.
5. Trong chế độ thử: 4 giây, 16:9, có tiếng, tối đa 0,04 USD, một video.
6. Không có video ArgoLink nào khác đang chạy.

Giá được kiểm tra lại ngay trước khi gửi. Hàng loạt bị khoá. Hàng đợi Wan và Demo không gửi được sang ArgoLink. Lưu hoặc xoá key luôn tắt công tắc trả tiền. Studio không có lệnh nào nạp tiền, đổi hạn mức hay bật tự nạp.

Thư mục này không phải kho Git. `.gitignore` đã được thêm để `storage`, `.venv` và `backups` không bị đưa vào nếu sau này bạn tạo kho.

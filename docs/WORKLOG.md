# Nhật ký công việc

Mới nhất ở trên. Sau mỗi buổi làm, thêm một mục: đã làm gì, kiểm tra thế nào, còn dở gì.

## Đang chờ
**Chờ chủ quyết**
- Sửa hai phụ đề sai trong video quán cà phê `C6F7659F`: cắt đoạn 15,5 tới 17,6 giây; đoạn 27 giây tới hết phải là "Tới lượt bạn. Bạn uống cà phê thế nào?". Lưu thành file mới, giữ bản gốc. Phần tiếng chưa ai kiểm tra.
- Tự động nhận tiền qua SePay (đã tìm hiểu, chưa làm). Chủ tự đăng ký và tự dán khoá.
- Gói tuần, tháng, 3 tháng (đã đề xuất, chưa làm).
- Chạy 3 video cùng lúc (đang để 1).

**Việc của chủ trước khi bán**: nâng giới hạn chi mỗi ngày và hạn mức key, thêm video mẫu, thử nạp tiền thật, quyết định có đưa web lên mạng không.

**Kỹ thuật**
- Bản Docker: chủ cần nhập lại API Key trong Cài đặt rồi bật lại Muse Video 2.
- `test_unclear_result_waits_for_the_owner` thỉnh thoảng trượt trên Windows khi chạy cả bộ, chạy riêng thì đạt. Chưa tìm nguyên nhân.
- Bộ kiểm thử chưa chạy gọn trong Linux: các bài phụ thuộc Windows (chủ yếu Wan) trượt, vài bài treo.
- Hook tự đẩy git chỉ chạy trong phiên Claude Code; sửa tay ngoài Claude thì được đẩy ở lượt agent kế tiếp.

## 31/12/2026
- Nối thư mục với GitHub và đẩy bản đầu (commit `ad97387`). Không đưa lên: `storage/`, `backups/`, `.venv/`, `benchmarks/`, ghi chú riêng.
- Đóng gói Docker: kho API Key mã hoá, tắt Wan trong container, sửa các chỗ chỉ chạy được trên Windows.
- Chuyển bản Docker sang PostgreSQL 17 (`backend/app/db_postgres.py`), tự chép dữ liệu từ SQLite; số dòng và nội dung 9 bảng khớp (riêng `users`, `sessions` chỉ đối chiếu số dòng).
- Sửa trong lúc làm: trang thông tin máy lỗi trên Linux (`gpu.py`); PostgreSQL không nhận `NOT IN ()`; sao lưu từ PostgreSQL lỗi.
- Kiểm thử, máy chủ giả:
  - Windows + SQLite: 364 đạt, 1 trượt (bài chập chờn nêu trên).
  - Linux, mỗi bài tối đa 30 giây: SQLite 328 đạt 37 trượt; PostgreSQL 321 đạt 44 trượt. 7 bài chênh lệch đều tự tạo hoặc đọc thẳng file SQLite.
- Bản sao trước khi sửa: `backups/before_docker`, `backups/before_postgres` (có cả dữ liệu Docker trước khi đổi database).
- Chưa thử thật: tạo video trả tiền từ bản Docker.
- Thêm hook tự nhắc ghi nhật ký, tự commit và push (quét file riêng tư và khoá trước khi đẩy).

## Trước 31/12/2026
Tóm từ bản bàn giao; chi tiết từng giai đoạn ở các file `PHASE_*`.
- Tài khoản chủ và khách, ví, nạp tiền bằng QR, thưởng nạp, lượt miễn phí, mỗi IP một tài khoản.
- Giao diện mới, nền sáng và tối.
- Trang Hàng loạt cho khách, chỉnh số video tạo cùng lúc.
- Ô phụ đề trong khung mô tả.

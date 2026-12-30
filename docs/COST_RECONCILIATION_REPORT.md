# COST RECONCILIATION REPORT

Ngày 30/12/2026. **Khoản tiền thật đầu tiên đã khớp:** dự kiến 0,03024 USD, đã giữ 0,03024 USD, ArgoLink tính 4 giây là 0,03024 USD, ví giảm từ 5,00 xuống 4,96976 USD.

## Ba con số tách riêng

| Con số | Nguồn |
|---|---|
| Dự kiến | Giá trực tiếp × số giây, tính trước khi gửi |
| Đã giữ | Số dư đang giữ tăng lên sau khi gửi |
| Tiền thật | Số giây ArgoLink báo tính tiền × giá, chỉ ghi "đã xác nhận" khi khớp với tiền ví giảm |

Nếu không khớp, trang video hiện cả hai số và lời cảnh báo.

| Trạng thái | Nghĩa |
|---|---|
| Không mất tiền | Bị từ chối hoặc chưa gửi |
| Đang giữ, đang đối chiếu | Chưa phải tiền đã trừ |
| Đã xác nhận bằng số dư ví | Hai nguồn khớp |
| Tiền giữ đã được trả lại | Video hỏng |
| Chưa khớp | Cần bạn xem trên ArgoLink |
| Chưa rõ | Mất câu trả lời quá 30 phút |

## Đã thử với máy chủ giả

| Tình huống | Dự kiến | Tiền thật |
|---|---|---|
| Video 4 giây xong | 0,03024 USD | 0,03024 USD, đã xác nhận |
| Video hỏng | 0,03024 USD | 0 USD, tiền giữ được trả lại |
| Bị từ chối | 0,03024 USD | 0 USD |
| ArgoLink báo 3 giây, ví giảm 4 giây | 0,03024 USD | Hiện 0,02268 và 0,03024 USD, chưa khớp |

Nếu bạn dùng cùng ví ở nơi khác trong lúc video chạy, số dư sẽ lệch và Studio báo chưa khớp. Đó là cảnh báo đúng, không phải lỗi.

Thuế và phí thẻ khi nạp tiền không nằm trong các số này. Tỷ giá USD sang VND là số bạn tự nhập ở trang Chi phí.

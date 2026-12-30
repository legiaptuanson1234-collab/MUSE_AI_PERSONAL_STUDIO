# Phase 05: kiến trúc provider

Phần Provider Manager, ngân sách và khoá Cloud đã có từ Phase 04, xem [API_PROVIDER_ARCHITECTURE.md](API_PROVIDER_ARCHITECTURE.md). Tài liệu này nói về interface chung và chỗ dành cho ArgoLink.

## Interface

Tên trong yêu cầu và tên trong mã (`backend/app/providers/base.py`, giữ quy ước Python và tên đã có):

| Yêu cầu | Trong mã | Demo | Wan Local | Cloud |
|---|---|---|---|---|
| validateConfiguration() | `check(request)` | Có | Có | Có, theo khai báo |
| estimateCost() | `estimate_cost(duration)` | 0 | 0 | Theo giá niêm yết; ArgoLink trả `None` |
| generate() | `create(request)` | Có | Có | Từ chối |
| getJobStatus() | `get_status(id)` | Có | Có, kèm bước đang chạy | Từ chối |
| cancelJob() | `cancel(id)` | Có | Có, dừng tiến trình GPU | Từ chối |
| getBalance() | `balance_usd()` | `None` | `None` | `None` |
| getCapabilities() | `capabilities()` | Không có tuỳ chọn riêng | Chất lượng, độ phân giải gốc, seed, negative prompt, các bước | Rỗng |

`None` nghĩa là không có dữ liệu. Giao diện ghi "Chưa biết" hoặc "không có dữ liệu", không bao giờ thay bằng số 0.

## Trạng thái hiển thị

`ProviderManager.status()` trả về một trong ba giá trị:

- `ready`: không còn gì cản trở.
- `unavailable`: provider local thiếu file hoặc thiếu ComfyUI.
- `not_configured`: provider cloud chưa đủ điều kiện.

Không có giá trị "connected". Bốn mục cloud (Meta, fal.ai, OpenRouter, ArgoLink) đều là `not_configured`.

## Chỗ dành cho ArgoLink

Chỉ có một dòng khai báo trong `registry.py`. Không có địa chỉ API, giá, key, số dư hay mã gọi mạng, vì chưa đọc tài liệu của họ.

Việc cần làm ở giai đoạn sau, khi được duyệt:

1. Đọc tài liệu và điều khoản chính thức, xác minh giá.
2. Viết một lớp `VideoProvider` mới và đặt `integrated = True`.
3. Viết nơi đọc key cho `CredentialSource`: Windows Credential Manager hoặc biến môi trường. Key không đi qua trình duyệt và không vào database.
4. Mở đúng một tên miền trong `netguard`.
5. Đổi `REAL_API_LOCKED`. Đây là sửa mã, không có nút nào trong giao diện làm được.
6. Bật provider, đặt ngân sách. Mỗi lần tạo vẫn phải xác nhận chi phí; thiếu xác nhận thì backend trả lỗi 402.

Hộp xác nhận trả phí đã có trong trang Tạo video, nhưng **chưa thử được bằng giao diện** vì chưa có provider cloud nào chọn được. Phần chặn ở backend đã có kiểm thử tự động.

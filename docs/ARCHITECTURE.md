# ARCHITECTURE

```
Trình duyệt (frontend/, mỗi trang một module)
   │  HTTP, chỉ 127.0.0.1
FastAPI (backend/app/main.py)      kiểm tra đầu vào, phục vụ file
   │
Studio (service.py)                ngân sách, hàng đợi, vòng xử lý nền
   ├── Database (db.py)            SQLite: storage/studio.db
   ├── ProviderManager (manager.py) điều kiện, giá, ngân sách, xác nhận chi phí
   └── usable() (registry.py)      cổng khoá API thật
          └── VideoProvider (base.py)
                 ├── MockProvider (mock.py)      video mẫu
                 ├── WanLocalProvider (wan_local.py)
                 │      └── tiến trình riêng: wan_worker/worker.py, Python và model của ComfyUI
                 └── LockedProvider              meta, fal, openrouter, argolink: chỉ khai báo
```

## Vòng đời tác vụ

1. `POST /api/jobs` kiểm tra dữ liệu, ngân sách, rồi ghi tác vụ `waiting`.
2. Luồng nền chạy tối đa 2 tác vụ Demo, và tối đa 1 tác vụ Wan cùng lúc. Hàng đợi có thể tạm dừng, và tự tạm dừng khi máy gặp lỗi GPU, VRAM, RAM.
3. Ghi `submitted_at`, gọi `provider.create()`, lưu `provider_job_id`.
4. Hỏi `get_status()` tới khi `completed`, `failed`, hoặc người dùng huỷ (`cancelled`).
5. Tải về file `.part`, đổi tên thành `.mp4`, rồi mới ghi `completed`.

**Khởi động lại:** tác vụ có `provider_job_id` được theo dõi tiếp. Tác vụ bị ngắt đúng lúc đang gửi thì thành `failed` và **không tự gửi lại**, vì với API thật có thể bị tính tiền hai lần. `request_id` duy nhất cũng chặn bấm đúp.

## Wan 2.2 Local

- Một tiến trình riêng làm lần lượt các video, để không phải nạp lại thư viện. Rảnh 15 giây, gặp lỗi, bị huỷ hoặc phát hiện bộ nhớ rò rỉ thì tiến trình thoát và VRAM, RAM được trả lại hết. Studio không nạp torch.
- Studio và worker nói chuyện qua thư mục `storage/wan_jobs/<mã>/`: `job.json` (yêu cầu), `events.jsonl` (tiến trình thật theo từng bước), `vram.jsonl` (số đo VRAM), `alive.lock` (khoá giữ suốt đời tiến trình) và `output.mp4`.
- Nhờ khoá và file sự kiện, Studio bị tắt đột ngột rồi mở lại vẫn theo dõi hoặc huỷ được tiến trình đang chạy. Tắt Studio bình thường thì Wan dừng theo và tác vụ thành `failed`.
- Tác vụ chỉ `completed` sau khi worker đọc lại MP4 và đếm đủ khung hình.
- Worker dùng thư viện ComfyUI tại `D:\AICR\ComfyUI_repo`, chỉ đọc. Không mở máy chủ ComfyUI. Đổi vị trí bằng biến `STUDIO_WAN_COMFY_DIR` và `STUDIO_WAN_PYTHON`.
- Worker cũng bật `netguard`, nên thư viện Python bên trong không kết nối được ra ngoài.

## Database

`storage/studio.db`, phiên bản lược đồ nằm ở `PRAGMA user_version`, hiện là 4. Khi mở bản cũ, Studio sao lưu thành `studio.phaseNN.bak.db` rồi mới nâng cấp.

- Phase 04: trạng thái `cancelled`, chi phí đã xác nhận.
- Phase 05: bước đang chạy (`stage_key`), thời điểm xoá (`deleted_at`), bảng `prompts`.

Xoá video là ghi `deleted_at` và dời file sang `storage/trash/`. Dòng dữ liệu luôn được giữ để thống kê và chi phí không sai.

## Các lớp khoá API thật

1. `REAL_API_LOCKED = True` là hằng số trong `config.py`. Giao diện, SQLite và biến môi trường không đổi được.
2. `usable()` kiểm tra khoá khi đổi cài đặt, khi tạo, khi gửi và khi hỏi trạng thái.
3. `LockedProvider` không có mã gọi mạng.
4. `backend/app` không import thư viện HTTP client nào.
5. `netguard.py` chặn kết nối ra ngoài `127.0.0.1` trong tiến trình Studio.
6. Trang web có CSP `default-src 'self'` nên không tải gì từ bên ngoài.

`netguard` là lưới an toàn chống lỡ tay trong mã Python, không phải tường lửa: nó không chặn chương trình khác hay thư viện gọi thẳng API của Windows.

## Thêm nhà cung cấp

Viết lớp con của `VideoProvider`:

```python
class NewProvider(VideoProvider):
    info = ProviderInfo(id="...", name="...", description="...", is_real_api=True, usd_per_second=0.08)
    def create(self, request): ...
    def get_status(self, provider_job_id): ...
    def download(self, provider_job_id, request, target): ...
```

Rồi đăng ký trong `build_providers()`. Giao diện lấy danh sách và giá từ `/api/config`. Bài test `test_new_provider_plugs_in` kiểm chứng việc này với một provider giả.

Việc còn phải làm khi tích hợp API thật: xem [PHASE_05_PROVIDER_ARCHITECTURE.md](PHASE_05_PROVIDER_ARCHITECTURE.md).

## Chi phí

- `est_cost_usd`: giá tham khảo nếu dùng API thật, tính cả với Demo và Wan.
- `charged_cost_usd`: tiền bị trừ, luôn 0 với Demo và Wan.
- Giới hạn ngày và tháng áp dụng cho API thật. Có thể bật cho Demo để thử. Wan không bao giờ tính vào giới hạn.
- Tác vụ thất bại vẫn tính vào giới hạn, vì Meta không nói rõ job lỗi có bị tính tiền không.

## Bảo vệ cục bộ

Chỉ nghe ở `127.0.0.1`; từ chối tên máy lạ và request từ trang web khác; ảnh được nhận dạng theo nội dung; prompt luôn hiển thị như chữ thường.

## Video mẫu

20 file trong `backend/assets/samples`, tạo bằng `backend/tools/make_samples.py`. Script này chạy bằng Python khác đã có sẵn PyAV trên máy; PyAV không nằm trong dự án. Video không có âm thanh.

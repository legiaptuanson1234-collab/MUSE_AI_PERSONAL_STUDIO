# INSTALL GUIDE

Máy này đã cài xong. Chỉ cần nhấp đúp `START_STUDIO.bat`.

## Cài lại từ đầu

Cần Python 3.12. Mở PowerShell trong thư mục dự án:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
```

`--no-cache-dir` để pip không ghi cache lên ổ C:. Bước này cần mạng để tải gói; khi chạy Studio thì không cần.

Gói cài trực tiếp: FastAPI, Uvicorn, HTTPX, pytest. Không cài PyAV, Node.js, Docker hay FFmpeg.

## Chạy kiểm thử

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --basetemp=.venv/pytest_tmp
```

Kiểm thử dùng thư mục tạm, không đụng vào `storage/`.

## Biến môi trường (không bắt buộc)

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `STUDIO_PORT` | Cổng đầu tiên để thử | 8765 |
| `STUDIO_NO_BROWSER` | Đặt `1` để không tự mở trình duyệt | trống |
| `STUDIO_STORAGE` | Thư mục lưu trữ khác | `storage/` |
| `STUDIO_MOCK_SECONDS` | Thời gian mô phỏng mỗi tác vụ | 12 |
| `STUDIO_WAN_COMFY_DIR` | Thư mục ComfyUI chứa model Wan | `D:/AICR/ComfyUI_repo` |
| `STUDIO_WAN_IDLE` | Số giây Wan chờ việc kế tiếp trước khi tắt và trả VRAM | 15 |
| `STUDIO_WAN_PYTHON` | Python của ComfyUI | `D:/AICR/ComfyUI/venv/Scripts/python.exe` |

Không có biến nào mở được API thật.

## Sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| "Chua co moi truong Python .venv" | Làm hai lệnh ở mục Cài lại |
| Đổi tên hoặc chuyển thư mục dự án | Xoá `.venv` rồi cài lại. `storage/` giữ nguyên |
| Cổng 8765 bị chiếm | Studio tự thử 8766 đến 8774; xem địa chỉ trong cửa sổ dòng lệnh |
| Nút Wan 2.2 Local bị mờ | Thiếu ComfyUI hoặc file model; trang Cài đặt ghi rõ thiếu gì |
| Wan rất chậm hoặc báo thiếu VRAM, RAM | Đóng game, tab video, ứng dụng nặng rồi tạo lại |
| Hàng đợi tự tạm dừng | Máy thiếu VRAM, RAM hoặc GPU lỗi. Đọc lý do ở trang Hàng đợi, xử lý xong rồi bấm Tiếp tục |
| Cần xem lại lỗi | Mở `storage/logs/studio.log` và `storage/wan_jobs/worker.log` |
| Trang báo mất kết nối | Cửa sổ dòng lệnh đã đóng. Mở lại file BAT |

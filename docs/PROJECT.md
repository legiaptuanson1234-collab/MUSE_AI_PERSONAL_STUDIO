# Tổng quan dự án

## Mục tiêu
Một Studio tạo video AI trên máy của chủ dự án, dùng được cho hai việc:
1. Chủ tự làm video (kể cả video mẫu cho khách xem).
2. Bán lại cho khách: khách tạo tài khoản, nạp tiền vào ví, tạo video và trả theo giây. Chủ ăn chênh lệch nên phải luôn có lãi.

## Công nghệ
Python FastAPI, SQLite trên Windows hoặc PostgreSQL 17 trong Docker (schema v8), JavaScript thuần không có bước build.
Repo: `legiaptuanson1234-collab/MUSE_AI_PERSONAL_STUDIO`, nhánh `main`.

Nguồn tạo video:
- **Wan 2.2 Local**: chạy trên GPU của máy, miễn phí, không tiếng. Cần ComfyUI ở `D:/AICR`. Chỉ chạy khi mở trực tiếp trên Windows.
- **Muse Video 2** qua ArgoLink: trả tiền, có tiếng, 4 tới 30 giây, 720p.
- Demo đã ẩn khỏi giao diện, giữ lại để kiểm thử.

## Chức năng đã có
Tài khoản chủ và khách, ví, nạp tiền bằng QR có hạn (chủ bấm xác nhận), giá theo giây, thưởng nạp, lượt miễn phí, mỗi IP một tài khoản tự tạo, trang Hàng loạt, phụ đề trong mô tả, nền sáng và tối, dùng được trên điện thoại.

## Cách chạy
Chỉ chạy **một** trong hai cách. Dữ liệu của chúng tách riêng.

| Cách | Lệnh | Dữ liệu | API Key | Wan Local |
|---|---|---|---|---|
| Windows | `START_STUDIO.bat` | `storage/` | Windows Credential Manager | có |
| Docker | `docker compose up -d` | PostgreSQL (ổ `muse-studio_pgdata`), file ở ổ `muse-studio_data` | file mã hoá, khoá giải ở ổ `muse-studio_secret` | không |

Địa chỉ: http://127.0.0.1:8765. Chi tiết Docker: `docs/DOCKER.md`.

Sửa `frontend/` thì Windows chỉ cần F5. Sửa `backend/` thì mở lại Studio. Với Docker, sửa gì cũng phải `docker compose up -d --build`.

## Kiểm thử
- Windows: `.venv\Scripts\python.exe -m pytest -q tests` (khoảng 4 phút nếu chạy một mạch).
- Linux trong container: `docker build --target test -t muse-studio-test .` rồi `docker run --rm --network none muse-studio-test python -m pytest -q tests`. Các bài dùng riêng Windows không đạt được ở đây.
- Kiểm thử dùng máy chủ giả.

## Database
Mã viết SQL theo kiểu SQLite; `backend/app/db_postgres.py` dịch sang PostgreSQL khi có `STUDIO_DATABASE_URL`. Thêm hay sửa câu lệnh phải chạy được trên cả hai, và sửa bảng phải tính cả việc nâng cấp database PostgreSQL đang có (hiện mới chỉ tạo lần đầu).

## Chưa thử thật
Tạo hàng loạt trả tiền, ảnh người mẫu kèm ảnh sản phẩm, ô phụ đề bản mới nhất, một lần nạp tiền thật từ đầu tới cuối, tạo video trả tiền từ bản Docker.

## Tài liệu khác
`ARCHITECTURE.md`, `ACCOUNTS.md`, `ARGOLINK_API_INTEGRATION.md`, `CONTENT_RULES.md`, `INSTALL_GUIDE.md`. Các file `PHASE_*` là báo cáo cũ.

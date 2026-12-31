# Chạy Studio bằng Docker

Cần Docker Desktop đang mở. Gồm hai container: `studio` và `db` (PostgreSQL 17, không mở cổng ra ngoài).

Mật khẩu database nằm ở file `.env` (không đưa lên git). Máy mới thì tạo file này với một dòng `POSTGRES_PASSWORD=...`. Mất file mà ổ `pgdata` còn thì Studio không vào được database.

```
docker compose up -d --build   # chạy hoặc cập nhật sau khi sửa mã
docker compose ps              # xem trạng thái, "healthy" là ổn
docker compose logs -f         # xem lỗi
docker compose down            # tắt, dữ liệu vẫn còn
```

**Không dùng `docker compose down -v`**: lệnh đó xoá tài khoản, ví, video và API Key.

## Khác bản Windows
- Không có Wan 2.2 Local.
- API Key phải nhập lại trong Cài đặt, rồi bật lại Muse Video 2. Key được mã hoá trong ổ dữ liệu, khoá giải mã nằm ở ổ `muse-studio_secret`. Ai lấy được cả hai ổ thì đọc được key.
- Nút mở thư mục video không dùng được, tải video từ Thư viện.
- Chỉ máy này vào được (`127.0.0.1`). `STUDIO_LOCAL_ONLY=1` làm Studio coi mọi kết nối là từ máy này nên không giới hạn một IP một tài khoản. **Trước khi đưa ra mạng** phải bỏ biến này, thêm HTTPS, mở tên miền trong `TrustedHostMiddleware` và lấy đúng IP khách qua proxy.

## Dữ liệu
- Tài khoản, ví, tác vụ, cài đặt: PostgreSQL, ổ `muse-studio_pgdata`.
- Video, ảnh, API Key mã hoá, log: ổ `muse-studio_data`.

Lần đầu chạy với PostgreSQL, Studio tự chép `studio.db` sang (31/12/2026) và giữ nguyên file đó. Từ lúc ấy `studio.db` không còn được cập nhật, nên bỏ PostgreSQL để quay về SQLite sẽ mất những gì làm sau đó. Bản Windows (`storage/`) cũng không đồng bộ với Docker.

## Sao lưu
Khôi phục từ một bản sao lưu: đặt file đó thành `/app/storage/studio.db` rồi mở Studio với database PostgreSQL trống, Studio tự chép vào. Đã thử ngày 31/12/2026 với bản sao dữ liệu thật vào một schema riêng: 9 bảng khớp từng giá trị. Chưa tập dượt trên chính ổ `pgdata`. Bản sao database không gồm file video và API Key.

Studio tự tạo mỗi ngày một bản SQLite của database trong `/app/storage/backups`. Chép mọi thứ ra máy:

```
docker compose cp studio:/app/storage ./backups/docker_data
docker compose exec db pg_dump -U studio -f /tmp/studio.sql studio
docker compose cp db:/tmp/studio.sql ./backups/studio.sql
```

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
- Chỉ máy này vào được (`127.0.0.1`). `STUDIO_LOCAL_ONLY=1` làm Studio coi mọi kết nối là từ máy này nên không giới hạn một IP một tài khoản. Muốn đưa ra mạng thì làm theo mục dưới.

## Chạy sau reverse proxy (tên miền thật)
Không sửa `compose.yaml`, để lần sau `git pull` không bị xung đột. Tạo `compose.override.yaml` cạnh nó (git bỏ qua file này, Docker Compose tự gộp vào):

```yaml
services:
  studio:
    environment:
      STUDIO_LOCAL_ONLY: ""                  # bỏ chế độ chỉ máy này
      STUDIO_ALLOWED_HOSTS: ten-mien.com     # nhiều tên miền thì cách nhau bằng dấu phẩy, không ghi https://
      FORWARDED_ALLOW_IPS: "*"               # tin X-Forwarded-For từ proxy
      STUDIO_SETUP_TOKEN: ${STUDIO_SETUP_TOKEN:-}   # tuỳ chọn, xem bên dưới
```

- `FORWARDED_ALLOW_IPS=*` **chỉ an toàn khi cổng Studio chỉ mở ở `127.0.0.1`** (giữ nguyên dòng `ports` trong `compose.yaml`) và chỉ proxy vào được. Mở cổng 8765 ra ngoài thì ai cũng giả được IP.
- Thiếu biến này thì mọi khách hiện ra cùng một IP nội bộ của Docker, nên khách thứ hai trở đi không đăng ký được.

Nginx:

```nginx
server {
    server_name ten-mien.com;
    client_max_body_size 210m;              # video mẫu tới 200 MB
    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_set_header Host $host;                      # giữ nguyên: Studio so Origin với Host
        proxy_set_header X-Forwarded-For $remote_addr;    # ghi đè, không dùng $proxy_add_x_forwarded_for
        proxy_set_header X-Forwarded-Proto $scheme;       # có thì cookie đăng nhập mới được đánh dấu Secure
        proxy_read_timeout 300s;
    }
}
```

- `X-Forwarded-For` phải **ghi đè** bằng `$remote_addr`. Studio lấy IP đầu tiên trong header này, nên nếu proxy chỉ nối thêm thì khách tự ghi một IP giả là qua được giới hạn.
- Đặt thêm Cloudflare phía trước thì `$remote_addr` là IP của Cloudflare. Khi đó phải cấu hình `real_ip` của Nginx trước.

**Chưa có tài khoản chủ:** khi không bật `STUDIO_LOCAL_ONLY`, Studio khoá mọi trang và API cho tới khi có người nhập đúng mã thiết lập để tạo tài khoản chủ. Mã là `STUDIO_SETUP_TOKEN` (từ 12 ký tự, để trong `.env`). Không đặt thì Studio tự sinh mã mới mỗi lần mở và in ra: `docker compose logs studio | grep "Mã thiết lập"`. Có chủ rồi thì mã hết tác dụng.

Sau khi sửa: `docker compose up -d --build`. Vẫn kiểm tra không có video đang chạy trước khi khởi động lại.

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

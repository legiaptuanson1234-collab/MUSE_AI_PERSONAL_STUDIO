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
- **Muse Video 2** qua APIMax: nguồn rẻ hơn. Khách thấy tên **Muse 2.0 Flash** khi chủ mở bán ở trang Giá và nhận tiền (mặc định tắt). Nhận ảnh làm mẫu, không có khung hình đầu đúng nghĩa.
- Demo đã ẩn khỏi giao diện, giữ lại để kiểm thử.

## Chức năng đã có
Tài khoản chủ và khách, ví, nạp tiền bằng QR có hạn (chủ bấm xác nhận), giá theo giây, thưởng nạp, lượt miễn phí, mỗi IP một tài khoản tự tạo, trang Hàng loạt, phụ đề trong mô tả, nền sáng và tối, dùng được trên điện thoại.

Trang Thống kê (chỉ chủ) theo dõi video của khách và của chủ tách riêng: đang tạo, tỷ lệ xong, thời gian chờ, tiền gốc, lãi, lỗi hay gặp, tải bảng CSV.

Ví hiện bằng token: 1 token = 50₫, còn sổ cái vẫn ghi bằng đồng (xem `docs/KE_HOACH_TOKEN.md`). Studio không cho lưu giá hay gói có lãi dưới mức chủ đặt, và ngừng nhận video nếu giá gốc tăng tới bằng giá bán.

Từ một video đã xong: Nối dài (cảnh mới bắt đầu từ khung hình cuối), Sửa video (tạo lại theo video cũ, vì nhà cung cấp không có chức năng sửa riêng), Tạo biến thể (điền sẵn sang trang Hàng loạt, chỉ ở trang khách), Nhân bản, Ghép video (nối 2 tới 10 đoạn thành một file bằng PyAV, tối đa 180 giây, không tốn tiền, file ghép không lưu lại). Trang báo khi video xong; có thể bật báo ngoài màn hình.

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
Mã viết SQL theo kiểu SQLite; `backend/app/db_postgres.py` dịch sang PostgreSQL khi có `STUDIO_DATABASE_URL`. Thêm hay sửa câu lệnh phải chạy được trên cả hai.

Đổi bảng: thêm một mục vào cuối `MIGRATIONS` trong `backend/app/db.py`, viết kiểu SQLite. Lúc mở, Studio tự sao lưu ra `storage/studio.v<bản cũ>.bak.db` rồi nâng SQLite hoặc PostgreSQL, mỗi bản đúng một lần, lỗi thì trở về bản cũ. Bảng mới phải ghi thêm vào `TABLES` trong `db_postgres.py`, nếu không sẽ không được sao lưu.

## Chưa thử thật
Tạo hàng loạt trả tiền, ảnh người mẫu kèm ảnh sản phẩm, ô phụ đề bản mới nhất, một lần nạp tiền thật từ đầu tới cuối, tạo video trả tiền từ bản Docker.

## Tài liệu khác
`ARCHITECTURE.md`, `ACCOUNTS.md`, `ARGOLINK_API_INTEGRATION.md`, `CONTENT_RULES.md`, `INSTALL_GUIDE.md`. Các file `PHASE_*` là báo cáo cũ.

- Số video cùng lúc (31/12/2026): 5 mỗi nguồn; mỗi khách 5, tăng 8 và 10 theo tổng tiền đã nạp (`active_tiers`). Chưa thử song song thật.

- Tên bán (31/12/2026): Muse 2.0 Plus (ArgoLink), Muse 2.0 Flash (APIMax), video tặng ghi Muse 2.0.

- Nhà cung cấp báo quá tải (429) thì video nằm chờ rồi gửi lại, không báo lỗi cho khách.

- Khách: Plus nhận ảnh người mẫu, ảnh sản phẩm; Flash và video tặng chỉ tạo từ mô tả.

- Khách đổi nhân vật theo video bằng "Theo mẫu" (Plus): ảnh nhân vật + video mẫu + prompt có `@image1`, `@video1`. Tab "Theo video" riêng đã bỏ.
- Có bản chạy trên VPS bằng Docker sau Nginx (muse.giaptex.com), cài riêng qua `compose.override.yaml`. Cách cấu hình proxy, tên miền và mã thiết lập nằm ở `docs/DOCKER.md`.
- Nhận tiền tự động qua SePay (`backend/app/bank.py`): Studio tự hỏi giao dịch, đúng mã và đúng số thì cộng ví, còn lại báo chủ. Chủ đã bật ngày 01/01/2027, chuyển thử thật đạt. File của khách không được nhắc tên SePay.
- Video của khách tự xoá nếu chủ bật: theo phút (`keep_minutes`, 2 phút tới 12 giờ) hoặc theo ngày (`keep_days`, 1 tới 90), mặc định giữ mãi. Video làm ở trang Quy trình dùng `flow_keep_minutes` và chỉ đếm khi khách không còn video đang chạy. Cách tính ở `keep_until` trong `backend/app/service.py`. Video của chủ không bị xoá. Ảnh mẫu khách tải lên chưa tự xoá.
- Link nhóm Zalo của khách (`group_url`) do chủ dán ở trang Giá và nhận tiền, để trống là ẩn.
- Gói mẫu `backend/assets/goi_mau/` (video mẫu, mẫu quy trình cho khách và ảnh của nó) tự cài khi container mở, xem `backend/app/sample_pack.py`.
- Khách có email: bắt buộc ở trang đăng ký, mỗi email một tài khoản, chưa xác minh vì Studio không gửi thư. Chủ tìm khách theo email ở trang Khách hàng. Đăng nhập vẫn bằng tên đăng nhập.
- Khách cũng có trang "Quy trình", chỉ dùng Muse 2.0 Plus, trả bằng token. Bảng dùng chung nằm ở `frontend/quytrinh.js`; khách tải file này nên không viết tên nhà cung cấp hay giá gốc vào đó.
- Giọng nói trong Quy trình: khối "Giọng nói" và ô "Giữ giọng của Cảnh X" gửi kèm file âm thanh làm giọng mẫu. Chưa kiểm chứng model thật giữ giọng tốt tới đâu.
- Chủ có trang "Quy trình" (bản thử): bảng kéo thả nối khối để làm nhiều cảnh cùng một nhân vật rồi ghép. Bấm từng cảnh, hoặc nút "Chạy" để chọn nhiều cảnh và xác nhận tổng tiền một lần. Bảng đang làm tự lưu (kèm mã video) và mẫu (không kèm video) đều nằm ở `storage/flows`, trình duyệt giữ thêm một bản.
- Chủ có trang "Dựng video" (`frontend/dungphim.js`, `dungphim-may.js`, `backend/app/edits.py`, `backend/media_worker/edit_video.py`). Dự án và bản xuất nằm trong `storage/edits`. Cách tính mốc thời gian ở trình duyệt và ở bộ xuất phải khớp nhau. Chữ được trình duyệt vẽ sẵn thành ảnh nên máy chủ không cần phông. Chưa có: nhận dạng giọng nói, keyframe, xoá nền, nhiều hàng video.
- "Video mẫu" có 4 mẫu kèm video thật của chủ; 2 mẫu dính thương hiệu và mẫu Hoạt hình đang ẩn; 6 loại còn chờ video.
- Chủ đưa video đã tạo thành mẫu bằng nút "Thêm vào mẫu" (`frontend/themmau.js`, `POST /api/admin/samples/from-job`). Cách tạo và cài đặt nằm ở cột `samples.setup`; file gốc chỉ tới khách khi chủ cho.
"""Video mẫu theo từng loại. Mô tả mẫu có sẵn; file video do chủ Studio thêm sau, chưa có thì trang nói rõ là chưa có."""
from __future__ import annotations

import json

GUIDE = "huong-dan"  # mục đặc biệt: video hướng dẫn sử dụng

# id, loại, mô tả ngắn, prompt, tỷ lệ, giây
SEED = [
    (GUIDE, "Video hướng dẫn sử dụng", "Hiện ở đầu trang Trợ giúp của khách.", "", "16:9", 4),
    ("san-pham", "Quảng cáo sản phẩm", "Xoay chậm, ánh sáng đẹp, nền tối.",
     "Cận cảnh một chai nước hoa thuỷ tinh trên mặt đá đen bóng, sản phẩm xoay chậm, dải sáng mềm lướt qua cạnh chai, giọt nước li ti trên thân chai, máy quay tiến chậm lại gần. "
     "Âm thanh: tiếng ngân nhẹ, trong. Không có lời nói.", "9:16", 4),
    ("do-an", "Đồ ăn", "Khói, tiếng xèo xèo, nhìn là thèm.",
     "Cận cảnh bát phở bò nóng, khói bốc lên trong ánh sáng ấm, đũa gắp bánh phở lên chậm rãi, hành lá và ớt tươi, máy quay hạ thấp và tiến gần. "
     "Âm thanh: tiếng nước dùng sôi nhẹ, tiếng bát đũa. Không có nhạc.", "9:16", 4),
    ("du-lich", "Du lịch, phong cảnh", "Góc máy bay từ trên cao.",
     "Toàn cảnh vịnh biển với những đảo đá vôi lúc bình minh, sương mỏng trên mặt nước, một chiếc thuyền gỗ đi chậm, máy quay bay lướt về phía trước. "
     "Âm thanh: sóng nhẹ, tiếng chim biển.", "16:9", 6),
    ("thoi-trang", "Thời trang", "Người mẫu đi giữa phố.",
     "Người mẫu nữ trưởng thành mặc áo khoác dài màu kem bước đi trên phố cổ buổi chiều, vải bay nhẹ theo gió, nắng xiên, máy quay lùi chậm theo bước chân. "
     "Âm thanh: tiếng bước chân, phố xá xa xa.", "9:16", 5),
    ("bat-dong-san", "Nhà đất, nội thất", "Lướt qua căn phòng sáng đẹp.",
     "Phòng khách hiện đại có cửa kính lớn, nắng sớm chiếu vào sàn gỗ, rèm trắng lay nhẹ, máy quay lướt chậm từ cửa vào giữa phòng. "
     "Âm thanh: yên tĩnh, tiếng chim ngoài vườn.", "16:9", 6),
    ("hoat-hinh", "Hoạt hình", "Nét vẽ 2D, màu tươi.",
     "Hoạt hình 2D nét sạch, một chú cáo nhỏ quàng khăn đỏ chạy qua đồi cỏ, lá vàng bay theo gió, màu tươi, máy quay lia theo. "
     "Âm thanh: gió nhẹ, tiếng lá xào xạc.", "16:9", 5),
    ("thu-cung", "Thú cưng", "Dễ thương, đời thường.",
     "Một chú mèo con lông vàng nằm bên cửa sổ nắng, vươn vai rồi nhìn về phía máy quay, bụi li ti trong nắng, cận cảnh, nền mờ. "
     "Âm thanh: tiếng mèo kêu khẽ.", "1:1", 4),
    ("dien-anh", "Điện ảnh", "Như một cảnh phim.",
     "Một người đàn ông cầm ô đứng dưới mưa đêm, đèn neon phản chiếu trên mặt đường ướt, khói mỏng, máy quay tiến chậm lại gần, phong cách phim. "
     "Âm thanh: mưa rơi, xe chạy xa xa. Không có nhạc.", "16:9", 6),
]

TABLE = """
CREATE TABLE IF NOT EXISTS samples (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', prompt TEXT NOT NULL DEFAULT '',
    ratio TEXT NOT NULL DEFAULT '16:9', duration INTEGER NOT NULL DEFAULT 4, position INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0, video_at REAL
);
"""


def seed(con) -> None:
    if not con.execute("SELECT 1 FROM samples").fetchone():
        con.executemany("INSERT INTO samples (id, title, note, prompt, ratio, duration, position) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [(*row, n) for n, row in enumerate(SEED)])


def setup_of(row) -> dict:
    return json.loads(row["setup"] or "{}")


def public(row, folder, uploads) -> dict:
    """setup: cách tạo và cài đặt của video gốc. None với mẫu cũ, khi đó trang tự đoán từ mô tả. File gốc chỉ đưa ra khi chủ cho dùng và còn đủ."""
    setup = setup_of(row)
    if setup:
        files = setup.pop("files")
        setup["need"] = {t: sum(f["type"] == t for f in files) for t in ("image", "video", "audio")}
        setup["files"] = files if setup["share"] and all((uploads / f["name"]).is_file() for f in files) else []
    ready = row["video_at"] is not None and (folder / f"{row['id']}.mp4").is_file()
    return {**{k: row[k] for k in ("id", "title", "note", "prompt", "ratio", "duration")}, "hidden": bool(row["hidden"]), "is_guide": row["id"] == GUIDE, "setup": setup or None,
            "video_url": f"/media/samples/{row['id']}?v={int(row['video_at'])}" if ready else None}

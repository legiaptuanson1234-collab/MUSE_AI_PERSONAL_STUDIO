"""Gói mẫu đi kèm mã nguồn: video mẫu và mẫu quy trình của chủ, để máy mới (VPS) có sẵn mà không phải chép tay.

Mỗi video mẫu chỉ cài một lần. Chủ sửa hay xoá ở máy đó rồi thì lần mở sau không bị cài đè hay cài lại.
Mẫu quy trình đọc thẳng từ gói, chỉ xem; người dùng mở ra là có bản riêng trong trình duyệt của họ."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
import uuid
from pathlib import Path

from . import samples

log = logging.getLogger("studio")
FOLDER = Path(__file__).resolve().parents[1] / "assets" / "goi_mau"
FILE = re.compile(r"[0-9a-f]{32}\.[a-z0-9]{3,4}")
FIELDS = ("title", "note", "prompt", "ratio", "duration", "hidden", "position")


def copy(source: Path, target: Path) -> None:
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.parent / f"{uuid.uuid4().hex}.tmp"
    shutil.copyfile(source, partial)
    os.replace(partial, target)


def _sample(db, paths, item: dict) -> None:
    source, target = FOLDER / "video" / f"{item['id']}.mp4", paths.samples / f"{item['id']}.mp4"
    with db.connect() as con:
        row = con.execute("SELECT * FROM samples WHERE id = ?", (item["id"],)).fetchone()
    original = {s[0]: s[1:] for s in samples.SEED}.get(item["id"])
    if row and (row["video_at"] or row["hidden"] or target.exists() or original is None
                or tuple(row[k] for k in ("title", "note", "prompt", "ratio", "duration")) != tuple(original)):
        return  # chủ đã sửa mục này trên máy này
    if item["video"]:
        copy(source, target)
    values = {**{k: item[k] for k in FIELDS}, "hidden": int(item["hidden"]), "video_at": time.time() if item["video"] else None, "id": item["id"]}
    with db.connect() as con:
        if row:
            con.execute(f"UPDATE samples SET {', '.join(f'{k} = :{k}' for k in values if k != 'id')} WHERE id = :id", values)
        else:
            con.execute(f"INSERT INTO samples ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})", values)


def flows(paths) -> list[dict]:
    """Mẫu quy trình cho chủ và khách mở xem, kèm video kết quả. Thiếu file nào thì chưa hiện mẫu đó."""
    found = []
    for source in sorted((FOLDER / "quy_trinh").glob("*.json")):
        text = source.read_text(encoding="utf-8")
        if all((paths.uploads / name).is_file() for name in FILE.findall(text)):
            found.append(json.loads(text))
    return found


def install(db, paths) -> list[str]:
    """Trả về những món vừa xử lý. Một món lỗi thì bỏ qua và thử lại lần mở sau, không chặn Studio mở."""
    for file in (FOLDER / "tep").iterdir():  # ảnh và video của mẫu quy trình: khách tạo video từ mẫu thì cần các file này
        copy(file, paths.uploads / file.name)
    done, new = set(db.settings()["pack_done"]), []
    work = [(f"mau:{i['id']}", lambda i=i: _sample(db, paths, i)) for i in json.loads((FOLDER / "mau.json").read_text(encoding="utf-8"))]
    for name, job in work:
        if name in done:
            continue
        try:
            job()
        except Exception:
            log.exception("Chưa cài được mẫu %s", name)
            continue
        new.append(name)
    if new:
        db.save_settings({"pack_done": sorted(done | set(new))})
    return new

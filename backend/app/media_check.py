"""Kiểm tra MP4 tải từ cloud: giải mã thật bằng PyAV nếu máy có, nếu không thì chỉ đọc cấu trúc file."""
from __future__ import annotations

import json
import struct
import subprocess
from pathlib import Path

from . import config

SCRIPT = config.ROOT / "backend" / "media_worker" / "inspect_video.py"
SILENT_DB = -60.0  # đỉnh âm lượng dưới mức này thì tai không nghe thấy


class BadVideo(Exception):
    pass


def inspect(path: Path, thumbnail: Path | None = None, python: Path = config.WAN_PYTHON) -> dict:
    """Trả về video, audio và decoded. Ném BadVideo nếu file không phải video xem được."""
    boxes = structure(path)
    if not python.is_file():
        return {"decoded": False, "note": "Máy không có PyAV nên chỉ kiểm tra được cấu trúc file, chưa giải mã.", **boxes}
    try:
        run = subprocess.run([str(python), "-I", str(SCRIPT), str(path), *([str(thumbnail)] if thumbnail else [])],
                             capture_output=True, timeout=300, stdin=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"decoded": False, "note": f"Chưa giải mã được ({type(exc).__name__}), chỉ kiểm tra cấu trúc file.", **boxes}
    if run.returncode:
        problem = run.stderr.decode("utf-8", "replace").strip().splitlines()
        if problem and "ModuleNotFoundError" in problem[-1]:
            return {"decoded": False, "note": "Máy không có PyAV nên chỉ kiểm tra được cấu trúc file, chưa giải mã.", **boxes}
        raise BadVideo(f"Không giải mã được video: {problem[-1][:200] if problem else 'không rõ lý do'}")
    found = json.loads(run.stdout)
    if not found["video"] or not found["video"]["frames"]:
        raise BadVideo("File tải về không có hình.")
    return {"decoded": True, "note": "", **found}


def structure(path: Path) -> dict:
    """Đọc các hộp MP4: có đủ moov, mdat, và có đường hình, đường tiếng hay không."""
    size = path.stat().st_size
    kinds, data, start = [], False, b""
    with open(path, "rb") as f:
        at = 0
        while at + 8 <= size:
            f.seek(at)
            length, name = struct.unpack(">I4s", f.read(8))
            if length == 1:
                length = struct.unpack(">Q", f.read(8))[0]
            elif length == 0:
                length = size - at
            if length < 8 or at + length > size:
                raise BadVideo("File MP4 bị cắt cụt hoặc hỏng.")
            start = start or name
            if name == b"moov" and length < 64 * 1024 * 1024:
                f.seek(at)
                moov = f.read(length)
                pos = 0
                while (pos := moov.find(b"hdlr", pos)) >= 0:
                    kinds.append(moov[pos + 12:pos + 16])
                    pos += 4
            data = data or name == b"mdat"
            at += length
    if start != b"ftyp" or not data or b"vide" not in kinds:
        raise BadVideo("File tải về không phải MP4 có hình.")
    return {"video": {}, "audio": {} if b"soun" in kinds else None}

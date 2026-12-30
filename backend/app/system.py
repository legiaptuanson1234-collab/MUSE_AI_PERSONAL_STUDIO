"""Thông tin máy và dung lượng lưu trữ, chỉ đọc."""
from __future__ import annotations

import ctypes
import shutil
from pathlib import Path


class _Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in ("total", "available", "page_total", "page_free", "v_total", "v_free", "extended")]


def memory() -> dict:
    state = _Memory(length=ctypes.sizeof(_Memory))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
        return {"available": False}
    return {"available": True, "total_gb": round(state.total / 1024 ** 3, 1), "free_gb": round(state.available / 1024 ** 3, 1)}


def folder(path: Path) -> dict:
    files = [f.stat().st_size for f in path.rglob("*") if f.is_file()] if path.is_dir() else []
    return {"files": len(files), "bytes": sum(files)}


def storage(paths) -> dict:
    disk = shutil.disk_usage(paths.storage)
    return {"path": str(paths.storage), "videos_path": str(paths.videos), "videos": folder(paths.videos),
            "trash": folder(paths.trash), "uploads": folder(paths.uploads),
            "database_bytes": sum(f.stat().st_size for f in paths.storage.glob("studio*.db*")),
            "disk_free_bytes": disk.free, "disk_total_bytes": disk.total}

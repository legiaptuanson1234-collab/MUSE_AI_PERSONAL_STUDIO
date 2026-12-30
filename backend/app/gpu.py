"""VRAM của cả GPU, đọc bằng nvidia-smi (chỉ đọc, chạy trên máy).

Con số này gồm mọi chương trình. Nó khác với phần PyTorch giữ (reserved) và phần tensor đang
dùng thật (allocated); hai số đó chỉ có trong tiến trình Wan và do worker báo về.
"""
from __future__ import annotations

import subprocess
import threading
import time

_lock = threading.Lock()
_cache: tuple[float, dict] = (0.0, {})
FIELDS = "name,memory.total,memory.used,utilization.gpu,temperature.gpu"


def read(max_age: float = 2.0) -> dict:
    """Trả về {"available": False} nếu máy không có nvidia-smi hoặc nó không trả lời."""
    global _cache
    with _lock:
        if time.time() - _cache[0] < max_age:
            return _cache[1]
        try:
            text = subprocess.run(
                ["nvidia-smi", f"--query-gpu={FIELDS}", "--format=csv,noheader,nounits"], capture_output=True,
                text=True, timeout=5, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            name, total, used, util, temp = [v.strip() for v in text.splitlines()[0].split(",")]
            value = {"available": True, "name": name, "total_gb": round(int(total) / 1024, 2),
                     "used_gb": round(int(used) / 1024, 2), "utilization": int(util), "temperature": int(temp)}
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            value = {"available": False}
        _cache = (time.time(), value)
        return value

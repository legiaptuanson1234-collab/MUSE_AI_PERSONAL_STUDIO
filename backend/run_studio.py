"""Khởi động Studio trên 127.0.0.1 và mở trình duyệt."""
from __future__ import annotations

import json
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

HOST = "127.0.0.1"
FIRST_PORT = int(os.environ.get("STUDIO_PORT", 8765))


def is_studio(port: int) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{HOST}:{port}/api/health", timeout=2) as r:
            return json.load(r).get("app") == "muse-ai-personal-studio"
    except (OSError, ValueError):
        return False


def is_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind((HOST, port))
            return True
        except OSError:
            return False


def open_browser(url: str) -> None:
    if not os.environ.get("STUDIO_NO_BROWSER"):
        webbrowser.open(url)


def open_when_ready(port: int) -> None:
    for _ in range(60):
        if is_studio(port):
            open_browser(f"http://{HOST}:{port}/")
            return
        time.sleep(0.25)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    port = None
    for candidate in range(FIRST_PORT, FIRST_PORT + 10):
        if is_free(candidate):
            port = port or candidate
        elif is_studio(candidate):
            print(f"Studio đang chạy sẵn: http://{HOST}:{candidate}/")
            open_browser(f"http://{HOST}:{candidate}/")
            return 0
    if port is None:
        print(f"Không còn cổng trống từ {FIRST_PORT} đến {FIRST_PORT + 9}.")
        return 1

    import uvicorn

    from app import config
    from app.main import create_app

    # Lỗi cũng được ghi ra file để xem lại sau khi đã đóng cửa sổ.
    folder = config.default_paths().storage / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / "studio.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().addHandler(logging.StreamHandler())

    print("MUSE AI PERSONAL STUDIO - chạy trên máy này, không tự gửi yêu cầu trả tiền")
    print(f"Địa chỉ: http://{HOST}:{port}/")
    print("Để tắt: đóng cửa sổ này hoặc nhấn Ctrl+C. Video Wan đang tạo dở sẽ dừng theo.")
    threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    uvicorn.run(create_app(), host=HOST, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())

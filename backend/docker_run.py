"""Khởi động Studio trong container Docker. Trên Windows vẫn dùng run_studio.py."""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn

from app import config, sample_pack
from app.main import create_app


def main() -> None:
    os.environ["STUDIO_IN_DOCKER"] = "1"  # nghe ở 0.0.0.0, nên chưa có chủ mà không đặt STUDIO_LOCAL_ONLY=1 thì phải có mã thiết lập
    folder = config.default_paths().storage / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / "studio.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().addHandler(logging.StreamHandler())
    app = create_app()
    try:
        sample_pack.install(app.state.studio.db, app.state.studio.paths)
    except Exception:
        logging.getLogger("studio").exception("Chưa cài được gói mẫu")
    # 0.0.0.0 là bên trong container. Máy thật chỉ mở cổng ở 127.0.0.1, xem compose.yaml.
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="warning")


if __name__ == "__main__":
    main()

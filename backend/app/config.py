"""Hằng số và đường dẫn của Studio."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT / "frontend"
SAMPLES_DIR = ROOT / "backend" / "assets" / "samples"

PHASE = "06"

# Khoá API thật. Đây là hằng số trong mã, không phải cài đặt: giao diện, SQLite và biến
# môi trường đều không mở được. Chỉ đổi khi có phê duyệt riêng cho API trả tiền.
REAL_API_LOCKED = True
# API đã được duyệt riêng (Phase 06). Vẫn phải qua mọi cổng khác: key, kết nối, tự bật, xác nhận giá.
# apimax: chủ yêu cầu ngày 31/12/2026, khách chỉ dùng được khi chủ bật lite_open.
UNLOCKED_APIS = frozenset({"argolink", "apimax"})
FIRST_TEST_LIMIT_USD = 0.04  # trần chi phí của video ArgoLink đầu tiên


def api_locked(provider_id: str) -> bool:
    return REAL_API_LOCKED and provider_id not in UNLOCKED_APIS


RATIOS = ("16:9", "9:16", "1:1", "4:3", "3:4")
DURATIONS = (5, 8, 10, 15)
MODES = ("text_to_video", "image_to_video")
JOB_MODES = (*MODES, "reference_to_video")
JOB_RATIOS = (*RATIOS, "21:9", "adaptive")  # mọi tỷ lệ mà ít nhất một nhà cung cấp có

MAX_PROMPT_CHARS = 10000
MAX_IMAGES = 10
MAX_BATCH = 50  # số tác vụ thêm vào hàng đợi trong một lần
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_BULK = 30  # số video chưa xong của một khách khi tạo hàng loạt
MAX_JOIN, MAX_JOIN_SECONDS = 10, 180  # số đoạn và tổng số giây khi ghép video
TOKEN_VND = 50  # 1 token = 50₫. Sổ cái ghi bằng đồng, token chỉ để hiển thị: đổi số này là đổi số token khách đang thấy trong ví
MAX_REF_IMAGES = 20  # chỉ ArgoLink; các nhà cung cấp khác vẫn theo max_images của mình

# Wan 2.2 chạy local. Studio chỉ đọc các thư mục này, không tải và không ghi vào đó.
WAN_COMFY_DIR = Path(os.environ.get("STUDIO_WAN_COMFY_DIR") or "D:/AICR/ComfyUI_repo")
WAN_PYTHON = Path(os.environ.get("STUDIO_WAN_PYTHON") or "D:/AICR/ComfyUI/venv/Scripts/python.exe")


@dataclass(frozen=True)
class Paths:
    storage: Path

    @property
    def db(self) -> Path:
        return self.storage / "studio.db"

    @property
    def videos(self) -> Path:
        return self.storage / "videos"

    @property
    def trash(self) -> Path:
        """Video đã xoá khỏi thư viện nhưng còn khôi phục được."""
        return self.storage / "trash"

    @property
    def thumbs(self) -> Path:
        return self.storage / "thumbs"

    @property
    def uploads(self) -> Path:
        return self.storage / "uploads"

    @property
    def samples(self) -> Path:
        """Video mẫu và ảnh QR do chủ Studio tải lên."""
        return self.storage / "samples"

    @property
    def flows(self) -> Path:
        """Mẫu quy trình của chủ, mỗi mẫu một file JSON."""
        return self.storage / "flows"

    @property
    def edits(self) -> Path:
        """Dự án của trang Dựng video và các bản đã xuất."""
        return self.storage / "edits"

    def ensure(self) -> None:
        for folder in (self.storage, self.videos, self.uploads, self.trash, self.thumbs, self.samples, self.flows, self.edits):
            folder.mkdir(parents=True, exist_ok=True)


def default_paths() -> Paths:
    # STUDIO_STORAGE chỉ để kiểm thử, tránh đụng vào dữ liệu thật của người dùng.
    return Paths(Path(os.environ.get("STUDIO_STORAGE") or ROOT / "storage"))


def allowed_hosts() -> list[str]:
    """Tên máy được nhận. Mặc định chỉ máy này; STUDIO_ALLOWED_HOSTS thêm tên miền khi chạy sau proxy."""
    extra = (h.strip() for h in os.environ.get("STUDIO_ALLOWED_HOSTS", "").split(","))
    return ["127.0.0.1", "localhost", *(h for h in extra if h)]


def public() -> bool:
    """Người ngoài có thể mở được Studio này không. Bản Windows không đặt biến nào nên luôn là không."""
    return os.environ.get("STUDIO_LOCAL_ONLY") != "1" and (
        len(allowed_hosts()) > 2 or bool(os.environ.get("STUDIO_SETUP_TOKEN")) or os.environ.get("STUDIO_IN_DOCKER") == "1")

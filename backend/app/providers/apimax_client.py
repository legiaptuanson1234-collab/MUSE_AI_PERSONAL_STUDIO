"""Lớp HTTP của APIMax. Dùng lại đường ra mạng của argolink_client, chỉ khác địa chỉ và cách đóng gói.

Câu trả lời được đổi về cùng dạng với ArgoLink để CloudRunner đọc được cả hai. Tài liệu đọc ngày 31/12/2026.
APIMax KHÔNG có mã chống trùng: không có câu trả lời thì tuyệt đối không được gửi lại yêu cầu tạo.
"""
from __future__ import annotations

import json
import math
import uuid
from pathlib import Path

from .argolink_client import ApiError, ArgoLinkClient

MODEL = "muse-video-2"
FIELD = {"images": "input_reference", "videos": "videos", "audios": "audios"}
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".mp4": "video/mp4", ".mov": "video/quicktime", ".wav": "audio/wav", ".mp3": "audio/mpeg"}
STATUS = {"queued": "pending", "in_progress": "pending", "completed": "done", "failed": "failed"}


def as_number(value) -> float | None:
    """Số, hoặc chữ chứa số như "8" (tài liệu ghi seconds theo cả hai kiểu)."""
    try:
        found = float(value) if not isinstance(value, bool) else math.nan
    except (TypeError, ValueError):
        return None
    return found if math.isfinite(found) else None


class ApiMaxClient(ArgoLinkClient):
    home = "https://api.apimax.ai"
    name = "APIMax"

    def __init__(self, base_url: str = home, timeout: float = 30, create_timeout: float = 300):
        super().__init__(base_url, timeout, create_timeout)
        self.folder: Path | None = None  # thư mục chứa file tham chiếu, provider đặt

    def balance(self, key: str) -> dict:
        return self._json("GET", "/v1/usage", key)[0]

    def catalog(self, page: int) -> dict:
        raise NotImplementedError("APIMax không có địa chỉ đọc giá.")

    def upload(self, key: str, kind: str, content_type: str, path: Path) -> str:
        """APIMax nhận file cùng lúc với yêu cầu tạo, nên ở bước này chưa gửi gì."""
        return path.name

    def create_video(self, key: str, payload: dict, idempotency_key: str) -> tuple[dict, str]:
        fields = {k: v for k, v in payload.items() if k != "files"}
        files = payload.get("files") or {}
        if files:
            body, content_type = self._form(fields, files)
        else:
            body, content_type = json.dumps(fields, ensure_ascii=False).encode(), "application/json"
        data, trace = self._json("POST", "/v1/videos", key, timeout=self.create_timeout, raw=(body, content_type))
        return {"request_id": data.get("id")}, trace

    def _form(self, fields: dict, files: dict[str, list[str]]) -> tuple[bytes, str]:
        edge = f"studio-{uuid.uuid4().hex}"
        parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
        for kind, names in files.items():
            for name in names:
                path = self.folder / Path(name).name
                parts += [f'--{edge}\r\nContent-Disposition: form-data; name="{FIELD[kind]}"; filename="{path.name}"\r\n'
                          f"Content-Type: {TYPES[path.suffix]}\r\n\r\n".encode(), path.read_bytes(), b"\r\n"]
        return b"".join([*parts, f"--{edge}--\r\n".encode()]), f"multipart/form-data; boundary={edge}"

    def video(self, key: str, request_id: str) -> dict:
        try:
            data = self._json("GET", f"/v1/videos/{request_id}", key)[0]
        except ApiError as exc:
            if exc.code == "task_not_exist":
                exc.status = 404
            raise
        seconds = as_number(data.get("seconds"))
        return {"status": STATUS.get(data.get("status")), "progress": as_number(data.get("progress")), "error": data.get("error"),
                "usage": {"billed_seconds": seconds, "output_seconds": seconds}}

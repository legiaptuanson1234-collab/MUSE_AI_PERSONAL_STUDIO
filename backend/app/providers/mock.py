"""MockProvider: mô phỏng API tạo video. Không mạng, không AI, không chi phí."""
from __future__ import annotations

import os
import random
import shutil
import time
import uuid
from pathlib import Path

from ..config import SAMPLES_DIR
from .base import Capabilities, ProviderError, ProviderInfo, ProviderStatus, VideoProvider, VideoRequest

OUTCOMES = ("success", "fail", "random")
RANDOM_FAIL_RATE = 0.3
QUEUE_SHARE = 0.12
FAIL_AT = 0.65


class MockProvider(VideoProvider):
    info = ProviderInfo(
        id="mock",
        name="Demo (Mock)",
        description="Mô phỏng ngay trên máy. Trả về video mẫu, không dùng AI và không gọi mạng.",
        is_real_api=False,
        usd_per_second=0.0,
        is_demo=True,
    )

    def __init__(self, seconds: float | None = None, samples: Path = SAMPLES_DIR):
        self.seconds = seconds if seconds is not None else float(os.environ.get("STUDIO_MOCK_SECONDS", 12))
        self.samples = samples

    def capabilities(self) -> Capabilities:
        # Video mẫu đã render sẵn ở đúng một cỡ cho mỗi tỷ lệ; không có bước nào để báo.
        return Capabilities()

    def create(self, request: VideoRequest) -> str:
        outcome = request.options.get("mock_outcome", "success")
        if outcome not in OUTCOMES:
            raise ProviderError(f"Kết quả mô phỏng không hợp lệ: {outcome}")
        if outcome == "random":
            outcome = "fail" if random.random() < RANDOM_FAIL_RATE else "success"
        # Mã tác vụ chứa đủ thông tin để tính lại trạng thái, nên tắt mở ứng dụng
        # không làm mất tác vụ đang chạy.
        return f"mock-{int(time.time() * 1000)}-{int(self.seconds * 1000)}-{outcome}-{uuid.uuid4().hex[:8]}"

    def get_status(self, provider_job_id: str) -> ProviderStatus:
        try:
            _, started, total, outcome, _ = provider_job_id.split("-")
            done = (time.time() * 1000 - int(started)) / max(int(total), 1)
        except ValueError:
            raise ProviderError("Mã tác vụ mô phỏng không hợp lệ.") from None
        if outcome == "fail" and done >= FAIL_AT:
            return ProviderStatus("failed", error="Lỗi mô phỏng: bạn đã chọn kết quả thất bại hoặc ngẫu nhiên. Không có request nào được gửi đi.")
        if done >= 1:
            return ProviderStatus("completed", 100)
        if done < QUEUE_SHARE:
            return ProviderStatus("waiting", 0)
        return ProviderStatus("processing", max(1, min(99, int(done * 100))), stage="Đang mô phỏng")

    def download(self, provider_job_id: str, request: VideoRequest, target: Path) -> None:
        source = self.samples / f"sample_{request.ratio.replace(':', 'x')}_{request.duration}s.mp4"
        if not source.is_file():
            raise ProviderError(f"Thiếu video mẫu {source.name}.")
        shutil.copyfile(source, target)

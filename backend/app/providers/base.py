"""Hợp đồng chung cho mọi nhà cung cấp video.

Phần còn lại của backend chỉ biết tới các kiểu trong file này. Thêm nhà cung cấp mới là
viết một lớp con của VideoProvider rồi đăng ký trong registry.py.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from ..config import DURATIONS, MAX_IMAGES, MODES, RATIOS

ProviderState = Literal["waiting", "processing", "completed", "failed"]


class ProviderError(Exception):
    """Lỗi có thông báo hiển thị được cho người dùng."""


class Unsupported(ProviderError):
    """Nhà cung cấp không hỗ trợ tuỳ chọn đã chọn."""


class ProviderLocked(ProviderError):
    """Nhà cung cấp dùng API thật, đang bị khoá."""


class EnvironmentProblem(ProviderError):
    """Máy chưa đủ điều kiện (thiếu file, ổ đĩa...). Tác vụ sau cũng sẽ lỗi như vậy."""


class CostNotConfirmed(ProviderError):
    """Tác vụ mất tiền nhưng người dùng chưa xác nhận mức chi phí."""


@dataclass(frozen=True)
class VideoRequest:
    mode: str
    prompt: str
    ratio: str
    duration: int
    images: tuple[Path, ...] = ()
    # Tuỳ chọn riêng của từng nhà cung cấp, ví dụ kết quả mô phỏng của mock.
    options: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderStatus:
    state: ProviderState
    # None khi nhà cung cấp không báo phần trăm (Muse API chỉ trả 0 rồi 100).
    progress: int | None = None
    error: str | None = None
    # Mô tả việc đang làm, ví dụ "Đang tạo hình: bước 3/30".
    stage: str | None = None
    # Khoá của bước đang làm, lấy từ Capabilities.stages. None nếu không biết chắc.
    stage_key: str | None = None
    # Thông tin thật của video khi completed: model, kích thước, số khung, thời gian...
    metadata: dict = field(default_factory=dict)
    # Số đo VRAM thật: before, now, peak, after. Chỉ provider chạy trên GPU của máy mới có.
    vram: dict | None = None
    # True nếu lỗi do máy (thiếu VRAM, RAM, GPU) nên tác vụ kế tiếp nhiều khả năng cũng lỗi.
    environment_error: bool = False


@dataclass(frozen=True)
class Capabilities:
    """Những gì nhà cung cấp thật sự làm được. Giao diện chỉ hiện các tuỳ chọn có ở đây."""
    qualities: dict[str, dict] = field(default_factory=dict)  # khoá -> label, steps, minutes theo thời lượng
    resolutions: dict[str, tuple[int, int]] = field(default_factory=dict)  # tỷ lệ -> khung gốc của model
    seed: bool = False
    negative_prompt: bool = False
    default_negative_prompt: str = ""
    audio: bool = False
    upscale: bool = False
    modes: tuple[str, ...] = MODES
    # Các bước theo thứ tự mà provider báo được. Rỗng nếu nó không báo.
    stages: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    name: str
    description: str
    # True nếu tạo video sẽ gửi request ra ngoài và có thể mất tiền.
    is_real_api: bool
    # Giá niêm yết mỗi giây, USD. 0 nếu miễn phí, None nếu chưa biết giá.
    usd_per_second: float | None
    fee_note: str = ""
    docs_url: str = ""
    # True nếu kết quả chỉ là mô phỏng.
    is_demo: bool = False
    ratios: tuple[str, ...] = RATIOS
    durations: tuple[int, ...] = DURATIONS
    max_images: int = MAX_IMAGES
    # Điều người dùng cần biết trước khi bấm Generate.
    limits_note: str = ""
    max_parallel: int = 2
    # Khoảng cách tối thiểu giữa hai lần hỏi trạng thái. API cloud nên để 10-20 giây.
    poll_seconds: float = 0

    @property
    def kind(self) -> Literal["demo", "local", "cloud"]:
        return "cloud" if self.is_real_api else "demo" if self.is_demo else "local"


class VideoProvider(ABC):
    info: ProviderInfo
    # False nếu mới chỉ có tên và giá, chưa có mã kết nối.
    integrated = True
    # True nếu nhà cung cấp có vòng xử lý riêng; hàng đợi chung không được đụng tới tác vụ của nó.
    runs_itself = False

    def locked_reason(self) -> str | None:
        """Điều còn thiếu khiến API không thể được gọi, ví dụ chưa có key."""
        return None

    def capabilities(self) -> Capabilities:
        return Capabilities()

    def balance_usd(self) -> float | None:
        """Số dư tài khoản. None nghĩa là không có hoặc không đọc được; không bao giờ đoán."""
        return None

    def unavailable_reason(self) -> str | None:
        """None nếu dùng được, ngược lại là lý do."""
        return None

    def check(self, request: VideoRequest) -> None:
        """Từ chối rõ ràng thứ không hỗ trợ, thay vì lặng lẽ bỏ qua."""
        i = self.info
        if request.mode not in self.capabilities().modes:
            raise Unsupported(f"{i.name} không hỗ trợ chế độ này.")
        if request.ratio not in i.ratios:
            raise Unsupported(f"{i.name} không hỗ trợ tỷ lệ {request.ratio}.")
        if request.duration not in i.durations:
            raise Unsupported(f"{i.name} không hỗ trợ {request.duration} giây. "
                              f"Chỉ có: {', '.join(map(str, i.durations))} giây.")
        if len(request.images) > i.max_images:
            raise Unsupported(f"{i.name} chỉ dùng được {i.max_images} ảnh, bạn đã chọn {len(request.images)}.")
        can = self.capabilities()
        if request.options.get("seed") is not None and not can.seed:
            raise Unsupported(f"{i.name} không hỗ trợ chọn seed.")
        if any(request.options.get(k) for k in ("ref_videos", "ref_audios")) and "reference_to_video" not in can.modes:
            raise Unsupported(f"{i.name} không hỗ trợ video hoặc âm thanh tham chiếu.")
        if request.options.get("negative_prompt") and not can.negative_prompt:
            raise Unsupported(f"{i.name} không hỗ trợ negative prompt.")

    def upcoming(self, prompts: list[str]) -> None:
        """Prompt của các tác vụ đang chờ, gọi ngay trước create(). Dùng để chuẩn bị trước nếu muốn."""

    def cancel(self, provider_job_id: str) -> None:
        """Dừng tác vụ đang chạy. Mặc định không có gì để dừng."""

    def cleanup(self, provider_job_id: str) -> None:
        """Dọn file tạm sau khi video đã được lưu và ghi vào lịch sử."""

    def shutdown(self) -> None:
        """Studio đang tắt."""

    def estimate_cost(self, duration: int) -> float | None:
        if self.info.usd_per_second is None:
            return None
        return round(self.info.usd_per_second * duration, 4)

    @abstractmethod
    def create(self, request: VideoRequest) -> str:
        """Gửi yêu cầu, trả về mã tác vụ phía nhà cung cấp."""

    @abstractmethod
    def get_status(self, provider_job_id: str) -> ProviderStatus:
        """Trạng thái hiện tại. Phải gọi lại được sau khi ứng dụng khởi động lại."""

    @abstractmethod
    def download(self, provider_job_id: str, request: VideoRequest, target: Path) -> None:
        """Ghi MP4 đã hoàn thành vào target."""

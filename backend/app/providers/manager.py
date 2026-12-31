"""Provider Manager: nơi duy nhất quyết định một nhà cung cấp có được dùng hay không.

Ba loại nhà cung cấp:
  demo   video mẫu, không AI, không mạng
  local  chạy trên máy này, không mất tiền (Wan)
  cloud  gửi request ra ngoài và có thể mất tiền

Demo và local chỉ cần cài đặt đủ. Cloud phải qua đủ các cổng dưới đây, thiếu một cổng là từ
chối: khoá trong mã, đã tích hợp, có khoá truy cập, người dùng đã bật, đã xác nhận chi phí của
từng tác vụ, và còn trong ngân sách. Khoá trong mã
chỉ mở cho ArgoLink (Phase 06) và APIMax (chủ yêu cầu ngày 31/12/2026, chỉ chủ dùng).
"""
from __future__ import annotations

from typing import Protocol

from .. import config
from ..db import Database, day_start, month_start
from .base import CostNotConfirmed, EnvironmentProblem, ProviderError, ProviderLocked, VideoProvider
from .registry import usable


def usd(value: float) -> str:
    """Giá vài xu cần thêm chữ số, nếu không 0,03024 sẽ thành 0,03."""
    return f"{value:.2f} USD" if value == 0 or value >= 0.1 else f"{value:.5f} USD"


class BudgetExceeded(Exception):
    pass


class CredentialSource(Protocol):
    """Nơi lấy khoá API. Khoá không bao giờ nằm trong mã nguồn, SQLite hay phản hồi HTTP."""

    def has(self, provider_id: str) -> bool: ...


class NoCredentials:
    """Mặc định khi không truyền vào nơi cất khoá nào: không API nào có khoá."""

    def has(self, provider_id: str) -> bool:
        return False


class ProviderManager:
    def __init__(self, providers: dict[str, VideoProvider], db: Database, credentials: CredentialSource | None = None):
        self.providers = providers
        self.db = db
        self.credentials = credentials or NoCredentials()

    # --- Quyền sử dụng -----------------------------------------------------------

    def blockers(self, provider: VideoProvider) -> list[str]:
        """Những điều còn thiếu để dùng được, theo thứ tự cần xử lý."""
        info = provider.info
        if info.kind != "cloud":
            reason = provider.unavailable_reason()
            return [reason] if reason else []
        missing = []
        if config.api_locked(info.id):
            missing.append(f"API trả tiền đang khoá trong mã ở Phase {config.PHASE}")
        if not provider.integrated:
            missing.append("Chưa viết phần kết nối")
        if not self.credentials.has(info.id):
            missing.append("Chưa có khoá API")
        elif provider.integrated and (reason := provider.unavailable_reason()):
            missing.append(reason.rstrip("."))
        if info.id not in self.db.settings()["enabled_cloud"]:
            missing.append("Bạn chưa bật")
        return missing

    def status(self, provider: VideoProvider) -> str:
        """ready, unavailable (local thiếu file) hoặc not_configured (cloud). Không bao giờ đoán là đã kết nối."""
        if hasattr(provider, "state"):
            return provider.state(provider.info.id in self.db.settings()["enabled_cloud"])
        if not self.blockers(provider):
            return "ready"
        return "not_configured" if provider.info.kind == "cloud" else "unavailable"

    def for_new_job(self, provider_id: str) -> VideoProvider:
        provider = usable(self.providers, provider_id)
        if missing := self.blockers(provider):
            if provider.info.kind == "cloud":
                raise ProviderLocked(f"Chưa dùng được {provider.info.name}: {'; '.join(missing)}.")
            raise EnvironmentProblem(missing[0])
        return provider

    def for_running_job(self, provider_id: str) -> VideoProvider:
        # Không hỏi lại "đã bật chưa": tắt một API không được làm mất video đã trả tiền.
        return usable(self.providers, provider_id)

    def may_call(self, provider_id: str | None) -> bool:
        """Đã mở khoá, có key và người dùng đã bật: được phép đọc giá và số dư trước khi xét các cổng còn lại."""
        return (provider_id in self.db.settings()["enabled_cloud"] and self.credentials.has(provider_id)
                and not config.api_locked(provider_id))

    def set_cloud_enabled(self, provider_id: str, enabled: bool) -> None:
        provider = self.providers.get(provider_id)
        if provider is None or provider.info.kind != "cloud":
            raise ProviderError("Chỉ API trả tiền mới cần bật hoặc tắt.")
        now = set(self.db.settings()["enabled_cloud"]) - {provider_id}
        if enabled:
            usable(self.providers, provider_id)
            missing = [m for m in self.blockers(provider) if m != "Bạn chưa bật"]
            if missing:
                raise ProviderLocked(f"Chưa bật được {provider.info.name}: {'; '.join(missing)}.")
            now.add(provider_id)
        self.db.save_settings({"enabled_cloud": sorted(now)})

    # --- Chi phí -----------------------------------------------------------------

    def reference_cost(self, provider: VideoProvider, duration: int, settings: dict) -> float:
        """Chi phí dự kiến. Với Demo và local là giá nếu dùng API thật, không phải tiền bị trừ."""
        if provider.info.kind != "cloud":
            provider = self.providers[settings["reference_provider"]]
        cost = provider.estimate_cost(duration)
        if cost is None:
            raise ProviderError(f"Chưa biết giá của {provider.info.name} nên không tạo được.")
        return cost

    def authorize(self, provider: VideoProvider, costs: list[float], confirmed: list[float | None], settings: dict,
                  credit: float = 0) -> None:
        """Từ chối nếu chưa xác nhận chi phí hoặc vượt ngân sách. Gọi trước khi ghi tác vụ."""
        cloud = provider.info.kind == "cloud"

        def counted(p: VideoProvider) -> bool:
            # Local không bao giờ tính tiền; Demo chỉ tính khi được yêu cầu, để thử giới hạn.
            return p.info.kind == "cloud" or (p.info.kind == "demo" and settings["limit_applies_to_demo"])

        if cloud:
            for cost, agreed in zip(costs, confirmed, strict=True):
                if agreed is None or cost > agreed + 1e-9:
                    raise CostNotConfirmed(f"{provider.info.name} sẽ tính khoảng {usd(cost)} cho video này. "
                                           "Bạn cần xác nhận mức chi phí đó trước khi tạo.")
        if not counted(provider):
            return
        if max(costs) > settings["per_job_limit_usd"] + 1e-9 and cloud:
            raise BudgetExceeded(f"Video này khoảng {usd(max(costs))}, vượt giới hạn mỗi video "
                                 f"{settings['per_job_limit_usd']:.2f} USD.")
        exclude = [p.info.id for p in self.providers.values() if not counted(p)]
        cost = sum(costs) - credit
        for label, since, limit in (("ngày", day_start(), settings["daily_limit_usd"]),
                                    ("tháng", month_start(), settings["monthly_limit_usd"])):
            used = self.db.committed_usd(since, exclude)
            if used + cost > limit + 1e-9:
                raise BudgetExceeded(f"Vượt giới hạn {label}: đã dùng {used:.2f} USD, lần này {usd(cost)}, "
                                     f"giới hạn {limit:.2f} USD.")

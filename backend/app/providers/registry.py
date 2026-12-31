"""Danh sách nhà cung cấp và cổng khoá API thật."""
from __future__ import annotations

from pathlib import Path

from .. import config
from .apimax import ApiMaxProvider
from .argolink import ArgoLinkProvider
from .base import ProviderError, ProviderInfo, ProviderLocked, ProviderStatus, VideoProvider, VideoRequest
from .mock import MockProvider
from .wan_local import WanLocalProvider

PRICES_CHECKED_ON = "30/12/2026"


class LockedProvider(VideoProvider):
    """Chỗ giữ sẵn cho API thật. Chỉ có tên và giá, KHÔNG có mã gọi mạng."""
    integrated = False

    def __init__(self, info: ProviderInfo):
        self.info = info

    def _refuse(self):
        raise ProviderLocked(f"{self.info.name} chưa được tích hợp và đang bị khoá trong Phase {config.PHASE}.")

    def create(self, request: VideoRequest) -> str:
        self._refuse()

    def get_status(self, provider_job_id: str) -> ProviderStatus:
        self._refuse()

    def download(self, provider_job_id: str, request: VideoRequest, target: Path) -> None:
        self._refuse()


def build_providers(paths: config.Paths) -> dict[str, VideoProvider]:
    providers: list[VideoProvider] = [
        MockProvider(),
        WanLocalProvider(paths.storage / "wan_jobs"),
        LockedProvider(ProviderInfo(
            id="meta", name="Meta Model API", is_real_api=True, usd_per_second=0.08,
            description="API chính thức của Muse Video 2. Trả sau, không có trần chi cứng.",
            docs_url="https://dev.meta.ai/docs/muse-video")),
        LockedProvider(ProviderInfo(
            id="fal", name="fal.ai", is_real_api=True, usd_per_second=0.08,
            description="Muse Video 2 qua fal. Mua credit trước, hạn 365 ngày.",
            docs_url="https://fal.ai/muse-video-2")),
        LockedProvider(ProviderInfo(
            id="openrouter", name="OpenRouter", is_real_api=True, usd_per_second=0.08,
            description="Muse Video 2 qua OpenRouter. Nạp trước.",
            fee_note="Chưa gồm phí nạp thẻ khoảng 5,5%.",
            docs_url="https://openrouter.ai/meta/muse-video-2")),
        ApiMaxProvider(paths),
        ArgoLinkProvider(paths),
    ]
    return {p.info.id: p for p in providers}


def usable(providers: dict[str, VideoProvider], provider_id: str) -> VideoProvider:
    """Khoá trong mã. Mọi đường lấy provider, kể cả ProviderManager, đều đi qua đây."""
    provider = providers.get(provider_id)
    if provider is None:
        raise ProviderError(f"Không có nhà cung cấp '{provider_id}'.")
    if provider.info.is_real_api and config.api_locked(provider_id):
        raise ProviderLocked(f"API thật đang bị khoá trong Phase {config.PHASE}. Hãy dùng Wan Local hoặc Demo.")
    if reason := provider.locked_reason():
        raise ProviderLocked(f"Chưa dùng được {provider.info.name}: {reason}.")
    return provider

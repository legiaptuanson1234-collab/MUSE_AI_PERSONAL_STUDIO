"""APIMax, Muse Video 2: nguồn thứ hai, rẻ hơn. Khách thấy tên là "Muse 2.0 Flash" khi chủ mở bán.

Dùng lại phần lớn của ArgoLinkProvider. Những chỗ khác, theo tài liệu đọc ngày 31/12/2026:
- Không có địa chỉ đọc giá, nên giá là hằng số có ghi ngày.
- Số dư tính bằng credit. Tài liệu không nói 1 credit bằng bao nhiêu USD; video thật 15 giây ngày 31/12/2026 bị trừ 0,032142 credit,
  khớp giá 0,00214 USD mỗi giây trong lịch sử giá, nên coi 1 credit là 1 USD.
- Không có mã chống trùng (xem apimax_client.py và ApiMaxRunner trong app/cloud.py).
- Ảnh chỉ có một loại: ảnh tham chiếu (1 tới 20). Không có trường khung hình đầu, nên "Từ ảnh" gửi ảnh đó làm tham chiếu kèm câu
  yêu cầu mở đầu theo ảnh. Kết quả có thể không giống hệt ảnh.
- Tài liệu không nói tới bật tắt âm thanh, nên Studio không hứa.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from .. import config, content_rules
from ..credentials import CredentialError
from .argolink import MAX_REFS, MEDIA, ArgoLinkProvider, Price, name_images, number
from .apimax_client import MODEL, ApiMaxClient
from .argolink_client import ApiError, NetworkProblem
from .base import Capabilities, ProviderInfo, Unsupported, VideoProvider, VideoRequest

PRICE_CHECKED_ON = "31/12/2026"
LISTED_PRICE = 0.002  # USD mỗi giây ở trang model
# Video thật bị trừ 0,00214 mỗi giây, đúng mức trong lịch sử giá. Làm tròn lên để số bạn đồng ý không thấp hơn số bị trừ.
USD_PER_SECOND = 0.00215
MODEL_URL = "https://apimax.ai/en/models/muse-video-2"
KEYS_URL = "https://apimax.ai/vi/portal/keys"
MB = 1024 * 1024
MAX_FILE = {"images": 10 * MB, "videos": 40 * MB, "audios": 40 * MB}
MAX_TOTAL = 49 * MB  # tài liệu: cả yêu cầu tối đa 50 MiB
OPENING = "Use image 1 as the opening frame of the video. Keep its people, objects, setting and composition, then continue with this: "
SPOKEN = re.compile(r"@(Image|Video|Audio) (\d+)")


class ApiMaxProvider(ArgoLinkProvider):
    maker = "APIMax"
    _info = ProviderInfo(
        id="apimax", name="Muse Video 2 (APIMax)", is_real_api=True, usd_per_second=USD_PER_SECOND,
        description="Nguồn thứ hai, rẻ hơn. Khách thấy tên là Muse 2.0 Flash nếu bạn mở bán.",
        ratios=config.RATIOS, durations=tuple(range(1, 61)), max_images=MAX_REFS["images"], max_parallel=1, poll_seconds=10,
        limits_note="Prompt và file bạn chọn sẽ được gửi tới APIMax. Video thử có tiếng, nhưng tài liệu của họ không hứa điều đó.")

    def __init__(self, paths: config.Paths, credentials=None, client: ApiMaxClient | None = None):
        super().__init__(paths, credentials, client or ApiMaxClient())
        self.client.folder = paths.uploads
        self.price = Price(USD_PER_SECOND, PRICE_CHECKED_ON, 0)

    def capabilities(self) -> Capabilities:
        return Capabilities(modes=("text_to_video", "image_to_video", "reference_to_video"), audio=False,
                            stages=("submitting", "pending", "generating", "downloading", "validating"))

    def balance_usd(self) -> None:
        return None  # chỉ biết số credit

    def state(self, enabled: bool) -> str:
        if not self.has_key():
            return "not_configured"
        if self.connection["state"] != "connected":
            return self.connection["state"]
        if self.empty():
            return "insufficient_balance"
        return "connected" if enabled else "disabled"

    def empty(self) -> bool:
        return bool(self.balance) and self.balance["available"] <= 0

    def refresh_price(self, max_age: float = 0) -> Price:
        return self.price

    def refresh_balance(self, max_age: float = 0) -> dict:
        with self._lock:
            if self.balance and self.connection["state"] == "connected" and time.time() - self.balance["checked_at"] < max_age:
                return self.balance
            key = self.key()
            try:
                self.balance = {**self._credits(self.client.balance(key)), "checked_at": time.time()}
            except (ApiError, NetworkProblem, CredentialError) as exc:
                self.note_problem(exc)
                raise
            self.connection = {"state": "connected", "message": "Đã kết nối (Connected): key hợp lệ và đọc được số dư.", "checked_at": time.time()}
            return self.balance

    @staticmethod
    def _credits(answer: dict) -> dict:
        """available: số credit key này còn tiêu được. total: credit của cả tài khoản, để so trước và sau."""
        data = answer.get("data") if isinstance(answer.get("data"), dict) else {}
        token, user = (data.get(k) if isinstance(data.get(k), dict) else {} for k in ("token", "user"))
        account, cap = number(user.get("remaining_credits")), number(token.get("remaining_credits"))
        known = [v for v in (account, None if token.get("unlimited_credits") is True else cap) if v is not None]
        if not known:
            raise ApiError(200, "bad_response", "APIMax trả lời số dư không đúng định dạng trong tài liệu.")
        return {"available": min(known), "total": account if account is not None else cap}

    @staticmethod
    def explain(exc) -> tuple[str, str]:
        if isinstance(exc, CredentialError):
            return "config_error", str(exc)
        if isinstance(exc, NetworkProblem):
            return "unavailable", str(exc)
        if exc.status == 401:
            return "auth_failed", "APIMax không nhận API Key này."
        if exc.status == 402 or "quota" in exc.code:
            return "insufficient_balance", "Số dư APIMax không đủ."
        if exc.status == 403:
            return "auth_failed", f"API Key không được phép dùng model này ({exc.code})."
        if exc.status == 413:
            return "config_error", "File gửi kèm quá lớn so với mức APIMax nhận."
        if exc.status == 429:
            return "unavailable", "APIMax báo gọi quá nhiều lần. Chờ một chút rồi thử lại."
        if exc.code == "bad_response":
            return "config_error", exc.message
        if exc.status >= 500:
            return "unavailable", f"APIMax đang lỗi (HTTP {exc.status}, {exc.code})."
        return "config_error", f"APIMax từ chối: {exc.message} (HTTP {exc.status}, {exc.code})."

    def check(self, request: VideoRequest) -> None:
        VideoProvider.check(self, request)
        if broken := content_rules.check(request.prompt):
            raise Unsupported(broken.message)
        refs = self.references(request)
        if request.mode == "text_to_video" and any(refs.values()):
            raise Unsupported("Text to Video không dùng file tham chiếu.")
        if request.mode == "image_to_video" and (len(refs["images"]) != 1 or sum(map(len, refs.values())) != 1):
            raise Unsupported("Tạo từ ảnh cần đúng một ảnh. Nhiều ảnh thì dùng làm ảnh mẫu.")
        if request.mode == "reference_to_video" and not refs["images"] and not refs["videos"]:
            raise Unsupported("Cần ít nhất một ảnh hoặc video tham chiếu.")
        total = 0
        for kind, files in refs.items():
            if len(files) > MAX_REFS[kind]:
                raise Unsupported(f"APIMax nhận tối đa {MAX_REFS['images']} ảnh, {MAX_REFS['videos']} video và {MAX_REFS['audios']} âm thanh tham chiếu.")
            for path in files:
                found = MEDIA.get(path.suffix)
                if found is None or f"{found[0]}s" != kind:
                    raise Unsupported("Studio chỉ gửi ảnh JPG hoặc PNG, video MP4 hoặc MOV, âm thanh WAV hoặc MP3.")
                size = path.stat().st_size if path.is_file() else 0
                if size > MAX_FILE[kind]:
                    raise Unsupported(f"Một file lớn hơn mức APIMax cho phép ({MAX_FILE[kind] // MB} MB cho loại này).")
                total += size
        if total > MAX_TOTAL:
            raise Unsupported("Tổng các file vượt 50 MB, APIMax không nhận. Hãy bỏ bớt file.")

    @staticmethod
    def payload(request: VideoRequest, urls: dict[str, list[str]]) -> dict:
        """files chỉ giữ tên file; nội dung được đọc lúc gửi. Trong prompt, tài liệu gọi ảnh là "image 1", không có dấu @."""
        body = {"model": MODEL, "prompt": request.prompt, "seconds": request.duration, "aspect_ratio": request.ratio, "resolution": "720p"}
        files = {k: v for k, v in urls.items() if v}
        if files:
            body["prompt"] = SPOKEN.sub(lambda m: f"{m[1].lower()} {m[2]}", name_images(request.prompt, len(urls.get("images") or ())))
            body["files"] = files
        if request.mode == "image_to_video":
            body["prompt"] = OPENING + body["prompt"]
        return body

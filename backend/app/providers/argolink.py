"""ArgoLink, Muse Video 2: trạng thái kết nối, giá đang áp dụng, và nội dung yêu cầu.

Lớp này không tự gửi tác vụ. create() luôn từ chối, nên hàng đợi chung của Wan và Demo không có
cách nào tạo ra video mất tiền. Việc gửi, hỏi trạng thái và tải về nằm trong app/cloud.py.
"""
from __future__ import annotations

import math
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

from .. import config, content_rules
from ..credentials import CredentialError, default_store, fingerprint, valid
from .argolink_client import MODEL, ApiError, ArgoLinkClient, NetworkProblem
from .base import (Capabilities, ProviderError, ProviderInfo, ProviderLocked, ProviderStatus, Unsupported, VideoProvider,
                   VideoRequest)

MODEL_NAME = "Muse Video 2"
RATIOS = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
ADAPTIVE = "adaptive"
EXPECTED_PRICE = 0.00756  # USD mỗi giây, đọc ở trang model ngày 30/12/2026. Chỉ để so sánh, không dùng để tính tiền.
MAX_REFS = {"images": 20, "videos": 5, "audios": 5}
MAX_ASSETS = 30
MB = 1024 * 1024
# đuôi file -> (loại, Content-Type, dung lượng tối đa theo tài liệu)
MEDIA = {".png": ("image", "image/png", 20 * MB), ".jpg": ("image", "image/jpeg", 20 * MB),
         ".mp4": ("video", "video/mp4", 100 * MB), ".mov": ("video", "video/quicktime", 100 * MB),
         ".wav": ("audio", "audio/wav", 15_000_000), ".mp3": ("audio", "audio/mpeg", 15_000_000)}
# "ảnh 1", "Ảnh số 2", "image 3". Bỏ qua "ảnh 2 người", "ảnh 3 chiều", "ảnh 4:3", "ảnh 3D": đó không phải số thứ tự.
NAMED_IMAGE = re.compile(r"(?<![@\w])(?:ảnh|image|picture|photo)\s*(?:số\s*|number\s+|no\.?\s*)?#?\s*(\d{1,2})(?!\w|[.,]\d|\s*[:/]\s*\d|\s*x\s*\d|\s+chiều|\s+người(?!\s+mẫu)|\s+(?:people|persons|men|women|girls|boys|kids|friends|cats|dogs|days|years|minutes)(?!\w))", re.IGNORECASE)
# "图1", "图片 2", "第3张图"
NAMED_IMAGE_CN = re.compile(r"第\s*(\d{1,2})\s*张(?:图片|照片|图)|(?:图片|图像|照片|图)\s*(\d{1,2})(?!\d|[.:：/]\d|\s*[张个人])")
REQUEST_ID = re.compile(r"[0-9A-Za-z_-]{6,128}")


def name_images(prompt: str, count: int) -> str:
    """Đổi "ảnh 1" người dùng viết thành "@Image 1" mà model hiểu. Số không có ảnh tương ứng thì giữ nguyên."""
    text = NAMED_IMAGE.sub(lambda m: f"@Image {int(m[1])}" if 1 <= int(m[1]) <= count else m[0], unicodedata.normalize("NFC", prompt))
    return NAMED_IMAGE_CN.sub(lambda m: f" @Image {n} " if 1 <= (n := int(m[1] or m[2])) <= count else m[0], text).strip()


CONSOLE_URL = "https://argolink.io/en/docs"
MODEL_URL = "https://argolink.io/en/models/muse-video-2"


@dataclass(frozen=True)
class Price:
    usd_per_second: float
    revision: str
    checked_at: float

    @property
    def state(self) -> str:
        return "verified" if abs(self.usd_per_second - EXPECTED_PRICE) < 1e-9 else "changed"


# Mã lỗi trong tài liệu -> (trạng thái, lời giải thích)
_KEY_PROBLEMS = {
    "INVALID_API_KEY": ("auth_failed", "ArgoLink không nhận API Key này."),
    "API_KEY_REQUIRED": ("auth_failed", "ArgoLink không nhận được API Key."),
    "API_KEY_DISABLED": ("auth_failed", "API Key đang bị tạm dừng trên trang ArgoLink."),
    "API_KEY_EXPIRED": ("auth_failed", "API Key đã hết hạn."),
    "ACCESS_DENIED": ("auth_failed", "API Key này không cho phép địa chỉ IP của bạn."),
    "API_KEY_READ_ONLY": ("config_error", "Đây là key chỉ đọc. Cần tạo Standard Key để tạo video."),
}


def explain(exc: ApiError | NetworkProblem | CredentialError) -> tuple[str, str]:
    """(trạng thái, lời hiển thị) cho một lỗi. Lời của máy chủ đã được xoá API Key từ trước."""
    if isinstance(exc, CredentialError):
        return "config_error", str(exc)
    if isinstance(exc, NetworkProblem):
        return "unavailable", str(exc)
    if exc.code in _KEY_PROBLEMS:
        return _KEY_PROBLEMS[exc.code]
    if exc.status == 401:
        return "auth_failed", f"ArgoLink từ chối API Key ({exc.code})."
    if exc.code == "API_KEY_QUOTA_EXHAUSTED":
        return "config_error", "API Key đã dùng hết hạn mức (quota) bạn đặt trên ArgoLink."
    if exc.status == 402 or exc.code == "INSUFFICIENT_BALANCE":
        return "insufficient_balance", "Số dư khả dụng không đủ."
    if exc.status == 429:
        return "unavailable", "ArgoLink báo gọi quá nhiều lần. Chờ một chút rồi thử lại."
    if exc.code == "bad_response":
        return "config_error", exc.message
    if exc.status >= 500:
        return "unavailable", f"ArgoLink đang lỗi (HTTP {exc.status})."
    return "config_error", f"ArgoLink từ chối: {exc.message} (HTTP {exc.status}, {exc.code})."


def number(value) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return float(value) if ok else None


def read_price(model: dict) -> float:
    """Giá 720p mỗi giây đang áp dụng. Ném lỗi nếu đơn vị hoặc tiền tệ không như mong đợi."""
    price = (model.get("pricing") or {}).get("effective") or {}
    if price.get("currency") != "USD" or price.get("unit") not in ("second", "seconds"):
        raise ApiError(200, "bad_response", "Bảng giá ArgoLink không tính theo USD mỗi giây như tài liệu.")
    tiers = [number(t.get("price")) for t in price.get("tiers") or [] if isinstance(t, dict) and t.get("label") == "720p"]
    value = tiers[0] if tiers else number(price.get("generation_per_unit"))
    if value is None or value <= 0:
        raise ApiError(200, "bad_response", "Bảng giá ArgoLink không có giá 720p hợp lệ.")
    return value


class ArgoLinkProvider(VideoProvider):
    runs_itself = True
    maker = "ArgoLink"
    explain = staticmethod(explain)
    _info = ProviderInfo(
        id="argolink", name="Muse Video 2", is_real_api=True, usd_per_second=None,
        description="Video 720p có tiếng, trả tiền theo giây.",
        ratios=(*RATIOS, ADAPTIVE), durations=tuple(range(4, 31)), max_images=MAX_REFS["images"], max_parallel=1, poll_seconds=12,
        limits_note="Video có tiếng, tạo trên mạng. Prompt và file bạn chọn sẽ được gửi tới máy chủ tạo video.")

    def __init__(self, paths: config.Paths, credentials=None, client: ArgoLinkClient | None = None):
        self.paths = paths
        self.credentials = credentials or default_store(paths.storage)
        self.client = client or ArgoLinkClient()
        self._lock = threading.Lock()  # không gọi hai lần cùng lúc
        self.price: Price | None = None
        self.price_problem: str | None = None
        self.model_missing = False
        self._reset()

    def _reset(self) -> None:
        self.connection = {"state": "not_checked", "message": "Chưa kiểm tra kết nối.", "checked_at": None}
        self.balance: dict | None = None

    # --- Thông tin cho phần còn lại của Studio ---------------------------------------------

    @property
    def info(self) -> ProviderInfo:
        return replace(self._info, usd_per_second=self.price.usd_per_second if self.price else None)

    def capabilities(self) -> Capabilities:
        return Capabilities(modes=("text_to_video", "image_to_video", "reference_to_video"), audio=True,
                            stages=("submitting", "pending", "generating", "downloading", "validating"))

    def balance_usd(self) -> float | None:
        return self.balance["available"] if self.balance else None

    def has_key(self) -> bool:
        try:
            return self.credentials.has(self._info.id)
        except CredentialError:
            return False

    def locked_reason(self) -> str | None:
        return None if self.has_key() else "Chưa có API Key"

    def unavailable_reason(self) -> str | None:
        if not self.has_key():
            return None  # đã có trong danh sách còn thiếu
        if self.connection["state"] != "connected":
            return self.connection["message"]
        return "ArgoLink hiện không có model Muse Video 2." if self.model_missing else None

    def state(self, enabled: bool) -> str:
        """Một trạng thái duy nhất để hiển thị. Chỉ là connected khi key và số dư đã được xác minh."""
        if not self.has_key():
            return "not_configured"
        if self.connection["state"] != "connected":
            return self.connection["state"]
        if self.model_missing:
            return "model_unavailable"
        if self.balance["available"] <= 0 or (self.price and self.balance["available"] < self.price.usd_per_second * 4):
            return "insufficient_balance"
        return "connected" if enabled else "disabled"

    def estimate_cost(self, duration: int) -> float | None:
        return round(self.price.usd_per_second * duration, 8) if self.price else None

    # --- API Key ---------------------------------------------------------------------------

    def key(self) -> str:
        key = self.credentials.get(self._info.id)
        if key is None:
            raise ProviderLocked(f"Chưa có API Key của {self.maker}. Nhập trong Cài đặt.")
        return key

    def save_key(self, key: str) -> None:
        if not valid(key):
            raise ProviderError("API Key không đúng dạng. Hãy dán đủ key, không có khoảng trắng.")
        self.credentials.save(self._info.id, key)
        self._reset()

    def delete_key(self) -> None:
        self.credentials.delete(self._info.id)
        self._reset()

    def key_id(self) -> str:
        return fingerprint(self.key())

    # --- Đọc số dư và giá. Không mất tiền. ----------------------------------------------------

    def refresh_balance(self, max_age: float = 0) -> dict:
        with self._lock:
            if self.balance and self.connection["state"] == "connected" and time.time() - self.balance["checked_at"] < max_age:
                return self.balance
            key = self.key()
            try:
                data = self.client.balance(key)
                money = {k: number(data.get(k)) for k in ("available", "held", "total")}
                if data.get("currency") != "USD" or None in money.values():
                    raise ApiError(200, "bad_response", "ArgoLink trả lời số dư không đúng định dạng trong tài liệu.")
            except (ApiError, NetworkProblem, CredentialError) as exc:
                self.note_problem(exc)
                raise
            self.balance = {**money, "observed_at": str(data.get("observed_at") or "")[:40], "checked_at": time.time()}
            self.connection = {"state": "connected", "message": "Đã kết nối (Connected): key hợp lệ và đọc được số dư.", "checked_at": time.time()}
            return self.balance

    def note_problem(self, exc) -> None:
        state, message = self.explain(exc)
        if state == "insufficient_balance":
            return  # key vẫn tốt; số dư được đọc riêng
        self.connection = {"state": state, "message": message, "checked_at": time.time()}

    def refresh_price(self, max_age: float = 0) -> Price:
        with self._lock:
            if self.price and not self.price_problem and time.time() - self.price.checked_at < max_age:
                return self.price
            try:
                page, seen = 1, 0
                while True:
                    data = self.client.catalog(page)
                    items = data.get("items")
                    if not isinstance(items, list):
                        raise ApiError(200, "bad_response", "Danh mục giá ArgoLink không đúng định dạng.")
                    model = next((m for m in items if isinstance(m, dict) and m.get("id") == MODEL), None)
                    seen += len(items)
                    if model or not items or seen >= (number(data.get("total")) or 0) or page >= 20:
                        break
                    page += 1
                self.model_missing = model is None
                if model is None:
                    raise ApiError(200, "model_missing", "Danh mục ArgoLink hiện không có Muse Video 2.")
                self.price = Price(read_price(model), str(data.get("revision") or "")[:40], time.time())
                self.price_problem = None
                return self.price
            except (ApiError, NetworkProblem) as exc:
                self.price_problem = explain(exc)[1] if isinstance(exc, NetworkProblem) or exc.status != 200 else exc.message
                raise

    # --- Nội dung yêu cầu ------------------------------------------------------------------------

    def references(self, request: VideoRequest) -> dict[str, tuple[Path, ...]]:
        extra = {k: tuple(self.paths.uploads / n for n in request.options.get(f"ref_{k}") or ()) for k in ("videos", "audios")}
        return {"images": request.images, **extra}

    def check(self, request: VideoRequest) -> None:
        super().check(request)
        if broken := content_rules.check(request.prompt):  # chạy cả lúc nhận tác vụ lẫn ngay trước khi gửi
            raise Unsupported(broken.message)
        refs = self.references(request)
        count = sum(map(len, refs.values()))
        if request.mode == "text_to_video" and count:
            raise Unsupported("Text to Video không dùng file tham chiếu.")
        if request.mode == "text_to_video" and request.ratio == ADAPTIVE:
            raise Unsupported("Tỷ lệ theo ảnh chỉ dùng được khi có ảnh hoặc file tham chiếu.")
        if request.mode == "image_to_video" and (len(refs["images"]) != 1 or count != 1):
            raise Unsupported("Khung hình đầu cần đúng một ảnh, và không dùng chung với file tham chiếu.")
        if request.mode == "reference_to_video":
            if not refs["images"] and not refs["videos"]:
                raise Unsupported("Cần ít nhất một ảnh hoặc video tham chiếu. Chỉ có âm thanh thì ArgoLink không nhận.")
            for kind, limit in MAX_REFS.items():
                if len(refs[kind]) > limit:
                    raise Unsupported(f"ArgoLink nhận tối đa {MAX_REFS['images']} ảnh, {MAX_REFS['videos']} video và {MAX_REFS['audios']} âm thanh tham chiếu.")
            if len(name_images(request.prompt, len(refs["images"]))) > config.MAX_PROMPT_CHARS:
                raise Unsupported("Mô tả dài quá sau khi gắn số ảnh. Hãy viết ngắn bớt.")
            if count > MAX_ASSETS:
                raise Unsupported(f"ArgoLink nhận tối đa {MAX_ASSETS} file tham chiếu.")
        for kind, files in refs.items():
            for path in files:
                found = MEDIA.get(path.suffix)
                if found is None or f"{found[0]}s" != kind:
                    raise Unsupported("ArgoLink chỉ nhận ảnh JPG hoặc PNG, video MP4 hoặc MOV, âm thanh WAV hoặc MP3.")
                if path.is_file() and path.stat().st_size > found[2]:
                    raise Unsupported(f"Một file lớn hơn mức ArgoLink cho phép ({found[2] // MB} MB cho loại này).")

    @staticmethod
    def payload(request: VideoRequest, urls: dict[str, list[str]]) -> dict:
        """Đúng những trường có trong tài liệu, không thêm trường nào khác."""
        body = {"model": MODEL, "prompt": request.prompt, "duration": request.duration, "resolution": "720p",
                "aspect_ratio": request.ratio, "generate_audio": bool(request.options.get("audio", True))}
        if request.mode == "image_to_video":
            body["start_image"] = {"url": urls["images"][0]}
        elif request.mode == "reference_to_video":
            body["prompt"] = name_images(request.prompt, len(urls["images"]))
            for kind, links in urls.items():
                if links:
                    body[f"reference_{kind}"] = [{"url": u} for u in links]
        return body

    # --- Đường chung bị chặn có chủ ý ----------------------------------------------------------------

    def _refuse(self):
        raise ProviderLocked(f"{self.maker} chỉ chạy qua luồng riêng có xác nhận chi phí.")

    def create(self, request: VideoRequest) -> str:
        self._refuse()

    def get_status(self, provider_job_id: str) -> ProviderStatus:
        self._refuse()

    def download(self, provider_job_id: str, request: VideoRequest, target: Path) -> None:
        self._refuse()

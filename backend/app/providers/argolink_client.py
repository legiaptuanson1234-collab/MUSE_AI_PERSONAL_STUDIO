"""Lớp HTTP của ArgoLink. Đây là file duy nhất trong Studio được phép gọi ra Internet (apimax_client.py cũng đi qua đây).

Không tự thử lại, không tự theo chuyển hướng (trừ lúc tải video), không ghi log. Mọi lỗi được
đổi thành ApiError (máy chủ đã trả lời) hoặc NetworkProblem (không có câu trả lời).
"""
from __future__ import annotations

import http.client
import json
import ssl
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .. import netguard

BASE_URL = "https://argolink.io"
MODEL = "muse-video-2"
MAX_JSON = 8 * 1024 * 1024
MAX_VIDEO = 2 * 1024 ** 3
CHUNK = 256 * 1024


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after: float | None = None, trace_id: str = ""):
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after, self.trace_id = status, code, message, retry_after, trace_id


class NetworkProblem(Exception):
    """Không nhận được câu trả lời. sent=False: chắc chắn yêu cầu chưa rời máy."""

    def __init__(self, message: str, sent: bool):
        super().__init__(message)
        self.sent = sent


class _Https(http.client.HTTPSConnection):
    issued_by_api = False

    def connect(self) -> None:
        sock = netguard.connect(self.host, self.timeout, issued_by_api=self.issued_by_api)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


class ArgoLinkClient:
    home = BASE_URL
    name = "ArgoLink"

    def __init__(self, base_url: str = BASE_URL, timeout: float = 30, create_timeout: float = 120):
        # Chỉ bộ kiểm thử đổi địa chỉ này, và chỉ đổi được sang máy đang chạy.
        parts = urlsplit(base_url)
        if base_url != self.home and (parts.scheme, parts.hostname) != ("http", "127.0.0.1"):
            raise ValueError(f"Địa chỉ {self.name} không hợp lệ.")
        self.base, self.timeout, self.create_timeout = base_url, timeout, create_timeout
        self._test = base_url != self.home

    # --- Các lời gọi trong tài liệu --------------------------------------------------

    def balance(self, key: str) -> dict:
        return self._json("GET", "/v1/account/balance", key)[0]

    def catalog(self, page: int) -> dict:
        return self._json("GET", f"/api/catalog/v1/models?page={page}&page_size=100")[0]

    def create_video(self, key: str, payload: dict, idempotency_key: str) -> tuple[dict, str]:
        """Yêu cầu duy nhất làm mất tiền. Trả về (nội dung, mã tra cứu của ArgoLink)."""
        return self._json("POST", "/v1/videos/generations", key, payload, {"Idempotency-Key": idempotency_key}, self.create_timeout)

    def video(self, key: str, request_id: str) -> dict:
        return self._json("GET", f"/v1/videos/{request_id}", key)[0]

    def upload(self, key: str, kind: str, content_type: str, path: Path) -> str:
        """Xin chỗ, PUT file lên, trả về media_url. Không tạo tác vụ và không mất tiền."""
        size = path.stat().st_size
        ticket, _ = self._json("POST", "/v1/media/uploads", key,
                               {"model": MODEL, "type": kind, "content_type": content_type, "size_bytes": size})
        upload_url, media_url = ticket.get("upload_url"), ticket.get("media_url")
        for url in (upload_url, media_url):
            if not isinstance(url, str) or not self._is_safe(url):
                raise ApiError(200, "bad_response", "ArgoLink trả về địa chỉ tải lên không hợp lệ.")
        with open(path, "rb") as f:  # không gửi API Key tới chỗ chứa file
            conn, response = self._send("PUT", upload_url, {"Content-Type": content_type, "Content-Length": str(size)}, f, 300)
        try:
            if response.status // 100 != 2:
                raise ApiError(response.status, "upload_failed", f"Chỗ chứa file của ArgoLink từ chối (HTTP {response.status}).")
        finally:
            conn.close()
        return media_url

    def download(self, key: str, request_id: str, target: Path) -> int:
        """Ghi MP4 vào target, trả về số byte. Kiểm tra đủ dung lượng đã báo."""
        url = f"{self.base}/v1/videos/{request_id}/content"
        for _ in range(4):
            # Key chỉ gửi cho chính ArgoLink, không gửi theo khi bị chuyển sang máy khác.
            headers = {"Authorization": f"Bearer {key}"} if self._same_origin(url) else {}
            conn, response = self._send("GET", url, headers, None, 120)
            try:
                if response.status in (301, 302, 303, 307, 308):
                    url = urljoin(url, response.headers.get("Location", ""))
                    if not self._is_safe(url):
                        raise ApiError(response.status, "bad_redirect", f"{self.name} chuyển hướng tới địa chỉ không an toàn.")
                    continue
                if response.status != 200:
                    raise self._error(response, self._body(response), key)
                return self._save(response, target)
            finally:
                conn.close()
        raise ApiError(310, "too_many_redirects", f"{self.name} chuyển hướng quá nhiều lần.")

    @staticmethod
    def _save(response, target: Path) -> int:
        expected, got = response.headers.get("Content-Length"), 0
        try:
            with open(target, "wb") as f:
                while chunk := response.read(CHUNK):
                    got += len(chunk)
                    if got > MAX_VIDEO:
                        raise ApiError(200, "too_large", "Video lớn bất thường nên Studio đã dừng tải.")
                    f.write(chunk)
        except (OSError, http.client.HTTPException) as exc:
            raise NetworkProblem(f"Mất kết nối khi đang tải video ({type(exc).__name__}).", True) from None
        if expected and expected.isdigit() and int(expected) != got:
            raise NetworkProblem(f"Video tải về thiếu dữ liệu: {got} / {expected} byte.", True)
        return got

    # --- Bên trong -----------------------------------------------------------------------

    def _same_origin(self, url: str) -> bool:
        a, b = urlsplit(url), urlsplit(self.base)
        return (a.scheme, a.netloc) == (b.scheme, b.netloc)

    def _is_safe(self, url: str) -> bool:
        parts = urlsplit(url)
        if self._test and (parts.scheme, parts.hostname) == ("http", "127.0.0.1"):
            return True
        return parts.scheme == "https" and bool(parts.hostname) and parts.port in (None, 443) and not parts.username

    def _send(self, method: str, url: str, headers: dict, body, timeout: float):
        parts = urlsplit(url)
        if parts.scheme == "https":
            conn = _Https(parts.hostname, 443, timeout=15, context=ssl.create_default_context())
            conn.issued_by_api = not self._same_origin(url)
        else:  # chỉ tới được đây khi kiểm thử trên 127.0.0.1
            conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=timeout)
        try:
            conn.connect()
        except (OSError, ssl.SSLError, netguard.OutboundBlocked) as exc:
            conn.close()
            raise NetworkProblem(f"Không kết nối được tới {parts.hostname} ({type(exc).__name__}).", False) from None
        try:
            conn.sock.settimeout(timeout)
            path = parts.path + (f"?{parts.query}" if parts.query else "")
            conn.request(method, path, body, {"User-Agent": "personal-video-studio", "Accept": "*/*", **headers})
            return conn, conn.getresponse()
        except (OSError, http.client.HTTPException) as exc:
            conn.close()
            raise NetworkProblem(f"{parts.hostname} không trả lời ({type(exc).__name__}).", True) from None

    @staticmethod
    def _body(response) -> bytes:
        try:
            return response.read(MAX_JSON + 1)
        except (OSError, http.client.HTTPException) as exc:
            raise NetworkProblem(f"Mất kết nối khi đang đọc câu trả lời ({type(exc).__name__}).", True) from None

    def _json(self, method: str, path: str, key: str | None = None, payload: dict | None = None, extra: dict | None = None,
              timeout: float | None = None, raw: tuple[bytes, str] | None = None) -> tuple[dict, str]:
        """raw: nội dung đã đóng gói sẵn và Content-Type của nó, thay cho payload."""
        headers = {"Accept": "application/json", **(extra or {})}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
            headers["Content-Type"] = "application/json"
        if raw is not None:
            body, headers["Content-Type"] = raw
        conn, response = self._send(method, self.base + path, headers, body, timeout or self.timeout)
        try:
            answer = self._body(response)
            if response.status // 100 != 2:
                raise self._error(response, answer, key)
            try:
                data = json.loads(answer)
            except ValueError:
                data = None
            if not isinstance(data, dict):
                raise ApiError(response.status, "bad_response", f"{self.name} trả lời không đúng định dạng trong tài liệu.")
            return data, response.headers.get("X-Client-Request-ID", "")[:100]
        finally:
            conn.close()

    @staticmethod
    def _error(response, raw: bytes, key: str | None) -> ApiError:
        """Hai kiểu lỗi trong tài liệu: {"code","message"} và {"error":{"type","message","code"}}."""
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        inner = data.get("error") if isinstance(data, dict) else None
        data = inner if isinstance(inner, dict) else data if isinstance(data, dict) else {}
        code = str(data.get("code") or data.get("type") or f"http_{response.status}")[:80]
        message = str(data.get("message") or f"HTTP {response.status}")[:300]
        if key:  # phòng khi máy chủ nhắc lại key trong lời báo lỗi
            code, message = code.replace(key, "***"), message.replace(key, "***")
        wait = response.headers.get("Retry-After", "")
        return ApiError(response.status, code, message, float(wait) if wait.isdigit() else None,
                        response.headers.get("X-Client-Request-ID", "")[:100])


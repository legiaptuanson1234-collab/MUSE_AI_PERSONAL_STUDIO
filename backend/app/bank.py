"""Nhận tiền tự động: hỏi SePay xem tài khoản ngân hàng của chủ vừa có khoản nào vào, khớp mã thì cộng ví.

Studio tự hỏi (GET), nên không cần địa chỉ công khai. Chỉ đọc danh sách giao dịch, không bao giờ gọi lệnh nào khác
của SePay. Tài liệu đọc ngày 01/01/2027: docs.sepay.vn/api-giao-dich.html, gioi-thieu-api.html, tao-api-token.html.
Mất mạng hay SePay lỗi thì không cộng gì và không mất khoản nào: lần hỏi sau bắt đầu lại từ giao dịch cuối đã xem.
"""
from __future__ import annotations

import logging
import threading
import time
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from . import vietqr
from .providers.argolink_client import ApiError, ArgoLinkClient, NetworkProblem

log = logging.getLogger("studio")
STORE = "sepay"  # tên ngăn trong kho khoá
LOOK_BACK_DAYS = 3  # lần hỏi đầu tiên xem lại từ ba ngày trước
PAGE = 5000  # mức tối đa. Tài liệu không nói rõ thứ tự khi bị cắt bớt, nên luôn xin đủ để không sót khoản nào
MAX_IN = 2_000_000_000  # khoản nạp lớn nhất là 50 triệu; số lớn hơn nữa không phải tiền nạp và vượt cột số nguyên
FAST, SLOW, IDLE = 10, 60, 300  # giây: có khách đang nạp; có mã hết hạn chưa trả; không ai nạp


class SepayClient(ArgoLinkClient):
    home = "https://my.sepay.vn"
    name = "SePay"

    def __init__(self, base_url: str = home, timeout: float = 20):
        super().__init__(base_url, timeout)

    def transactions(self, key: str, since_id: int) -> list[dict]:
        ask = {"limit": PAGE}
        if since_id:
            ask["since_id"] = since_id
        else:
            ask["transaction_date_min"] = time.strftime("%Y-%m-%d 00:00:00", time.localtime(time.time() - LOOK_BACK_DAYS * 86400))
        found = self._json("GET", f"/userapi/transactions/list?{urlencode(ask)}", key)[0].get("transactions")
        if not isinstance(found, list):
            raise ApiError(200, "bad_response", "SePay trả lời không đúng định dạng trong tài liệu.")
        return [t for t in found if isinstance(t, dict)]


def _money_in(row: dict) -> int:
    """Số đồng đi vào. Tài liệu ghi dạng chữ "18067000.00". Không đọc được thì coi là 0, tức là không cộng."""
    try:
        value = Decimal(str(row.get("amount_in")))
    except InvalidOperation:
        return 0
    return int(value) if value.is_finite() and 0 < value < MAX_IN and value == value.to_integral_value() else 0


class BankWatch:
    def __init__(self, accounts, db, credentials, client: SepayClient | None = None):
        self.accounts, self.db, self.credentials = accounts, db, credentials
        self.client = client or SepayClient()
        self.ok_at: float | None = None
        self.error = ""
        self.seen: set[str] = set()  # các số tài khoản SePay đã báo, để nhắc chủ nếu nối nhầm
        self._one = threading.Lock()
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None
        self._wait = 0.0

    # --- Trạng thái ------------------------------------------------------------------------------------

    def has_key(self) -> bool:
        return self.credentials.has(STORE)

    def working(self) -> bool:
        """Khách chỉ được báo là tự động khi lần hỏi gần đây thật sự thành công."""
        return bool(self.db.settings()["auto_topup"] and not self.error and self.ok_at and time.time() - self.ok_at < 2 * IDLE)

    def state(self) -> dict:
        ours = vietqr.clean_account(self.db.settings()["bank_account"])
        return {"has_key": self.has_key(), "on": self.db.settings()["auto_topup"], "working": self.working(), "checked_at": self.ok_at, "error": self.error,
                "other_account": bool(ours and self.seen and ours not in self.seen), "credited": self.accounts.auto_credited()}

    def save_key(self, key: str) -> None:
        self.turn(False)
        self.credentials.save(STORE, key)
        self.ok_at, self.error = None, ""
        self.seen.clear()
        self.db.save_settings({"bank_cursor": 0})

    def delete_key(self) -> None:
        self.turn(False)
        self.credentials.delete(STORE)
        self.ok_at, self.error = None, ""

    def turn(self, on: bool) -> None:
        self.db.save_settings({"auto_topup": on})
        self.wake()

    # --- Hỏi và cộng -------------------------------------------------------------------------------------

    def check(self, credit: bool = True) -> int:
        """Hỏi một lần. credit=False: chỉ thử khoá, không đụng tới ví. Trả về số giao dịch đọc được."""
        with self._one:
            key = self.credentials.get(STORE)
            if not key:
                raise ApiError(0, "no_key", "Chưa có khoá SePay.")
            try:
                start = self.db.settings()["bank_cursor"]
                rows = self.client.transactions(key, start)
            except (ApiError, NetworkProblem) as exc:
                self.error = self._explain(exc)
                raise
            self.seen |= {vietqr.clean_account(str(r.get("account_number") or "")) for r in rows} - {""}
            if credit:
                self._take(rows, start)
            self.ok_at, self.error = time.time(), ""
            return len(rows)

    def _take(self, rows: list[dict], start: int) -> None:
        """Xử lý xong mới dời mốc. Dừng giữa chừng thì lần sau đọc lại, vì mỗi giao dịch chỉ được dùng một lần."""
        numbered = sorted((int(r["id"]), r) for r in rows if str(r.get("id") or "").isdigit())
        for number, row in numbered:
            if amount := _money_in(row):
                self.accounts.bank_in(str(number), amount, f"{row.get('transaction_content') or ''} {row.get('code') or ''}"[:500])
        last = max([start, *(n for n, _ in numbered)])
        if last != start:
            self.db.save_settings({"bank_cursor": last})

    def _explain(self, exc: Exception) -> str:
        if isinstance(exc, NetworkProblem):
            return "Không nối được tới SePay. Studio tự thử lại."
        if exc.status in (401, 403):
            return "SePay từ chối khoá này. Kiểm tra khoá còn hoạt động và mục IP được phép gọi API đang để Mọi IP."
        if exc.status == 429:
            return "SePay báo hỏi quá nhanh. Studio tự chờ rồi thử lại."
        return f"SePay báo lỗi: {exc}"

    # --- Chạy nền ----------------------------------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="studio-bank", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=10)

    def wake(self) -> None:
        self._wake.set()

    def _loop(self) -> None:
        fails = 0
        while not self._stop.is_set():
            self._wake.clear()
            pause = None  # đang tắt thì ngủ tới khi chủ bật
            if self.db.settings()["auto_topup"]:
                try:
                    self.check()
                    fails = 0
                    pause = {"live": FAST, "late": SLOW}.get(self.accounts.topups_waiting(), IDLE)
                except (ApiError, NetworkProblem):
                    fails += 1
                    pause = min(IDLE, 15 * 2 ** min(fails, 5))
                except Exception:
                    log.exception("Lỗi khi xem tiền về")
                    self.error, pause = "Studio gặp lỗi khi xem tiền về. Xem file log.", IDLE
            self._wake.wait(pause)
            if pause and not self._stop.is_set():
                self._stop.wait(1)  # nhiều khách tạo mã cùng lúc cũng không vượt 2 lần mỗi giây

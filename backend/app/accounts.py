"""Tài khoản, phiên đăng nhập, ví tiền và hộp việc của chủ Studio.

Chưa có tài khoản chủ thì Studio chạy như trước: một người dùng, không đăng nhập. Tạo tài khoản chủ xong thì
mọi trang đều cần đăng nhập, và khách chỉ vào được phần của khách.

Ví là một sổ cái chỉ thêm dòng, không sửa dòng cũ; số dư là tổng các dòng. Mỗi video có nhiều nhất một dòng giữ
tiền và một dòng hoàn tiền, do ràng buộc trong database bảo đảm.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from . import reasons

log = logging.getLogger("studio")
SESSION_DAYS = 14
USERNAME = re.compile(r"[a-z0-9._]{3,30}")
EMAIL = re.compile(r"[a-z0-9._%+'-]{1,64}@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}")
EMAIL_TAKEN = "Email này đã có tài khoản khác dùng."
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # bỏ các chữ dễ nhầm: I, L, O, 0, 1
BACKUPS_KEPT = 14
TOPUP_CODE = re.compile(rf"(?=(NAP[{CODE_LETTERS}]{{6}}))")  # nhìn trước để không bỏ sót mã nằm chồng chữ
BONUS = "Thưởng nạp"  # mở đầu ghi chú của dòng thưởng trong ví


class AccountError(Exception):
    def __init__(self, text: str, status: int = 400):
        super().__init__(text)
        self.status = status


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt).hex()}"


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, maxmem=64 * 1024 * 1024)


def check_password(password: str, stored: str) -> bool:
    _, salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


_DUMMY = hash_password(secrets.token_hex(8))  # tên không tồn tại cũng tốn thời gian như thật, để không dò được tên


def code(prefix: str, length: int = 6) -> str:
    return prefix + "".join(secrets.choice(CODE_LETTERS) for _ in range(length))


def ip_key(ip: str) -> str | None:
    """IP để đếm tài khoản. Máy này (127.0.0.1) không tính. Một nhà dùng IPv6 có cả dải /64 nên gộp lại."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return None
    address = getattr(address, "ipv4_mapped", None) or address
    # Docker chỉ mở cổng cho máy này: mọi kết nối hiện ra là địa chỉ nội bộ của Docker.
    if address.is_loopback or (address.is_private and os.environ.get("STUDIO_LOCAL_ONLY") == "1"):
        return None
    return str(address) if address.version == 4 else str(ipaddress.ip_network(f"{address}/64", strict=False))


def job_code(job_id: str) -> str:
    return job_id[:8].upper()


class Accounts:
    def __init__(self, db, paths):
        self.db, self.paths = db, paths
        self._tries: dict[tuple, list[float]] = {}
        self._lock = threading.Lock()
        self._names: dict[str, str] | None = None
        self._owner: str | None = None
        self.refresh()

    def refresh(self) -> None:
        with self.db.connect() as con:
            row = con.execute("SELECT created_at FROM users WHERE role = 'owner' ORDER BY created_at LIMIT 1").fetchone()
        self.since = row["created_at"] if row else None
        self.db.accounts_on = row is not None

    @property
    def on(self) -> bool:
        return self.db.accounts_on

    # --- Người dùng --------------------------------------------------------------------------------

    @staticmethod
    def public(user) -> dict:
        return {k: user[k] for k in ("id", "username", "name", "contact", "email", "role", "status", "status_note", "must_change", "created_at", "last_seen")}

    def _valid(self, username: str, password: str) -> str:
        username = username.strip().lower()
        if not USERNAME.fullmatch(username):
            raise AccountError("Tên đăng nhập dài 3 tới 30 ký tự, chỉ gồm chữ không dấu, số, dấu chấm và gạch dưới.", 422)
        self._valid_password(username, password)
        return username

    @staticmethod
    def _valid_password(username: str, password: str) -> None:
        if not 8 <= len(password) <= 128:
            raise AccountError("Mật khẩu cần từ 8 ký tự.", 422)
        if password.lower() == username or len(set(password)) < 4 or password.lower() in ("12345678", "123456789", "password", "matkhau123"):
            raise AccountError("Mật khẩu này quá dễ đoán. Hãy chọn mật khẩu khác.", 422)

    @staticmethod
    def _valid_email(email: str) -> str:
        """Để trống được. Chỉ kiểm tra cách viết: Studio không gửi thư nên chưa biết email có thật của người đó không."""
        email = email.strip().lower()
        if email and (len(email) > 120 or not EMAIL.fullmatch(email)):
            raise AccountError("Email chưa đúng. Ví dụ đúng: ten@gmail.com.", 422)
        return email

    def set_email(self, user_id: str, email: str) -> dict:
        email = self._valid_email(email)
        try:
            with self._lock, self.db.connect() as con:
                con.execute("UPDATE users SET email = ? WHERE id = ?", (email, user_id))
        except sqlite3.IntegrityError:
            raise AccountError(EMAIL_TAKEN, 409) from None
        return self.get(user_id)

    def create(self, username: str, password: str, name: str = "", contact: str = "", role: str = "customer", ip: str = "", email: str = "") -> dict:
        """ip: chỉ có khi khách tự tạo tài khoản. Chủ tạo giúp thì không bị giới hạn theo IP."""
        username = self._valid(username, password)
        user = {"id": uuid.uuid4().hex, "username": username, "name": name.strip() or username, "contact": contact.strip(), "email": self._valid_email(email), "role": role,
                "password": hash_password(password), "status": "active", "created_at": time.time(), "signup_ip": ip_key(ip)}
        single = user["signup_ip"] and self.db.settings()["one_per_ip"]
        with self._lock, self.db.connect() as con:
            if role == "owner" and con.execute("SELECT 1 FROM users WHERE role = 'owner'").fetchone():
                raise AccountError("Studio đã có tài khoản chủ.", 409)
            if single and con.execute("SELECT 1 FROM users WHERE signup_ip = ?", (user["signup_ip"],)).fetchone():
                raise AccountError("Mạng này đã có một tài khoản. Hãy đăng nhập tài khoản cũ, hoặc liên hệ quản trị viên để được tạo giúp.", 409)
            if user["email"] and con.execute("SELECT 1 FROM users WHERE email = ?", (user["email"],)).fetchone():
                raise AccountError(EMAIL_TAKEN, 409)
            try:
                con.execute(f"INSERT INTO users ({', '.join(user)}) VALUES ({', '.join(':' + k for k in user)})", user)
            except sqlite3.IntegrityError:
                raise AccountError("Tên đăng nhập này đã có người dùng.", 409) from None
        self._names = None
        if role == "owner":
            self.refresh()
        return self.get(user["id"])

    def get(self, user_id: str) -> dict | None:
        with self.db.connect() as con:
            row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self.public(row) if row else None

    def names(self) -> dict[str, str]:
        if self._names is None:
            with self.db.connect() as con:
                self._names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM users")}
        return self._names

    def owner_id(self) -> str | None:
        """Chỉ có một chủ và không đổi, nên tìm được rồi thì nhớ luôn."""
        if self._owner is None and self.on:
            with self.db.connect() as con:
                row = con.execute("SELECT id FROM users WHERE role = 'owner'").fetchone()
            self._owner = row["id"] if row else None
        return self._owner

    def throttle(self, key: tuple, limit: int, seconds: float) -> None:
        """Ghi một lần thử. Quá nhiều lần trong khoảng thời gian thì từ chối."""
        now = time.time()
        with self._lock:
            if len(self._tries) > 5000:
                self._tries = {k: v for k, v in self._tries.items() if v and v[-1] > now - 3600}
            recent = [t for t in self._tries.get(key, []) if t > now - seconds]
            if len(recent) >= limit:
                raise AccountError(f"Thử quá nhiều lần. Hãy chờ {max(1, round((recent[0] + seconds - now) / 60))} phút.", 429)
            self._tries[key] = [*recent, now]

    def login(self, username: str, password: str, ip: str) -> tuple[dict, str]:
        username = username.strip().lower()
        self.throttle(("ip", ip), 30, 600)
        self.throttle(("login", ip, username), 6, 600)
        with self.db.connect() as con:
            row = con.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not check_password(password, row["password"] if row else _DUMMY) or row is None:
            raise AccountError("Sai tên đăng nhập hoặc mật khẩu.", 401)
        if row["status"] == "locked":
            raise AccountError("Tài khoản này đã bị khoá. Hãy liên hệ quản trị viên.", 403)
        with self._lock:
            self._tries.pop(("login", ip, username), None)
        return self.public(row), self.open_session(row["id"])

    @staticmethod
    def _digest(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def open_session(self, user_id: str) -> str:
        """Database chỉ giữ mã băm, nên lộ database cũng không dùng lại được phiên."""
        token, now = secrets.token_urlsafe(32), time.time()
        with self.db.connect() as con:
            con.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (self._digest(token), user_id, now, now))
            con.execute("UPDATE users SET last_seen = ? WHERE id = ?", (now, user_id))
        return token

    def session(self, token: str | None) -> dict | None:
        if not token:
            return None
        now, digest = time.time(), self._digest(token)
        with self.db.connect() as con:
            row = con.execute("SELECT users.*, sessions.seen_at FROM sessions JOIN users ON users.id = user_id WHERE token = ? AND seen_at > ? "
                              "AND status != 'locked'", (digest, now - SESSION_DAYS * 86400)).fetchone()
            if row and now - row["seen_at"] > 300:
                con.execute("UPDATE sessions SET seen_at = ? WHERE token = ?", (now, digest))
                con.execute("UPDATE users SET last_seen = ? WHERE id = ?", (now, row["id"]))
        return self.public(row) if row else None

    def logout(self, token: str | None) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM sessions WHERE token = ?", (self._digest(token or ""),))

    def change_password(self, user_id: str, old: str, new: str, ip: str) -> str:
        self.throttle(("password", ip, user_id), 6, 600)
        with self.db.connect() as con:
            row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not check_password(old, row["password"]):
            raise AccountError("Mật khẩu hiện tại không đúng.", 422)
        if old == new:
            raise AccountError("Mật khẩu mới phải khác mật khẩu cũ.", 422)
        self._valid_password(row["username"], new)
        self._set_password(user_id, new, False)
        return self.open_session(user_id)

    def _set_password(self, user_id: str, password: str, must_change: bool) -> None:
        with self.db.connect() as con:
            con.execute("UPDATE users SET password = ?, must_change = ? WHERE id = ?", (hash_password(password), must_change, user_id))
            con.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def reset_password(self, user_id: str) -> str:
        """Mật khẩu tạm, chỉ hiện một lần. Khách phải đổi ngay khi đăng nhập."""
        self._customer(user_id)
        temporary = "-".join(code("", 4) for _ in range(3))
        self._set_password(user_id, temporary, True)
        return temporary

    def _customer(self, user_id: str) -> dict:
        user = self.get(user_id)
        if user is None:
            raise AccountError("Không tìm thấy khách này.", 404)
        if user["role"] == "owner":
            raise AccountError("Không làm được việc này với tài khoản chủ.", 409)
        return user

    def set_status(self, user_id: str, status: str, note: str = "") -> dict:
        self._customer(user_id)
        with self.db.connect() as con:
            con.execute("UPDATE users SET status = ?, status_note = ? WHERE id = ?", (status, note, user_id))
            if status == "active":  # mở lại thì bắt đầu đếm vi phạm từ đầu
                con.execute("UPDATE tickets SET status = 'closed' WHERE kind = 'blocked' AND user_id = ?", (user_id,))
            if status == "locked":
                con.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        return self.get(user_id)

    def customers(self) -> list[dict]:
        with self.db.connect() as con:
            rows = con.execute("""SELECT users.*, (SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = users.id) AS balance,
                (SELECT COUNT(*) FROM jobs WHERE user_id = users.id AND status = 'completed') AS videos,
                (SELECT COUNT(*) FROM jobs WHERE user_id = users.id AND status = 'failed') AS failed,
                (SELECT COUNT(*) FROM tickets WHERE user_id = users.id AND kind = 'blocked') AS blocked,
                (SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = users.id AND kind = 'topup') AS topped,
                (SELECT COUNT(*) FROM users o WHERE o.signup_ip = users.signup_ip AND o.id != users.id) AS same_ip
                FROM users ORDER BY role DESC, created_at DESC""").fetchall()
        return [{**self.public(r), **{k: r[k] for k in ("balance", "videos", "failed", "blocked", "topped", "signup_ip", "same_ip")}} for r in rows]

    # --- Ví -------------------------------------------------------------------------------------------

    def balance(self, user_id: str) -> int:
        with self.db.connect() as con:
            return con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = ?", (user_id,)).fetchone()[0]

    def entries(self, user_id: str, limit: int = 100) -> list[dict]:
        with self.db.connect() as con:
            return [{**dict(r), "job_code": job_code(r["job_id"]) if r["job_id"] else None} for r in con.execute(
                "SELECT id, amount, kind, job_id, note, created_at FROM ledger WHERE user_id = ? ORDER BY id DESC LIMIT ?", (user_id, limit))]

    def adjust(self, user_id: str, amount: int, note: str, by: str) -> int:
        if self.get(user_id) is None:
            raise AccountError("Không tìm thấy khách này.", 404)
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = ?", (user_id,)).fetchone()[0] + amount < 0:
                raise AccountError("Ví không đủ để trừ số này.", 409)
            con.execute("INSERT INTO ledger (user_id, amount, kind, note, by_user, created_at) VALUES (?, ?, 'adjust', ?, ?, ?)", (user_id, amount, note, by, time.time()))
        return self.balance(user_id)

    def job_money(self, job_id: str) -> dict:
        with self.db.connect() as con:
            kinds = {r["kind"]: r["amount"] for r in con.execute("SELECT kind, amount FROM ledger WHERE job_id = ?", (job_id,))}
        return {"price_vnd": -kinds["hold"] if "hold" in kinds else None, "refunded": "refund" in kinds}

    def max_active(self, user_id: str) -> int:
        """Số video chưa xong một khách được có cùng lúc. Nạp thật càng nhiều càng cao, tiền thưởng không tính."""
        s = self.db.settings()
        with self.db.connect() as con:
            paid = con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = ? AND kind = 'topup'", (user_id,)).fetchone()[0]
        return max([s["max_active_per_user"], *(t["limit"] for t in s["active_tiers"] if paid >= t["amount"])])

    def free(self, user_id: str) -> dict:
        """Lượt miễn phí. Chủ chịu giá gốc, ví khách không bị trừ. Phải nạp thật đủ mức, để lập nhiều tài khoản cũng vô ích.

        Lượt hỏng được hoàn thì dùng lại được, vì dòng 0₫ của nó đã có dòng hoàn đi kèm."""
        s = self.db.settings()
        with self.db.connect() as con:
            paid = con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = ? AND kind = 'topup'", (user_id,)).fetchone()[0]
            spent = con.execute("SELECT COALESCE(-SUM(amount), 0) FROM ledger WHERE user_id = ? AND kind IN ('hold', 'refund')", (user_id,)).fetchone()[0]
            used = con.execute("SELECT COUNT(*) FROM ledger h WHERE user_id = ? AND kind = 'hold' AND amount = 0 AND NOT EXISTS "
                               "(SELECT 1 FROM ledger r WHERE r.job_id = h.job_id AND r.kind = 'refund')", (user_id,)).fetchone()[0]
        every = s["free_every_vnd"]
        open_now = every > 0 and paid >= s["free_min_topup"]
        return {"left": max(0, spent // every - used) if open_now else 0, "used": used, "seconds": s["free_seconds"], "every": every, "min_topup": s["free_min_topup"],
                "missing": max(0, s["free_min_topup"] - paid), "next": every - spent % every if open_now else None}

    def refund(self, job: dict, note: str, by: str | None = None) -> bool:
        with self.db.connect() as con:
            return con.execute("INSERT OR IGNORE INTO ledger (user_id, amount, kind, job_id, note, by_user, created_at) "
                               "SELECT user_id, -amount, 'refund', job_id, ?, ?, ? FROM ledger WHERE job_id = ? AND kind = 'hold'",
                               (note, by, time.time(), job["id"])).rowcount > 0

    @staticmethod
    def _surely_free(job: dict) -> bool:
        """Chắc chắn không có video nào giao được cho khách. Chưa chắc thì để chủ Studio quyết định."""
        charge = (job["cloud"].get("charge") or {}).get("state")
        return (not job["submitted_at"] or charge in ("none", "released")
                or (job["cloud"].get("remote_status") in ("failed", "expired") and charge != "pending"))

    def sweep(self) -> None:
        """Trả tiền cho video hỏng và báo lỗi về cho chủ. Gọi bao nhiêu lần cũng cho cùng một kết quả."""
        if not self.on:
            return
        with self.db.connect() as con:
            owed = [self.db._job(r) for r in con.execute(
                """SELECT jobs.* FROM jobs JOIN ledger ON ledger.job_id = jobs.id AND ledger.kind = 'hold' WHERE status IN ('failed', 'cancelled')
                   AND NOT EXISTS (SELECT 1 FROM ledger r WHERE r.job_id = jobs.id AND r.kind = 'refund')""")]
            broken = [self.db._job(r) for r in con.execute(
                """SELECT * FROM jobs WHERE status = 'failed' AND finished_at >= ? AND NOT EXISTS
                   (SELECT 1 FROM tickets WHERE job_id = jobs.id AND kind = 'auto')""", (self.since,))]
        for job in owed:
            if self._surely_free(job):
                self.refund(job, "Hoàn token: bạn đã huỷ" if job["status"] == "cancelled" and "khởi động lại" not in (job["error"] or "") else "Hoàn token: video không tạo được")
        for job in broken:
            self.ticket("auto", job["user_id"], job["error"] or "", job["id"])

    # --- Nạp tiền ---------------------------------------------------------------------------------------

    # Yêu cầu nạp đang chờ có ba giai đoạn: open (còn hạn), sent (khách báo đã chuyển, không hết hạn nữa), expired.
    # Hết hạn chỉ là ẩn mã QR. Tiền tới muộn thì chủ vẫn cộng được, vì mã nội dung không đổi.
    LIVE = "topups.status = 'waiting' AND (sent_at IS NOT NULL OR expires_at IS NULL OR expires_at > ?)"

    @staticmethod
    def _phase(row: dict) -> str:
        if row["status"] != "waiting":
            return row["status"]
        return "sent" if row["sent_at"] else "expired" if row["expires_at"] and row["expires_at"] <= time.time() else "open"

    def topup(self, topup_id: str, user_id: str) -> dict:
        with self.db.connect() as con:
            row = con.execute("SELECT * FROM topups WHERE id = ? AND user_id = ?", (topup_id, user_id)).fetchone()
        if row is None:
            raise AccountError("Không tìm thấy yêu cầu nạp.", 404)
        return {**dict(row), "phase": self._phase(dict(row))}

    def _touch(self, topup_id: str, user_id: str, column: str, value: float) -> None:
        with self.db.connect() as con:
            changed = con.execute(f"UPDATE topups SET {column} = ? WHERE id = ? AND user_id = ? AND status = 'waiting' AND sent_at IS NULL",
                                  (value, topup_id, user_id)).rowcount
        if not changed and self.topup(topup_id, user_id)["phase"] != "sent":
            raise AccountError("Yêu cầu này đã được xử lý rồi.", 409)

    def renew_topup(self, topup_id: str, user_id: str, minutes: int) -> None:
        """Hiện lại mã QR. Giữ nguyên mã nội dung, nên lỡ đã chuyển ở lần trước vẫn khớp."""
        if self.topup(topup_id, user_id)["phase"] == "expired":
            self._room(user_id)
        self._touch(topup_id, user_id, "expires_at", time.time() + minutes * 60)

    def topup_sent(self, topup_id: str, user_id: str) -> None:
        self._touch(topup_id, user_id, "sent_at", time.time())

    def _room(self, user_id: str) -> None:
        with self.db.connect() as con:
            if con.execute(f"SELECT COUNT(*) FROM topups WHERE user_id = ? AND {self.LIVE}", (user_id, time.time())).fetchone()[0] >= 3:
                raise AccountError("Bạn đang có 3 yêu cầu nạp chưa xử lý. Hãy chờ hoặc huỷ bớt.", 409)

    def request_topup(self, user_id: str, amount: int, minutes: int = 5) -> dict:
        self._room(user_id)
        now = time.time()
        with self.db.connect() as con:
            row = {"id": uuid.uuid4().hex, "code": code("NAP"), "user_id": user_id, "amount": amount, "status": "waiting", "created_at": now,
                   "expires_at": now + minutes * 60, "sent_at": None}
            con.execute(f"INSERT INTO topups ({', '.join(row)}) VALUES ({', '.join(':' + k for k in row)})", row)
        return row

    def topups(self, user_id: str | None = None, waiting: bool = False) -> list[dict]:
        where, args = ["1 = 1"], []
        if user_id:
            where.append("user_id = ?")
            args.append(user_id)
        if waiting:
            where.append("topups.status = 'waiting'")
        with self.db.connect() as con:
            return [{**dict(r), "phase": self._phase(dict(r))} for r in con.execute(
                f"SELECT topups.*, users.name AS user_name, users.username FROM topups JOIN users ON users.id = user_id WHERE {' AND '.join(where)} "
                "ORDER BY topups.created_at DESC LIMIT 100", args)]

    def bonus(self, amount: int) -> tuple[int, int]:
        """(phần trăm, số tiền tặng) theo mức cao nhất mà khoản nạp đạt tới. Làm tròn xuống."""
        percent = max((t["percent"] for t in self.db.settings()["bonus_tiers"] if amount >= t["amount"]), default=0)
        return percent, amount * percent // 100

    def decide_topup(self, topup_id: str, received: int | None, by: str, note: str = "") -> int:
        """received: số tiền thật sự đã nhận. None: từ chối. Bấm hai lần cũng chỉ cộng một lần. Trả về tiền thưởng.

        Thưởng tính trên tiền thật nhận và nằm ở dòng riêng, nên tổng tiền khách đã nạp vẫn là tiền thật."""
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM topups WHERE id = ?", (topup_id,)).fetchone()
            if row is None:
                raise AccountError("Không tìm thấy yêu cầu nạp.", 404)
            if row["status"] != "waiting":
                raise AccountError("Yêu cầu này đã được xử lý rồi.", 409)
            return self._settle_topup(con, row, received, by, note)

    def _settle_topup(self, con, row, received: int | None, by: str | None, note: str = "") -> int:
        """Chốt một yêu cầu đang chờ, trong giao dịch database của nơi gọi."""
        percent, extra = self.bonus(received or 0)
        now = time.time()
        con.execute("UPDATE topups SET status = ?, received = ?, note = ?, decided_at = ? WHERE id = ?",
                    ("done" if received else "rejected", received, note, now, row["id"]))
        if received:
            con.execute("INSERT INTO ledger (user_id, amount, kind, note, by_user, created_at) VALUES (?, ?, 'topup', ?, ?, ?)",
                        (row["user_id"], received, f"Nạp tiền {row['code']}", by, now))
        if extra:
            con.execute("INSERT INTO ledger (user_id, amount, kind, note, by_user, created_at) VALUES (?, ?, 'adjust', ?, ?, ?)",
                        (row["user_id"], extra, f"{BONUS} {percent}% của {row['code']}", by, now))
        return extra

    def topups_waiting(self) -> str:
        """live: có khách đang nạp. late: chỉ còn mã hết hạn trong 7 ngày. Trống: không có gì."""
        now = time.time()
        with self.db.connect() as con:
            if con.execute(f"SELECT 1 FROM topups WHERE {self.LIVE} AND created_at > ? LIMIT 1", (now, now - 7 * 86400)).fetchone():
                return "live"
            return "late" if con.execute("SELECT 1 FROM topups WHERE status = 'waiting' AND created_at > ? LIMIT 1", (now - 7 * 86400,)).fetchone() else ""

    def auto_credited(self) -> dict:
        with self.db.connect() as con:
            row = con.execute("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM bank_entries WHERE result = 'credited'").fetchone()
        return {"count": row[0], "amount": row[1]}

    def bank_in(self, entry_id: str, amount: int, content: str) -> str:
        """Một khoản tiền vào tài khoản của chủ. Đúng mã và đúng số tiền thì cộng ví; lệch chỗ nào thì để chủ xem.

        Ghi giao dịch và cộng ví nằm chung một giao dịch database, nên đọc lại bao nhiêu lần cũng chỉ cộng một lần.
        Khoản không dính tới khách nào thì không lưu, vì đó là chuyện riêng của chủ."""
        plain = re.sub(r"[^A-Z0-9]", "", content.upper())
        found = sorted(set(TOPUP_CODE.findall(plain)))
        now, money = time.time(), f"{amount:,}₫".replace(",", ".")
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM bank_entries WHERE id = ?", (entry_id,)).fetchone():
                return "seen"
            rows = [r for c in found if (r := con.execute("SELECT * FROM topups WHERE code = ?", (c,)).fetchone())]
            row, problem, result = rows[0] if len(rows) == 1 else None, None, "review"
            if len(rows) > 1:
                problem = f"Tiền vào {money} ghi nhiều mã nạp: {', '.join(r['code'] for r in rows)}. Chưa cộng cho ai."
            elif row is None:
                same = con.execute(f"SELECT 1 FROM topups WHERE amount = ? AND {self.LIVE} LIMIT 1", (amount, now)).fetchone()
                if not same:
                    return "other"
                problem = f"Tiền vào {money} đúng số một khách đang nạp nhưng không có mã. Nội dung: {content.strip()[:200]}. Hỏi khách rồi xác nhận tay."
            elif row["status"] == "waiting" and row["amount"] == amount:
                self._settle_topup(con, row, amount, None)
                result = "credited"
            elif row["status"] == "waiting":
                con.execute("UPDATE topups SET sent_at = COALESCE(sent_at, ?) WHERE id = ?", (now, row["id"]))  # tiền đã tới, không để mã hết hạn
                wanted = f"{row['amount']:,}₫".replace(",", ".")
                problem = f"Mã {row['code']} đặt {wanted} nhưng tiền vào là {money}. Chưa cộng. Bấm Đã nhận tiền ở yêu cầu đó và nhập đúng {money}."
            elif row["status"] == "done" and row["received"] == amount and not con.execute("SELECT 1 FROM bank_entries WHERE topup_id = ? AND result != 'review'", (row["id"],)).fetchone():
                result = "manual"  # chủ đã xác nhận tay khoản này trước đó
            elif row["status"] == "done":
                problem = f"Mã {row['code']} đã cộng rồi nhưng lại có thêm {money} tiền vào. Chưa cộng lần này."
            else:
                problem = f"Mã {row['code']} đã huỷ hoặc bị từ chối nhưng có {money} tiền vào. Chưa cộng."
            con.execute("INSERT INTO bank_entries (id, amount, content, topup_id, result, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (entry_id, amount, content.strip()[:300], row["id"] if row else None, result, now))
            if problem:
                ticket = {"code": code("SC"), "kind": "bank", "user_id": row["user_id"] if row else None, "job_id": None, "message": problem, "status": "open",
                          "created_at": now, "updated_at": now}
                con.execute(f"INSERT INTO tickets ({', '.join(ticket)}) VALUES ({', '.join(':' + k for k in ticket)})", ticket)
        return result

    def cancel_topup(self, topup_id: str, user_id: str) -> None:
        with self.db.connect() as con:
            if not con.execute("UPDATE topups SET status = 'cancelled', decided_at = ? WHERE id = ? AND user_id = ? AND status = 'waiting'",
                               (time.time(), topup_id, user_id)).rowcount:
                raise AccountError("Không huỷ được yêu cầu này.", 409)

    # --- Phiếu: lỗi tự động, khách báo, prompt bị chặn, hệ thống không nhận được video -----------------------

    def ticket(self, kind: str, user_id: str | None, message: str, job_id: str | None = None) -> str:
        now = time.time()
        with self.db.connect() as con:
            if kind in ("system", "blocked"):  # cùng một chuyện thì không báo đi báo lại
                same = con.execute("SELECT code FROM tickets WHERE kind = ? AND message = ? AND user_id IS ? AND status = 'open' AND created_at > ?",
                                   (kind, message, user_id, now - 86400)).fetchone()
                if same:
                    return same["code"]
            row = {"code": code("SC"), "kind": kind, "user_id": user_id, "job_id": job_id, "message": message[:2000], "status": "open",
                   "created_at": now, "updated_at": now}
            con.execute(f"INSERT OR IGNORE INTO tickets ({', '.join(row)}) VALUES ({', '.join(':' + k for k in row)})", row)
        return row["code"]

    def tickets(self, user_id: str | None = None, status: str | None = None, kinds: tuple[str, ...] = ()) -> list[dict]:
        where, args = ["1 = 1"], []
        for column, value in (("tickets.user_id", user_id), ("tickets.status", status)):
            if value:
                where.append(f"{column} = ?")
                args.append(value)
        if kinds:
            where.append(f"kind IN ({', '.join('?' * len(kinds))})")
            args.extend(kinds)
        with self.db.connect() as con:
            return [dict(r) for r in con.execute(
                f"SELECT tickets.*, users.name AS user_name FROM tickets LEFT JOIN users ON users.id = tickets.user_id WHERE {' AND '.join(where)} "
                "ORDER BY tickets.created_at DESC LIMIT 200", args)]

    def answer_ticket(self, ticket_id: int, reply: str | None, status: str) -> None:
        with self.db.connect() as con:
            if not con.execute("UPDATE tickets SET reply = COALESCE(?, reply), status = ?, updated_at = ? WHERE id = ?",
                               (reply or None, status, time.time(), ticket_id)).rowcount:
                raise AccountError("Không tìm thấy phiếu này.", 404)

    def strike(self, user: dict, prompt: str, rule: str, limit: int) -> int:
        """Ghi một lần vi phạm. Đủ số lần trong 24 giờ thì tạm dừng quyền tạo video. Trả về số lần còn lại."""
        self.ticket("blocked", user["id"], f"{rule}: {prompt[:300]}")
        with self.db.connect() as con:
            n = con.execute("SELECT COUNT(*) FROM tickets WHERE kind = 'blocked' AND status = 'open' AND user_id = ? AND created_at > ?",
                            (user["id"], time.time() - 86400)).fetchone()[0]
        if n >= limit and user["role"] != "owner" and user["status"] == "active":
            with self.db.connect() as con:
                con.execute("UPDATE users SET status = 'paused', status_note = ? WHERE id = ?", (f"Tự tạm dừng sau {n} mô tả bị cấm trong 24 giờ.", user["id"]))
        return max(0, limit - n)

    def todo(self) -> int:
        with self.db.connect() as con:
            return con.execute(f"SELECT (SELECT COUNT(*) FROM topups WHERE {self.LIVE}) + (SELECT COUNT(*) FROM tickets WHERE status = 'open')",
                               (time.time(),)).fetchone()[0]

    # --- Dọn dẹp hằng ngày --------------------------------------------------------------------------------

    def backup(self, folder: str = "") -> str:
        """Bản sao database của hôm nay. Có thư mục riêng (ví dụ ổ khác) thì chép thêm một bản."""
        home = self.paths.storage / "backups"
        home.mkdir(exist_ok=True)
        name = time.strftime("studio-%Y-%m-%d.db")
        target = home / name
        if not target.exists():
            partial = target.with_suffix(".part")
            copy = sqlite3.connect(partial)
            try:
                self.db.backup_to(copy)
            finally:
                copy.close()
            os.replace(partial, target)
        for place in (home, Path(folder) if folder else None):
            if place is None or not place.is_dir():
                continue
            if place != home and not (place / name).exists():
                shutil.copy2(target, place / name)
            for old in sorted(place.glob("studio-????-??-??.db"))[:-BACKUPS_KEPT]:
                old.unlink(missing_ok=True)
        return str(target)

    def forget_sessions(self) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM sessions WHERE seen_at < ?", (time.time() - SESSION_DAYS * 86400,))

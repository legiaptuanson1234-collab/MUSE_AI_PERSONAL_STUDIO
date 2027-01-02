"""Lưu trữ: SQLite, hoặc PostgreSQL khi có STUDIO_DATABASE_URL (xem db_postgres.py)."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from . import samples

BASE_VERSION = 8  # các bản tới đây nâng bằng UPGRADE_* bên dưới, chỉ có ở SQLite
# Từ bản 9: mỗi mục là các câu lệnh đưa database lên thêm một bản, viết kiểu SQLite và chạy trên cả PostgreSQL.
# Chỉ thêm vào cuối, không sửa mục đã phát hành. Bảng mới thì ghi thêm tên vào TABLES trong db_postgres.py để được sao lưu.
MIGRATIONS: list[tuple[str, ...]] = []
SCHEMA_VERSION = BASE_VERSION + len(MIGRATIONS)


def latest() -> int:
    return BASE_VERSION + len(MIGRATIONS)

JOBS = """
CREATE TABLE {name} (
    id                 TEXT PRIMARY KEY,
    request_id         TEXT NOT NULL UNIQUE,
    provider           TEXT NOT NULL,
    is_demo            INTEGER NOT NULL,
    mode               TEXT NOT NULL,
    prompt             TEXT NOT NULL,
    ratio              TEXT NOT NULL,
    duration           INTEGER NOT NULL,
    images             TEXT NOT NULL DEFAULT '[]',
    options            TEXT NOT NULL DEFAULT '{{}}',
    status             TEXT NOT NULL CHECK (status IN ('waiting','processing','completed','failed','cancelled')),
    progress           INTEGER,
    error              TEXT,
    video_path         TEXT,
    est_cost_usd       REAL NOT NULL,
    charged_cost_usd   REAL NOT NULL DEFAULT 0,
    provider_job_id    TEXT,
    submitted_at       REAL,
    created_at         REAL NOT NULL,
    finished_at        REAL,
    stage              TEXT,
    metadata           TEXT NOT NULL DEFAULT '{{}}',
    confirmed_cost_usd REAL
);
"""
INDEXES = """
CREATE INDEX jobs_created ON jobs (created_at DESC);
CREATE INDEX jobs_status ON jobs (status);
"""
# Phase 04 -> 05: bước đang chạy, thùng rác và thư viện prompt.
ADD_4 = """
ALTER TABLE jobs ADD COLUMN stage_key TEXT;
ALTER TABLE jobs ADD COLUMN deleted_at REAL;
CREATE TABLE IF NOT EXISTS prompts (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    prompt          TEXT NOT NULL,
    negative_prompt TEXT NOT NULL DEFAULT '',
    category        TEXT NOT NULL DEFAULT '',
    tags            TEXT NOT NULL DEFAULT '[]',
    favorite        INTEGER NOT NULL DEFAULT 0,
    created_at      REAL NOT NULL,
    updated_at      REAL NOT NULL
);
"""
SCHEMA = (JOBS.format(name="jobs") + INDEXES + "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);" + ADD_4
          + "ALTER TABLE jobs ADD COLUMN cloud TEXT;")
# Phase 05 -> 06: một cột JSON cho mọi thứ chỉ API trả tiền mới có (mã chống trùng, giá, tiền thật, âm thanh).
ADD_5 = "ALTER TABLE jobs ADD COLUMN cloud TEXT;"
# Mỗi giao dịch ngân hàng chỉ được dùng một lần: id là mã giao dịch bên SePay. Chỉ lưu khoản liên quan tới khách nạp.
BANK_TABLE = """CREATE TABLE IF NOT EXISTS bank_entries (
    id TEXT PRIMARY KEY, amount INTEGER NOT NULL, content TEXT NOT NULL, topup_id TEXT, result TEXT NOT NULL, created_at REAL NOT NULL
)"""
# Phase 06 -> 07: tài khoản, ví, phiếu và video mẫu. user_id trống là tác vụ của chủ Studio.
ADD_6 = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, name TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL CHECK (role IN ('owner', 'customer')), password TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'paused', 'locked')), status_note TEXT NOT NULL DEFAULT '',
    must_change INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, last_seen REAL, signup_ip TEXT,
    email TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS one_owner ON users (role) WHERE role = 'owner';
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users (id), created_at REAL NOT NULL, seen_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL REFERENCES users (id), amount INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('topup', 'hold', 'refund', 'adjust')), job_id TEXT, note TEXT NOT NULL DEFAULT '',
    by_user TEXT, created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ledger_user ON ledger (user_id);
CREATE UNIQUE INDEX IF NOT EXISTS ledger_once ON ledger (job_id, kind) WHERE job_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS topups (
    id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, user_id TEXT NOT NULL REFERENCES users (id), amount INTEGER NOT NULL,
    received INTEGER, status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, decided_at REAL,
    expires_at REAL, sent_at REAL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, user_id TEXT, job_id TEXT,
    message TEXT NOT NULL, reply TEXT, status TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ticket_once ON tickets (job_id) WHERE kind = 'auto';
""" + samples.TABLE
UPGRADE_3_TO_4 = f"BEGIN;{ADD_4}PRAGMA user_version=4;COMMIT;"

# Phase 02 -> 03: thêm giai đoạn đang chạy và thông tin model.
UPGRADE_1_TO_2 = """
BEGIN;
ALTER TABLE jobs ADD COLUMN stage TEXT;
ALTER TABLE jobs ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}';
PRAGMA user_version=2;
COMMIT;
"""

# Phase 03 -> 04: trạng thái cancelled và mức chi phí người dùng đã xác nhận. SQLite không sửa
# được ràng buộc CHECK nên phải chép sang bảng mới.
_OLD = ("id, request_id, provider, is_demo, mode, prompt, ratio, duration, images, options, status, progress, error, "
        "video_path, est_cost_usd, charged_cost_usd, provider_job_id, submitted_at, created_at, finished_at, stage, metadata")
UPGRADE_2_TO_3 = f"""
BEGIN;
{JOBS.format(name="jobs_new")}
INSERT INTO jobs_new ({_OLD}) SELECT {_OLD} FROM jobs;
DROP TABLE jobs;
ALTER TABLE jobs_new RENAME TO jobs;
{INDEXES}
UPDATE jobs SET status = 'cancelled' WHERE status = 'failed' AND error = 'Bạn đã huỷ tác vụ này.';
PRAGMA user_version=3;
COMMIT;
"""

DEFAULT_SETTINGS = {
    "provider": "mock",
    "reference_provider": "meta",
    "daily_limit_usd": 1.0,
    "monthly_limit_usd": 10.0,
    "per_job_limit_usd": 1.0,
    "limit_applies_to_demo": False,
    "enabled_cloud": [],  # API trả tiền mà người dùng đã bật; mặc định không có
    "argolink_test_mode": True,  # chỉ một video thử cho tới khi người dùng tự tắt
    "usd_vnd": 26300,
    "queue_paused": False,
    "queue_note": "",  # lý do Studio tự tạm dừng
    "studio_name": "MUSE AI PERSONAL STUDIO",
    "theme": "dark",
    "default_ratio": "16:9",
    "default_duration": 5,
    "default_quality": "standard",
    "trash_days": 0,  # 0: không tự xoá hẳn
    # Bán cho khách. 0 đồng nghĩa là chưa đặt giá, khách chưa tạo được video.
    "price_vnd_per_second": 0,
    "lite_price_vnd": 200,  # giá Muse 2.0 Flash, chủ chốt ngày 31/12/2026
    "lite_open": False,  # chỉ chủ bật: điều khoản của nguồn này đòi xin phép trước khi bán lại
    "bonus_tiers": [],  # [{"amount": 200000, "percent": 5}]: nạp từ mức này thì tặng thêm; trống là không tặng
    "free_every_vnd": 0,  # khách tiêu mỗi mức này thì được một lượt miễn phí; 0 là không tặng
    "free_min_topup": 200000,  # tổng tiền thật đã nạp phải tới mức này mới có lượt
    "free_seconds": 5,  # mỗi lượt dài tối đa
    "min_margin_percent": 0,  # không cho lưu giá hay ưu đãi có lãi thấp hơn mức này; 0 là không chặn
    "signup_open": True,
    "one_per_ip": True,  # mỗi IP chỉ tự tạo được một tài khoản
    "max_active_per_user": 3,
    "active_tiers": [],  # [{"amount": 200000, "limit": 8}]: nạp tổng từ mức này thì được tạo cùng lúc nhiều hơn
    "parallel_videos": 1,
    "strike_limit": 3,  # số mô tả bị cấm trong 24 giờ trước khi tạm dừng tài khoản
    "keep_days": 0,  # 0: giữ video của khách mãi
    "keep_minutes": 0,  # lớn hơn 0 thì tính theo phút, thay cho keep_days
    "flow_keep_minutes": 60,  # video làm ở trang Quy trình: đếm từ cảnh cuối cùng, không ngắn hơn hạn chung
    "keep_grace": 0,  # số giây tối thiểu còn lại cho video đã có trước lúc đổi hạn (keep_since)
    "keep_since": 0,  # lúc bật hoặc rút ngắn hạn giữ: video có sẵn được tính hạn từ lúc này, để khách kịp tải
    "pack_done": [],  # những món trong gói mẫu đã cài ở máy này (sample_pack.py)
    "backup_dir": "",
    "contact": "",
    "group_url": "",  # link nhóm Zalo cho khách
    "auto_topup": False,  # chủ bật sau khi dán khoá; đọc tiền về qua SePay (bank.py)
    "bank_cursor": 0,  # giao dịch cuối cùng đã xem
    "bank_bin": "", "topup_minutes": 5, "bank_name": "", "bank_account": "", "bank_holder": "", "has_qr": False,
}

ACTIVE = ("waiting", "processing")
_COLUMNS = {
    "status", "progress", "error", "video_path", "charged_cost_usd",
    "provider_job_id", "submitted_at", "finished_at", "stage", "metadata", "stage_key", "deleted_at",
    "prompt", "ratio", "duration", "images", "mode", "options", "est_cost_usd", "confirmed_cost_usd", "provider", "is_demo", "cloud",
}


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.accounts_on = False  # Accounts bật lên khi đã có tài khoản chủ
        self.pg = None
        if url := os.environ.get("STUDIO_DATABASE_URL"):
            self._open_postgres(url)
        else:
            self._open_sqlite()
        with self.connect() as con:
            self._add_late_parts(con)

    def _open_postgres(self, url: str) -> None:
        from .db_postgres import Postgres  # cần gói psycopg, chỉ có trong ảnh Docker

        store = Postgres(url, self.path.parent)
        source = None
        if self.path.is_file():  # dữ liệu SQLite cũ: nâng lên bản mới nhất rồi chép sang một lần
            self._open_sqlite()
            with self.connect() as con:
                self._add_late_parts(con)
            source = sqlite3.connect(self.path)
        script = SCHEMA + ADD_6 + "ALTER TABLE jobs ADD COLUMN user_id TEXT;CREATE INDEX jobs_user ON jobs (user_id, created_at DESC);"
        try:
            store.create(script, source, samples.seed, MIGRATIONS, latest())
        finally:
            if source is not None:
                source.close()
        self.pg = store
        version = store.version(BASE_VERSION)
        self._not_newer(version)
        if version < latest():
            copy = sqlite3.connect(self.path.with_name(f"studio.v{version}.bak.db"))
            try:
                self.backup_to(copy, version)
            finally:
                copy.close()
            store.migrate(version, MIGRATIONS[version - BASE_VERSION:])

    @staticmethod
    def _not_newer(version: int) -> None:
        if version > latest():
            raise RuntimeError(f"Database có phiên bản {version}, ứng dụng cần {latest()}.")

    @staticmethod
    def _migrate(con: sqlite3.Connection, start: int, end: int) -> None:
        """Nâng SQLite từng bản một. Mỗi bản là một giao dịch: lỗi thì về nguyên bản trước."""
        con.commit()
        for version in range(start + 1, end + 1):
            con.execute("BEGIN IMMEDIATE")
            try:
                for statement in MIGRATIONS[version - BASE_VERSION - 1]:
                    con.execute(statement)
                con.execute(f"PRAGMA user_version={version}")
                con.commit()
            except BaseException:
                con.rollback()
                raise

    def backup_to(self, target: sqlite3.Connection, version: int | None = None) -> None:
        """Chép toàn bộ dữ liệu vào một file SQLite, dù đang dùng loại database nào."""
        if self.pg is None:
            with self.connect() as con:
                con.backup(target)
            return
        target.row_factory = sqlite3.Row
        target.executescript(SCHEMA)
        self._add_accounts(target)
        self._migrate(target, BASE_VERSION, version or latest())
        self._add_late_parts(target)
        self.pg.export(target)

    def _open_sqlite(self) -> None:
        with self.connect() as con:
            con.execute("PRAGMA journal_mode=WAL")
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                con.executescript(SCHEMA)
                self._add_accounts(con)
            self._not_newer(version)
            if version == 1:
                self._backup(con, "studio.phase02.bak.db")
                con.executescript(UPGRADE_1_TO_2)
            if version in (1, 2):
                self._backup(con, "studio.phase03.bak.db")
                con.executescript(UPGRADE_2_TO_3)
            if version in (1, 2, 3):
                self._backup(con, "studio.phase04.bak.db")
                con.executescript(UPGRADE_3_TO_4)
            if version in (1, 2, 3, 4):
                self._backup(con, "studio.phase05.bak.db")
                if "cloud" not in {r["name"] for r in con.execute("PRAGMA table_info(jobs)")}:
                    con.execute(ADD_5)
                con.execute("PRAGMA user_version=5")
            if version in (1, 2, 3, 4, 5):
                self._backup(con, "studio.phase06.bak.db")
                self._add_accounts(con)
            if version in (6, 7):  # IP lúc khách tự tạo tài khoản
                self._backup(con, f"studio.phase0{version + 1}.bak.db")
                if "signup_ip" not in {r["name"] for r in con.execute("PRAGMA table_info(users)")}:
                    con.execute("ALTER TABLE users ADD COLUMN signup_ip TEXT")
            if version == 6:  # hạn của mã nạp tiền và lúc khách báo đã chuyển
                have = {r["name"] for r in con.execute("PRAGMA table_info(topups)")}
                for column in ("expires_at", "sent_at"):
                    if column not in have:
                        con.execute(f"ALTER TABLE topups ADD COLUMN {column} REAL")
            if version in (6, 7):
                con.execute(f"PRAGMA user_version={BASE_VERSION}")
            now = con.execute("PRAGMA user_version").fetchone()[0]
            if now < latest():
                if version:
                    con.commit()
                    self._backup(con, f"studio.v{now}.bak.db")
                self._migrate(con, now, latest())

    @staticmethod
    def _add_accounts(con: sqlite3.Connection) -> None:
        con.executescript(ADD_6)
        if "user_id" not in {r["name"] for r in con.execute("PRAGMA table_info(jobs)")}:
            con.execute("ALTER TABLE jobs ADD COLUMN user_id TEXT")
        con.execute("CREATE INDEX IF NOT EXISTS jobs_user ON jobs (user_id, created_at DESC)")
        samples.seed(con)
        con.execute(f"PRAGMA user_version={BASE_VERSION}")

    @staticmethod
    def _add_late_parts(con) -> None:
        """Thêm cột email, cài đặt của video mẫu và bảng giao dịch ngân hàng cho database cũ. Chỉ thêm, không đổi dữ liệu có sẵn, nên không lên số phiên bản."""
        con.execute("BEGIN IMMEDIATE")
        if "email" not in {c[0] for c in con.execute("SELECT * FROM users LIMIT 0").description}:
            con.execute("ALTER TABLE users ADD COLUMN email TEXT NOT NULL DEFAULT ''")
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users (email) WHERE email != ''")
        if "setup" not in {c[0] for c in con.execute("SELECT * FROM samples LIMIT 0").description}:
            con.execute("ALTER TABLE samples ADD COLUMN setup TEXT NOT NULL DEFAULT ''")
        con.execute(BANK_TABLE.replace(" REAL", " double precision") if not isinstance(con, sqlite3.Connection) else BANK_TABLE)

    def _backup(self, con: sqlite3.Connection, name: str) -> None:
        backup = sqlite3.connect(self.path.with_name(name))
        try:
            con.backup(backup)
        finally:
            backup.close()

    @contextmanager
    def connect(self):
        if self.pg is not None:
            with self.pg.connect() as con:
                yield con
            return
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.create_function("fold", 1, fold, deterministic=True)
        try:
            with con:
                yield con
        finally:
            con.close()

    @staticmethod
    def _job(row: sqlite3.Row | None) -> dict | None:
        if row is None:
            return None
        job = dict(row)
        job["images"] = json.loads(job["images"])
        job["options"] = json.loads(job["options"])
        job["metadata"] = json.loads(job["metadata"])
        job["cloud"] = json.loads(job["cloud"] or "{}")
        job["is_demo"] = bool(job["is_demo"])
        return job

    def insert_job(self, job: dict) -> None:
        self.insert_jobs([job])

    def insert_jobs(self, jobs: list[dict], hold: int | None = None) -> bool:
        """Ghi tất cả hoặc không ghi gì. hold: số tiền giữ trong ví cho mỗi tác vụ; ví thiếu thì trả về False.
        0 là lượt miễn phí: vẫn ghi một dòng 0₫ để đếm lượt đã dùng. None là không dính tới ví."""
        rows = [{**j, "images": json.dumps(j["images"]), "options": json.dumps(j["options"])} for j in jobs]
        names = ", ".join(rows[0])
        marks = ", ".join(f":{k}" for k in rows[0])
        with self.connect() as con:
            if hold is not None:
                con.execute("BEGIN IMMEDIATE")  # đọc số dư và trừ tiền phải liền một mạch
                balance = con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE user_id = ?", (rows[0]["user_id"],)).fetchone()[0]
                if balance < hold * len(rows):
                    return False
                con.executemany("INSERT INTO ledger (user_id, amount, kind, job_id, note, created_at) VALUES (?, ?, 'hold', ?, ?, ?)",
                                [(r["user_id"], -hold, r["id"], "Tạo video" if hold else "Lượt miễn phí", r["created_at"]) for r in rows])
            con.executemany(f"INSERT INTO jobs ({names}) VALUES ({marks})", rows)
        return True

    def update_job(self, job_id: str, **changes) -> None:
        unknown = set(changes) - _COLUMNS
        if unknown:
            raise ValueError(f"Cột không được sửa: {unknown}")
        for key in ("metadata", "images", "options", "cloud"):
            if key in changes:
                changes[key] = json.dumps(changes[key], ensure_ascii=False)
        sets = ", ".join(f"{k} = :{k}" for k in changes)
        with self.connect() as con:
            con.execute(f"UPDATE jobs SET {sets} WHERE id = :id", {**changes, "id": job_id})

    def get_job(self, job_id: str) -> dict | None:
        with self.connect() as con:
            return self._job(con.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())

    def get_by_request(self, request_id: str) -> dict | None:
        with self.connect() as con:
            return self._job(con.execute("SELECT * FROM jobs WHERE request_id = ?", (request_id,)).fetchone())

    def just_finished(self, user_id: str, limit: int = 30) -> list[dict]:
        """Video vừa xong hoặc vừa lỗi của một khách, để trang báo cho họ. Bỏ những video tự huỷ."""
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT id, status, finished_at FROM jobs WHERE user_id = ? AND deleted_at IS NULL AND finished_at IS NOT NULL "
                                                 "AND status IN ('completed', 'failed') ORDER BY finished_at DESC LIMIT ?", (user_id, limit))]

    def list_jobs(self, status: str | None = None, limit: int = 200, offset: int = 0) -> list[dict]:
        where, args = ("AND status = ?", [status]) if status else ("", [])
        with self.connect() as con:
            rows = con.execute(
                f"SELECT * FROM jobs WHERE deleted_at IS NULL {where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?", [*args, limit, offset])
            return [self._job(r) for r in rows]

    def search(self, *, q: str = "", provider: str | None = None, mode: str | None = None, statuses: tuple[str, ...] = (),
               since: float | None = None, until: float | None = None, user_id: str | None = None, oldest: bool = False, deleted: bool = False,
               limit: int = 60, offset: int = 0) -> tuple[list[dict], int]:
        """Tìm không phân biệt hoa thường và dấu tiếng Việt. Trả về (một trang, tổng số khớp)."""
        where = ["deleted_at IS NOT NULL AND video_path IS NOT NULL" if deleted else "deleted_at IS NULL"]
        args: list = []
        if re.fullmatch(r"#?[0-9A-Fa-f]{8,32}", q.strip()):  # tìm theo mã video
            where.append("id LIKE ?")
            args.append(q.strip().lstrip("#").lower() + "%")
            q = ""
        for word in fold(q).split():
            where.append("instr(fold(prompt), ?) > 0")
            args.append(word)
        for column, value in (("provider", provider), ("mode", mode), ("user_id", user_id)):
            if value:
                where.append(f"{column} = ?")
                args.append(value)
        if statuses:
            where.append(f"status IN ({', '.join('?' * len(statuses))})")
            args.extend(statuses)
        if since is not None:
            where.append("created_at >= ?")
            args.append(since)
        if until is not None:
            where.append("created_at < ?")
            args.append(until)
        condition = " AND ".join(where)
        order = "ASC" if oldest else "DESC"
        with self.connect() as con:
            total = con.execute(f"SELECT COUNT(*) FROM jobs WHERE {condition}", args).fetchone()[0]
            rows = con.execute(f"SELECT * FROM jobs WHERE {condition} ORDER BY created_at {order}, id LIMIT ? OFFSET ?",
                               [*args, limit, offset])
            return [self._job(r) for r in rows], total

    def prompt_history(self, limit: int = 50) -> list[dict]:
        """Prompt đã dùng, mới nhất trước, mỗi nội dung một dòng."""
        with self.connect() as con:
            return [dict(r) for r in con.execute(
                """SELECT prompt, COALESCE(json_extract(options, '$.negative_prompt'), '') AS negative_prompt,
                          MAX(created_at) AS used_at, COUNT(*) AS times
                   FROM jobs GROUP BY prompt, negative_prompt ORDER BY used_at DESC LIMIT ?""", (limit,))]

    # --- Thư viện prompt ----------------------------------------------------------

    @staticmethod
    def _prompt(row: sqlite3.Row | None) -> dict | None:
        return {**dict(row), "tags": json.loads(row["tags"]), "favorite": bool(row["favorite"])} if row else None

    def prompts(self) -> list[dict]:
        with self.connect() as con:
            return [self._prompt(r) for r in con.execute("SELECT * FROM prompts ORDER BY favorite DESC, updated_at DESC")]

    def get_prompt(self, prompt_id: str) -> dict | None:
        with self.connect() as con:
            return self._prompt(con.execute("SELECT * FROM prompts WHERE id = ?", (prompt_id,)).fetchone())

    def save_prompt(self, row: dict) -> None:
        row = {**row, "tags": json.dumps(row["tags"], ensure_ascii=False)}
        names = ", ".join(row)
        updates = ", ".join(f"{k} = excluded.{k}" for k in row if k not in ("id", "created_at"))
        with self.connect() as con:
            con.execute(f"INSERT INTO prompts ({names}) VALUES ({', '.join(':' + k for k in row)}) "
                        f"ON CONFLICT(id) DO UPDATE SET {updates}", row)

    def delete_prompt(self, prompt_id: str) -> bool:
        with self.connect() as con:
            return con.execute("DELETE FROM prompts WHERE id = ?", (prompt_id,)).rowcount > 0

    def daily(self, since: float) -> list[dict]:
        """Số tác vụ và chi phí theo ngày (giờ địa phương), tính cả video đã xoá."""
        with self.connect() as con:
            return [dict(r) for r in con.execute(
                """SELECT date(created_at, 'unixepoch', 'localtime') AS day, provider,
                          SUM(status = 'completed') AS completed, SUM(status = 'failed') AS failed,
                          SUM(status = 'cancelled') AS cancelled, SUM(status IN ('waiting', 'processing')) AS active,
                          SUM(charged_cost_usd) AS charged_usd, SUM(est_cost_usd) AS estimated_usd
                   FROM jobs WHERE created_at >= ? GROUP BY day, provider ORDER BY day""", (since,))]

    def active_jobs(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM jobs WHERE status IN ('waiting','processing') ORDER BY created_at, id")
            return [self._job(r) for r in rows]

    def provider_jobs(self, provider: str) -> list[dict]:
        """Mọi tác vụ của một nhà cung cấp, kể cả đã xoá khỏi thư viện."""
        with self.connect() as con:
            return [self._job(r) for r in con.execute("SELECT * FROM jobs WHERE provider = ? ORDER BY created_at DESC", (provider,))]

    def counts(self, since: float = 0) -> dict:
        with self.connect() as con:
            row = con.execute(
                """SELECT COUNT(*) AS total,
                          COALESCE(SUM(status = 'waiting'), 0) AS waiting,
                          COALESCE(SUM(status = 'processing'), 0) AS processing,
                          COALESCE(SUM(status = 'completed'), 0) AS completed,
                          COALESCE(SUM(status = 'failed'), 0) AS failed,
                          COALESCE(SUM(status = 'cancelled'), 0) AS cancelled,
                          COALESCE(SUM(CASE WHEN status = 'completed' THEN duration END), 0) AS seconds,
                          COALESCE(SUM(charged_cost_usd), 0) AS charged_usd,
                          COALESCE(SUM(est_cost_usd), 0) AS estimated_usd
                   FROM jobs WHERE created_at >= ?""", (since,)).fetchone()
            return dict(row)

    def by_provider(self) -> list[dict]:
        with self.connect() as con:
            return [dict(r) for r in con.execute(
                """SELECT provider, COUNT(*) AS total, SUM(status = 'completed') AS completed,
                          SUM(status = 'failed') AS failed,
                          COALESCE(SUM(CASE WHEN status = 'completed'
                              THEN COALESCE(CAST(json_extract(metadata, '$.video_seconds') AS REAL), duration) END), 0) AS output_seconds,
                          AVG(CASE WHEN status = 'completed' THEN CAST(json_extract(metadata, '$.render_seconds') AS REAL) END) AS avg_render_seconds,
                          SUM(est_cost_usd) AS estimated_usd, SUM(charged_cost_usd) AS charged_usd
                   FROM jobs GROUP BY provider ORDER BY provider""")]

    def committed_usd(self, since: float, exclude: list[str]) -> float:
        """Tiền đã chi hoặc đã cam kết từ mốc since, trừ các nhà cung cấp trong exclude.

        Tác vụ bị huỷ khi còn đang chờ chưa hề gửi đi nên không tính. Tác vụ ArgoLink cũng không tính
        nếu đã chắc chắn không mất tiền (bị từ chối, hoặc ví đã được trả lại).
        """
        marks = ", ".join("?" * len(exclude))
        with self.connect() as con:
            return con.execute(
                f"""SELECT COALESCE(SUM(est_cost_usd), 0) FROM jobs
                    WHERE created_at >= ? AND provider NOT IN ({marks})
                      AND NOT (status = 'cancelled' AND submitted_at IS NULL)
                      AND COALESCE(json_extract(cloud, '$.charge.state'), '') NOT IN ('none', 'released')""", (since, *exclude)).fetchone()[0]

    def settings(self) -> dict:
        with self.connect() as con:
            saved = {r["key"]: json.loads(r["value"]) for r in con.execute("SELECT key, value FROM settings")}
        return {k: saved.get(k, v) for k, v in DEFAULT_SETTINGS.items()}

    def save_settings(self, changes: dict) -> None:
        with self.connect() as con:
            con.executemany(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                [(k, json.dumps(v)) for k, v in changes.items() if k in DEFAULT_SETTINGS])


def fold(text: str | None) -> str:
    """Bỏ hoa thường và dấu: "Đêm Mưa" -> "dem mua"."""
    plain = unicodedata.normalize("NFD", (text or "").casefold().replace("đ", "d"))
    return "".join(c for c in plain if not unicodedata.combining(c))


def day_start(now: float | None = None) -> float:
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


def month_start(now: float | None = None) -> float:
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))

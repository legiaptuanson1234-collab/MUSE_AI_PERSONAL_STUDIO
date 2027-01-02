"""Đường vào cho đăng nhập, khách hàng và phần quản lý khách.

Phân quyền là chặn mặc định: khách chỉ tới được những đường ghi trong `allowed`. Lời trả cho khách không bao giờ có tên
nhà cung cấp, giá gốc, số dư hay lỗi kỹ thuật; những thứ đó đi vào phiếu cho chủ Studio.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from . import config, content_rules, reasons, samples, vietqr
from .accounts import BONUS, AccountError, job_code
from .credentials import KEY
from .db import ACTIVE
from .providers.argolink_client import ApiError, NetworkProblem
from .providers.base import ProviderError, Unsupported
from .providers.manager import BudgetExceeded
from .service import NotEnoughMoney

COOKIE = "studio_session"
MIN_SETUP_CODE = 12
SETUP_CALLS = {("GET", "/api/auth/state"), ("POST", "/api/auth/setup")}  # mở khi chưa có chủ trên mạng công cộng
PUBLIC_FILES = {"/login.html", "/auth.js", "/ui.js", "/styles.css", "/icon.svg", "/theme.js", "/lang.js"}
CUSTOMER_FILES = {"/app.html", "/khach.js", "/hangloat.js", "/quytrinh.js", "/demo.js"}
JOB_MEDIA = re.compile(r"/media/(?:videos|thumbs)/([0-9a-f]{32})")
UPLOAD_MEDIA = re.compile(r"/media/uploads/[0-9a-f]{32}\.[a-z0-9]{3,4}")
TYPES_IMAGE = re.compile(r"\.(?:png|jpg)$")
SAMPLE_ID = re.compile(r"[a-z0-9-]{3,40}")
MAX_SAMPLE_BYTES = 200 * 1024 * 1024
GIFT_PAUSED = "Video miễn phí đang tạm nghỉ. Lượt của bạn vẫn còn, bạn quay lại sau nhé."
BUSY = "Hệ thống tạm thời chưa tạo được video. Quản trị viên đã được báo, và bạn chưa bị trừ token."
# Mô hình khách thấy: mã -> (tên hiện cho khách, nguồn thật). Tên nguồn thật không bao giờ được gửi cho khách.
MODELS = {"main": ("Muse 2.0 Plus", "argolink"), "lite": ("Muse 2.0 Flash", "apimax")}
WORDS_ONLY = "Muse 2.0 Flash chỉ tạo từ mô tả. Muốn dùng ảnh người mẫu hay ảnh sản phẩm, hãy chọn Muse 2.0 Plus."  # chủ chốt ngày 31/12/2026
GIFT_WORDS_ONLY = "Video miễn phí chỉ tạo từ mô tả, không dùng ảnh."
GIFT_NAME = "Muse 2.0"  # video tặng chạy nguồn của Flash, nên chỉ ghi tên dòng, không ghi Plus
SHOWN_AS = {source: kind for kind, (_, source) in MODELS.items()}
MIN_TOPUP, MAX_TOPUP = 10_000, 50_000_000

Money = Annotated[int, Field(ge=1, le=MAX_TOPUP)]
Name = Annotated[str, Field(max_length=60)]
RefName = Annotated[str, Field(pattern=r"^[0-9a-f]{32}\.(png|jpg|mp4|mov|wav|mp3)$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(Strict):
    username: Annotated[str, Field(max_length=60)]
    password: SecretStr


class SignupIn(LoginIn):
    name: Name = ""
    contact: Annotated[str, Field(max_length=120)] = ""
    email: Annotated[str, Field(max_length=200)] = ""
    accepted_rules: bool = False


class SetupIn(SignupIn):
    setup_code: SecretStr = SecretStr("")


class EmailIn(Strict):
    email: Annotated[str, Field(max_length=200)]


class PasswordIn(Strict):
    old: SecretStr
    new: SecretStr


class VideoIn(Strict):
    mode: Literal[config.JOB_MODES]
    prompt: Annotated[str, Field(min_length=1, max_length=config.MAX_PROMPT_CHARS)]
    ratio: Literal[config.JOB_RATIOS]
    duration: Annotated[int, Field(ge=4, le=30)]
    images: Annotated[list[RefName], Field(max_length=config.MAX_REF_IMAGES)] = []
    ref_videos: Annotated[list[RefName], Field(max_length=5)] = []
    ref_audios: Annotated[list[RefName], Field(max_length=5)] = []
    audio: bool = True
    model: Literal[tuple(MODELS)] = "main"


class OrderIn(VideoIn):
    request_id: Annotated[str, Field(pattern=r"^[0-9A-Za-z-]{8,64}$")]
    confirmed_vnd: Annotated[int, Field(ge=0)]  # giá khách đã thấy và đồng ý
    free: bool = False  # dùng một lượt miễn phí
    flow: bool = False  # làm ở trang Quy trình: giữ tới khi các cảnh xong hết


class BulkItem(Strict):
    prompt: Annotated[str, Field(min_length=1, max_length=config.MAX_PROMPT_CHARS)]
    images: Annotated[list[RefName], Field(max_length=config.MAX_REF_IMAGES)] = []


class BulkIn(Strict):
    """Một loạt video cùng khung hình và độ dài. Có ảnh thì làm theo ảnh mẫu, không có thì làm từ mô tả."""
    request_id: Annotated[str, Field(pattern=r"^[0-9A-Za-z-]{8,40}$")]
    items: Annotated[list[BulkItem], Field(min_length=1, max_length=config.MAX_BULK)]
    ratio: Literal["9:16", "16:9", "1:1"]
    duration: Annotated[int, Field(ge=4, le=30)]
    audio: bool = True
    model: Literal[tuple(MODELS)] = "main"
    confirmed_vnd: Annotated[int, Field(ge=0)]  # tổng tiền cả loạt khách đã thấy và đồng ý
    has_rights: bool = False  # có quyền dùng ảnh, và người trong ảnh đồng ý


class JoinIn(Strict):
    ids: Annotated[list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]], Field(min_length=2, max_length=config.MAX_JOIN)]


class TopupIn(Strict):
    amount: Annotated[int, Field(ge=MIN_TOPUP, le=MAX_TOPUP)]


class ReportIn(Strict):
    message: Annotated[str, Field(min_length=3, max_length=1000)]
    job_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")] | None = None


class DecideIn(Strict):
    received: Money | None = None
    note: Annotated[str, Field(max_length=200)] = ""


class BankKeyIn(Strict):
    api_key: SecretStr


class SwitchIn(Strict):
    on: bool


class AdjustIn(Strict):
    amount: Annotated[int, Field(ge=-MAX_TOPUP, le=MAX_TOPUP)]
    note: Annotated[str, Field(min_length=1, max_length=200)]


class StatusIn(Strict):
    status: Literal["active", "paused", "locked"]
    note: Annotated[str, Field(max_length=200)] = ""


class AnswerIn(Strict):
    reply: Annotated[str, Field(max_length=1000)] = ""
    status: Literal["open", "closed"] = "closed"


class Tier(Strict):
    amount: Annotated[int, Field(ge=MIN_TOPUP, le=MAX_TOPUP)]
    percent: Annotated[int, Field(ge=1, le=50)]


class Room(Strict):
    amount: Annotated[int, Field(ge=MIN_TOPUP, le=MAX_TOPUP)]
    limit: Annotated[int, Field(ge=1, le=10)]


class ShopIn(Strict):
    price_vnd_per_second: Annotated[int, Field(ge=0, le=1_000_000)] | None = None
    lite_price_vnd: Annotated[int, Field(ge=0, le=1_000_000)] | None = None
    lite_open: bool | None = None
    bonus_tiers: Annotated[list[Tier], Field(max_length=5)] | None = None
    free_every_vnd: Annotated[int, Field(ge=0, le=MAX_TOPUP)] | None = None
    free_min_topup: Annotated[int, Field(ge=MIN_TOPUP, le=MAX_TOPUP)] | None = None
    min_margin_percent: Annotated[int, Field(ge=0, le=80)] | None = None
    one_per_ip: bool | None = None
    free_seconds: Annotated[int, Field(ge=4, le=15)] | None = None
    signup_open: bool | None = None
    parallel_videos: Annotated[int, Field(ge=1, le=5)] | None = None
    max_active_per_user: Annotated[int, Field(ge=1, le=10)] | None = None
    active_tiers: Annotated[list[Room], Field(max_length=4)] | None = None
    strike_limit: Annotated[int, Field(ge=1, le=20)] | None = None
    keep_days: Literal[0, 1, 3, 7, 30, 60, 90] | None = None
    keep_minutes: Literal[0, 2, 3, 5, 10, 15, 30, 60, 180, 720] | None = None
    flow_keep_minutes: Literal[15, 30, 60, 120, 360, 720, 1440] | None = None
    backup_dir: Annotated[str, Field(max_length=260)] | None = None
    contact: Annotated[str, Field(max_length=200)] | None = None
    group_url: Annotated[str, Field(max_length=200)] | None = None
    bank_bin: Annotated[str, Field(pattern=r"^(\d{6})?$")] | None = None
    topup_minutes: Literal[5, 10, 15, 30, 60] | None = None
    bank_name: Annotated[str, Field(max_length=80)] | None = None
    bank_account: Annotated[str, Field(max_length=40)] | None = None
    bank_holder: Annotated[str, Field(max_length=80)] | None = None


class SampleIn(Strict):
    title: Annotated[str, Field(min_length=1, max_length=80)]
    note: Annotated[str, Field(max_length=160)] = ""
    prompt: Annotated[str, Field(max_length=config.MAX_PROMPT_CHARS)] = ""
    ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    duration: Annotated[int, Field(ge=4, le=30)] = 4
    hidden: bool = False
    share_files: bool | None = None  # None: giữ nguyên lựa chọn cũ


class FromJobIn(Strict):
    job_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class SampleFromJobIn(FromJobIn):
    title: Annotated[str, Field(min_length=1, max_length=80)]
    note: Annotated[str, Field(max_length=160)] = ""
    prompt: Annotated[str, Field(min_length=1, max_length=config.MAX_PROMPT_CHARS)]
    ratio: Literal["16:9", "9:16", "1:1"]
    hidden: bool = False
    share_files: bool = False  # cho khách dùng luôn ảnh, video, giọng của video gốc


def install(app: FastAPI, studio, upload_reference, argolink) -> None:
    accounts, db, bank = studio.accounts, studio.db, app.state.bank
    creating = threading.Lock()

    # Mở ra mạng mà chưa có chủ thì ai vào trước cũng thành chủ. Khi đó khoá mọi thứ, chỉ nhận người có mã thiết lập.
    setup_code = ""
    if config.public() and not accounts.on:
        given = os.environ.get("STUDIO_SETUP_TOKEN", "").strip()
        setup_code = given if len(given) >= MIN_SETUP_CODE else secrets.token_urlsafe(18)

    def locked() -> bool:
        return bool(setup_code) and not accounts.on

    def announce_setup() -> None:
        """In ra màn hình của container, không ghi vào file log. Mã tự sinh đổi mỗi lần mở lại và hết tác dụng khi có chủ."""
        if not locked():
            return
        if setup_code == os.environ.get("STUDIO_SETUP_TOKEN", "").strip():
            print("Studio chưa có chủ. Mở trang web và nhập STUDIO_SETUP_TOKEN để tạo tài khoản chủ.", flush=True)
            return
        if os.environ.get("STUDIO_SETUP_TOKEN"):
            print(f"STUDIO_SETUP_TOKEN ngắn hơn {MIN_SETUP_CODE} ký tự nên không dùng.", flush=True)
        print(f"Studio chưa có chủ. Mã thiết lập: {setup_code}", flush=True)

    app.state.announce_setup = announce_setup

    # --- Ai được vào đâu -------------------------------------------------------------------------------

    def owns(user: dict, job_id: str) -> bool:
        job = db.get_job(job_id)
        return bool(job and job["user_id"] == user["id"] and not job["deleted_at"])

    def allowed(user: dict, method: str, path: str) -> bool:
        if path in CUSTOMER_FILES or path.startswith("/api/my"):
            return True
        if method not in ("GET", "HEAD"):
            return False
        if path == "/api/samples" or path.startswith("/media/samples/") or UPLOAD_MEDIA.fullmatch(path):
            return True  # tên file tải lên là 32 ký tự ngẫu nhiên, chỉ người tải lên biết
        found = JOB_MEDIA.fullmatch(path)
        return bool(found and owns(user, found.group(1)))

    def gate(request: Request) -> JSONResponse | RedirectResponse | None:
        path, method = request.url.path, request.method
        request.state.user = None
        if locked():
            if path in PUBLIC_FILES or (method, path) in SETUP_CALLS or (method in ("GET", "HEAD") and path == "/api/health"):
                return None
            if path.startswith(("/api/", "/media/")):
                return JSONResponse({"detail": "Studio chưa thiết lập xong."}, 403)
            return RedirectResponse("/login.html", 303)
        if not accounts.on:
            return None
        user = request.state.user = accounts.session(request.cookies.get(COOKIE))
        if path in PUBLIC_FILES or path == "/api/health" or path.startswith("/api/auth/"):
            return None
        data = path.startswith(("/api/", "/media/"))
        if user is None:
            return JSONResponse({"detail": "Hãy đăng nhập."}, 401) if data else RedirectResponse("/login.html", 303)
        if user["must_change"]:
            return JSONResponse({"detail": "Hãy đổi mật khẩu tạm trước."}, 403) if data else RedirectResponse("/login.html", 303)
        if user["role"] == "owner" or allowed(user, method, path):
            return None
        if data:
            return JSONResponse({"detail": "Bạn không có quyền vào phần này."}, 403)
        return RedirectResponse("/app.html", 303) if path in ("/", "/index.html") else JSONResponse({"detail": "Không tìm thấy."}, 404)

    async def check(request: Request):
        return await run_in_threadpool(gate, request)

    app.state.gate = check

    @app.exception_handler(AccountError)
    async def account_error(_, exc):
        return JSONResponse({"detail": str(exc)}, exc.status)

    def me(request: Request) -> dict:
        if not accounts.on or request.state.user is None:
            raise AccountError("Cần tạo tài khoản chủ trước.", 409)
        return request.state.user

    # --- Đăng nhập ------------------------------------------------------------------------------------------

    auth = APIRouter(prefix="/api/auth")

    def ip(request: Request) -> str:
        return request.client.host if request.client else ""

    def signed_in(request: Request, user: dict, token: str, status: int = 200) -> JSONResponse:
        response = JSONResponse({"user": user}, status)
        response.set_cookie(COOKIE, token, max_age=14 * 86400, httponly=True, samesite="strict", secure=request.url.scheme == "https", path="/")
        return response

    @auth.get("/state")
    def auth_state(request: Request):
        settings = db.settings()
        return {"accounts_on": accounts.on, "setup_code_needed": locked(), "signup_open": accounts.on and settings["signup_open"], "studio_name": settings["studio_name"],
                "contact": settings["contact"], "user": request.state.user}

    @auth.post("/setup", status_code=201)
    def setup(request: Request, body: SetupIn):
        if locked():
            accounts.throttle(("setup", ip(request)), 10, 600)
            if not secrets.compare_digest(body.setup_code.get_secret_value().strip().encode(), setup_code.encode()):
                raise AccountError("Mã thiết lập không đúng. Xem mã trong log của Studio trên máy chủ.", 403)
        user = accounts.create(body.username, body.password.get_secret_value(), body.name, body.contact, "owner", email=body.email)
        return signed_in(request, user, accounts.open_session(user["id"]), 201)

    @auth.post("/signup", status_code=201)
    def signup(request: Request, body: SignupIn):
        if not accounts.on or not db.settings()["signup_open"]:
            raise AccountError("Hiện chưa mở đăng ký. Hãy liên hệ quản trị viên.", 403)
        if not body.accepted_rules:
            raise AccountError("Bạn cần đồng ý với quy định sử dụng.", 422)
        accounts.throttle(("signup", ip(request)), 10, 3600)
        user = accounts.create(body.username, body.password.get_secret_value(), body.name, body.contact, ip=ip(request), email=body.email)
        return signed_in(request, user, accounts.open_session(user["id"]), 201)

    @auth.post("/login")
    def login(request: Request, body: LoginIn):
        if not accounts.on:
            raise AccountError("Studio chưa có tài khoản nào.", 409)
        return signed_in(request, *accounts.login(body.username, body.password.get_secret_value()[:200], ip(request)))

    @auth.post("/logout")
    def logout(request: Request):
        accounts.logout(request.cookies.get(COOKIE))
        response = JSONResponse({"done": True})
        response.delete_cookie(COOKIE, path="/")
        return response

    @auth.post("/password")
    def password(request: Request, body: PasswordIn):
        user = me(request)
        token = accounts.change_password(user["id"], body.old.get_secret_value()[:200], body.new.get_secret_value(), ip(request))
        return signed_in(request, accounts.get(user["id"]), token)

    # --- Khách -------------------------------------------------------------------------------------------------

    my = APIRouter(prefix="/api/my")

    @my.put("/email")
    def my_email(request: Request, body: EmailIn):
        user = me(request)
        accounts.throttle(("email", user["id"]), 10, 3600)
        return accounts.set_email(user["id"], body.email)

    source = {kind: studio.providers[pid] for kind, (_, pid) in MODELS.items()}
    PRICE_KEY = {"main": "price_vnd_per_second", "lite": "lite_price_vnd"}

    def clean(exc: Exception) -> str:
        """Lời báo lỗi cho khách, đã bỏ tên nguồn."""
        return app.state.neutral(str(exc)).replace(source["lite"].info.name, MODELS["lite"][0]).replace("APIMax", "máy chủ tạo video")

    def not_ready(kind: str = "main") -> str | None:
        """Lý do khách chưa tạo được, viết cho khách đọc. None là sẵn sàng."""
        settings = db.settings()
        if not settings[PRICE_KEY[kind]]:
            return "Quản trị viên chưa đặt giá, nên chưa tạo được video."
        closed = settings["argolink_test_mode"] if kind == "main" else not settings["lite_open"]
        if closed or studio.manager.blockers(source[kind]):
            return "Hệ thống đang bảo trì, chưa tạo được video. Bạn quay lại sau nhé."
        if (base := cost_per_second(settings, kind)) and base >= settings[PRICE_KEY[kind]]:  # giá gốc vừa tăng: thà ngừng còn hơn bán lỗ
            return "Hệ thống đang bảo trì, chưa tạo được video. Bạn quay lại sau nhé."
        return None

    def cost_per_second(settings: dict, kind: str = "main") -> float | None:
        return source[kind].price.usd_per_second * settings["usd_vnd"] if source[kind].price else None

    def gift_ready() -> bool:
        """Lượt tặng chỉ chạy qua nguồn rẻ của Muse 2.0 Flash và hiện là Muse 2.0: hai nguồn cùng là model Muse Video 2 nên tên đó đúng."""
        return not studio.manager.blockers(source["lite"])

    def gift_cost(settings: dict) -> float:
        """Giá gốc mỗi giây của video tặng."""
        return cost_per_second(settings, "lite") or 0

    def offers() -> list[dict]:
        """Các mô hình khách chọn được. Không có cái nào sẵn sàng thì trả về cái đầu, kèm lý do."""
        settings = db.settings()
        found = [{"id": kind, "name": name, "price_per_second": settings[PRICE_KEY[kind]], "problem": not_ready(kind),
                  "first_frame": kind == "main",
                  "files": kind == "main",  # Flash chỉ tạo từ mô tả
                  "sound_choice": kind == "main"} for kind, (name, _) in MODELS.items() if kind == "main" or settings["lite_open"]]
        return [m for m in found if not m["problem"]] or found[:1]

    def worst_margin(settings: dict, kind: str = "main") -> float | None:
        """Phần trăm lãi thấp nhất: khách nạp ở mức thưởng cao nhất, rồi dùng hết cả thưởng lẫn lượt miễn phí."""
        base, sale = cost_per_second(settings, kind), settings[PRICE_KEY[kind]]
        if not base or not sale:
            return None
        bonus = max((t["percent"] for t in settings["bonus_tiers"]), default=0)
        gift = settings["free_seconds"] / settings["free_every_vnd"] if settings["free_every_vnd"] else 0
        return 100 * (1 - (base / sale + gift_cost(settings) * gift) * (1 + bonus / 100))

    def view(job: dict, line: dict[str, int] | None = None) -> dict:
        money, why = accounts.job_money(job["id"]), reasons.of(job)
        waiting = job["status"] == "waiting" or (job["status"] == "processing" and not job["submitted_at"])
        ahead = line.get(job["id"]) if waiting and line else None
        stage = None
        if job["status"] in ACTIVE:
            stage = ("Hệ thống đang tạm nghỉ, video của bạn vẫn giữ chỗ" if waiting and db.settings()["queue_paused"] else
                     f"Đang chờ, trước bạn còn {ahead} video" if waiting and ahead else "Sắp tới lượt bạn" if waiting else
                     {"generating": "Đang tạo video", "downloading": "Đang lấy video về", "validating": "Đang kiểm tra", "saving": "Đang lưu"}.get(job["stage_key"], "Đã gửi, đang chờ máy chủ"))
        done = job["status"] == "completed"
        options, meta = job["options"], job["metadata"]
        return {
            "id": job["id"], "code": job_code(job["id"]), "model": (kind := "main" if options.get("gift") else SHOWN_AS.get(job["provider"], "main")), "model_name": GIFT_NAME if options.get("gift") else MODELS[kind][0], "status": job["status"], "stage": stage, "progress": job["progress"] if job["submitted_at"] else None,
            "can_cancel": waiting, "mode": job["mode"], "prompt": job["prompt"], "ratio": job["ratio"], "duration": job["duration"], "audio": options.get("audio", True),
            "images": job["images"], "ref_videos": options.get("ref_videos") or [], "ref_audios": options.get("ref_audios") or [],
            "created_at": job["created_at"], "submitted_at": job["submitted_at"], "finished_at": job["finished_at"], **money,
            "reason": {k: why[k] for k in ("code", "title", "customer")} if why else None,
            "keep_until": (until := studio.keep_until(job)) if done else None,
            "keep_flow": done and until is None and bool(options.get("flow")) and bool(studio.keep_periods(db.settings())[0]) and job["user_id"] != accounts.owner_id(),
            "width": meta.get("width"), "height": meta.get("height"), "has_audio": meta.get("audio"),
            "video_url": f"/media/videos/{job['id']}" if done else None, "thumb_url": f"/media/thumbs/{job['id']}" if done and job["cloud"].get("decoded") else None}

    def line() -> dict[str, int]:
        """Số video đứng trước. Mỗi mô hình có hàng chờ riêng."""
        return {j["id"]: n for runner in studio.clouds.values() for n, j in enumerate(runner.queue())}

    def mine(request: Request, job_id: str) -> dict:
        user, job = me(request), db.get_job(job_id)
        if job is None or job["user_id"] != user["id"] or job["deleted_at"]:
            raise AccountError("Không tìm thấy video này.", 404)
        return job

    def price(duration: int, kind: str) -> int:
        return db.settings()[PRICE_KEY[kind]] * duration

    def blocked(user: dict, prompt: str) -> None:
        if user["status"] != "active":
            raise AccountError("Tài khoản đang bị tạm dừng tạo video. " + (user["status_note"] or "") + " Hãy liên hệ quản trị viên.", 403)
        if broken := content_rules.check(prompt):
            left = accounts.strike(user, prompt, broken.title, db.settings()["strike_limit"])
            raise AccountError(broken.message.replace("chưa mất tiền", "chưa trừ token") + (f" Còn {left} lần nữa là tài khoản bị tạm dừng." if left and user["role"] != "owner" else
                                                "" if user["role"] == "owner" else " Tài khoản đã bị tạm dừng, hãy liên hệ quản trị viên."), 422)

    @my.get("")
    def home(request: Request):
        user, settings = me(request), db.settings()
        active = [j for j in db.active_jobs() if j["user_id"] == user["id"]]
        models = offers()
        return {"user": user, "balance": accounts.balance(user["id"]), "models": models, "price_per_second": models[0]["price_per_second"], "problem": models[0]["problem"],
                "active": len(active), "max_active": accounts.max_active(user["id"]), "active_base": settings["max_active_per_user"], "active_tiers": settings["active_tiers"], "max_bulk": config.MAX_BULK, "parallel": settings["parallel_videos"], "studio_name": settings["studio_name"], "contact": settings["contact"], "group_url": settings["group_url"],
                "max_prompt_chars": config.MAX_PROMPT_CHARS, "min_topup": MIN_TOPUP, "auto_topup": bank.working(), **{k: settings[k] if user["role"] != "owner" else 0 for k in ("keep_days", "keep_minutes", "flow_keep_minutes")}, "now": time.time(), "bonus_tiers": settings["bonus_tiers"], "free": {**accounts.free(user["id"]), "ready": gift_ready()}, "token_vnd": config.TOKEN_VND,
                "max_join": config.MAX_JOIN, "max_join_seconds": config.MAX_JOIN_SECONDS, "finished": [{**j, "code": job_code(j["id"])} for j in db.just_finished(user["id"])],
                "bank": {k: settings[f"bank_{k}"] for k in ("name", "account", "holder")} | {"qr_url": "/api/my/qr" if settings["has_qr"] else None}}

    @my.get("/qr")
    def qr(request: Request):
        me(request)
        path = next(iter(studio.paths.samples.glob("qr.*")), None)
        if path is None:
            raise HTTPException(404, "Chưa có mã QR.")
        return FileResponse(path)

    @my.post("/uploads", status_code=201)
    async def upload(request: Request):
        user = me(request)
        accounts.throttle(("upload", user["id"]), 60, 600)
        return await upload_reference(request)

    @my.post("/check")
    def check_video(request: Request, body: VideoIn):
        """Xét nội dung và báo giá. Không tạo gì, không trừ tiền."""
        user = me(request)
        blocked(user, body.prompt)
        warnings = content_rules.warnings(body.prompt)
        if body.images or body.ref_videos or body.ref_audios:
            warnings.append("Máy không kiểm tra được ảnh và file bạn tải lên. Chỉ tiếp tục nếu chúng không có nội dung bị cấm và bạn có quyền dùng.")
        return {"price": price(body.duration, body.model), "balance": accounts.balance(user["id"]), "warnings": warnings, "problem": not_ready(body.model), "free": {**accounts.free(user["id"]), "ready": gift_ready()}}

    @my.post("/jobs", status_code=201)
    def order(request: Request, body: OrderIn):
        user, cost_vnd = me(request), 0 if body.free else price(body.duration, body.model)
        old = db.get_by_request(body.request_id)  # bấm hai lần thì vẫn là một video
        if old:
            return view(mine(request, old["id"]), line())
        if problem := (None if gift_ready() else GIFT_PAUSED) if body.free else not_ready(body.model):
            raise AccountError(problem, 503)
        blocked(user, body.prompt)
        if cost_vnd > body.confirmed_vnd:
            raise AccountError(f"Giá vừa đổi thành {cost_vnd // config.TOKEN_VND:,} token. Hãy xem lại rồi tạo.".replace(",", "."), 409)
        files = [*body.images, *body.ref_videos, *body.ref_audios]
        if any(not (studio.paths.uploads / n).is_file() for n in files):
            raise AccountError("Không tìm thấy file đã tải lên. Hãy chọn lại.", 422)
        if body.mode == "text_to_video" and files or body.mode == "image_to_video" and (len(body.images) != 1 or len(files) != 1):
            raise AccountError("Số file không khớp với cách tạo đã chọn.", 422)
        if (body.free or body.model == "lite") and (files or body.mode != "text_to_video"):
            raise AccountError(GIFT_WORDS_ONLY if body.free else WORDS_ONLY, 422)
        with creating:
            limit = accounts.max_active(user["id"])
            if sum(j["user_id"] == user["id"] for j in db.active_jobs()) >= limit:
                raise AccountError(f"Bạn đang có {limit} video chưa xong. Chờ một video xong rồi tạo tiếp nhé.", 409)
            if body.free:
                free = accounts.free(user["id"])
                if body.duration > free["seconds"]:
                    raise AccountError(f"Lượt miễn phí dùng cho video tới {free['seconds']} giây.", 422)
                if not free["left"]:
                    raise AccountError("Bạn đã dùng hết lượt miễn phí.", 409)
            if accounts.balance(user["id"]) < cost_vnd:
                raise AccountError("Ví không đủ token cho video này. Hãy nạp thêm.", 402)
            try:
                pid = MODELS["lite" if body.free else body.model][1]
                base = studio.clouds[pid].preflight(body.duration)["cost_usd"]
                job = studio.create_jobs([{
                    "request_id": body.request_id, "mode": body.mode, "prompt": body.prompt, "ratio": body.ratio, "duration": body.duration, "images": body.images,
                    "provider_id": pid, "confirmed_cost_usd": base,
                    "options": {"audio": body.audio, "ref_videos": body.ref_videos, "ref_audios": body.ref_audios, **({"gift": True} if body.free else {}), **({"flow": True} if body.flow else {})}}], user["id"], cost_vnd)[0]
            except NotEnoughMoney as exc:
                raise AccountError(f"{exc} Hãy nạp thêm.", 402) from None
            except Unsupported as exc:
                raise AccountError(clean(exc), 422) from None
            except (ProviderError, BudgetExceeded) as exc:  # chi tiết chỉ dành cho chủ
                ref = accounts.ticket("system", None, str(exc))
                raise AccountError(f"{BUSY} Mã {ref}.", 503) from None
        return view(job, line())

    @my.post("/bulk", status_code=201)
    def bulk(request: Request, body: BulkIn):
        """Cả loạt được nhận hoặc không video nào. Tiền giữ một lần, video nào hỏng thì hoàn riêng video đó."""
        user, each = me(request), price(body.duration, body.model)
        ids = [f"{body.request_id}-{n}" for n in range(len(body.items))]
        if db.get_by_request(ids[0]):  # bấm hai lần thì vẫn là một loạt
            return [view(mine(request, old["id"]), line()) for i in ids if (old := db.get_by_request(i))]
        if problem := not_ready(body.model):
            raise AccountError(problem, 503)
        for n, item in enumerate(body.items, 1):
            if content_rules.check(item.prompt):
                try:
                    blocked(user, item.prompt)
                except AccountError as exc:
                    raise AccountError(f"Video số {n}: {exc}", exc.status) from None
        blocked(user, body.items[0].prompt)  # tài khoản đang bị dừng thì chặn ở đây
        files = {name for item in body.items for name in item.images}
        if files and not body.has_rights:
            raise AccountError("Hãy xác nhận bạn có quyền dùng các ảnh này.", 422)
        if any(TYPES_IMAGE.search(name) is None or not (studio.paths.uploads / name).is_file() for name in files):
            raise AccountError("Không tìm thấy ảnh đã tải lên. Hãy chọn lại.", 422)
        if body.model == "lite" and files:
            raise AccountError(WORDS_ONLY, 422)
        total = each * len(ids)
        if total > body.confirmed_vnd:
            raise AccountError(f"Giá vừa đổi thành {total // config.TOKEN_VND:,} token. Hãy xem lại rồi tạo.".replace(",", "."), 409)
        with creating:
            room = config.MAX_BULK - sum(j["user_id"] == user["id"] for j in db.active_jobs())
            if len(ids) > room:
                raise AccountError(f"Bạn chỉ thêm được {max(0, room)} video nữa lúc này. Chờ bớt video đang chạy rồi thêm tiếp nhé.", 409)
            if accounts.balance(user["id"]) < total:
                raise AccountError("Ví không đủ token cho cả loạt. Hãy nạp thêm hoặc bớt video.", 402)
            try:
                pid = MODELS[body.model][1]
                studio.clouds[pid].preflight(body.duration * len(ids))
                base = source[body.model].estimate_cost(body.duration)
                jobs = studio.create_jobs([{
                    "request_id": i, "mode": "reference_to_video" if item.images else "text_to_video", "prompt": item.prompt, "ratio": body.ratio,
                    "duration": body.duration, "images": item.images, "provider_id": pid, "confirmed_cost_usd": base,
                    "options": {"audio": body.audio, "ref_videos": [], "ref_audios": []}} for i, item in zip(ids, body.items)], user["id"], each, bulk=True)
            except NotEnoughMoney:
                raise AccountError("Ví không đủ token cho cả loạt. Hãy nạp thêm hoặc bớt video.", 402) from None
            except Unsupported as exc:
                raise AccountError(clean(exc), 422) from None
            except (ProviderError, BudgetExceeded) as exc:
                if user["role"] == "owner":  # chủ được biết lý do thật
                    raise AccountError(str(exc), 503) from None
                ref = accounts.ticket("system", None, f"Khách đặt {len(ids)} video cùng lúc. {exc}")
                raise AccountError(f"{BUSY} Mã {ref}.", 503) from None
        now = line()
        return [view(j, now) for j in jobs]

    @my.get("/jobs")
    def jobs(request: Request, q: Annotated[str, Query(max_length=200)] = "", status: Literal["active", "completed", "failed"] | None = None,
             limit: Annotated[int, Query(ge=1, le=60)] = 24, offset: Annotated[int, Query(ge=0)] = 0):
        statuses = {"active": ACTIVE, "completed": ("completed",), "failed": ("failed", "cancelled")}.get(status, ())
        items, total = db.search(q=q, statuses=statuses, user_id=me(request)["id"], limit=limit, offset=offset)
        now = line()
        return {"items": [view(j, now) for j in items], "total": total}

    @my.get("/jobs/{job_id}")
    def one_job(request: Request, job_id: str):
        return view(mine(request, job_id), line())

    @my.post("/jobs/{job_id}/cancel")
    def cancel(request: Request, job_id: str):
        job = mine(request, job_id)
        if job["submitted_at"]:
            raise AccountError("Video đã gửi đi tạo nên không huỷ được nữa.", 409)
        try:
            return view(studio.cancel_job(job_id), line())
        except ProviderError:  # vừa kịp gửi đi
            raise AccountError("Video đã gửi đi tạo nên không huỷ được nữa.", 409) from None

    @my.delete("/jobs/{job_id}")
    def remove(request: Request, job_id: str):
        mine(request, job_id)
        result = studio.delete_jobs([job_id])
        if result["skipped"]:
            raise AccountError(result["skipped"][0]["reason"], 409)
        return {"done": True}

    @my.post("/join")
    def join(request: Request, body: JoinIn):
        """Ghép các video của chính khách thành một file để tải về. Không trừ token."""
        jobs = [mine(request, i) for i in body.ids]
        accounts.throttle(("join", me(request)["id"]), 20, 3600)
        try:
            return app.state.joined(studio.join_videos(jobs))
        except ProviderError as exc:
            raise AccountError(str(exc), 409) from None

    def bank_ready(settings: dict) -> bool:
        return settings["bank_bin"] in vietqr.BANKS and bool(vietqr.ACCOUNT.fullmatch(vietqr.clean_account(settings["bank_account"])))

    def draw_qr(amount: int, content: str) -> Response:
        settings = db.settings()
        if not bank_ready(settings):
            raise AccountError("Chưa có tài khoản nhận tiền để tạo mã QR.", 404)
        return Response(vietqr.svg(vietqr.payload(settings["bank_bin"], settings["bank_account"], amount, content)), media_type="image/svg+xml",
                        headers={"Cache-Control": "no-store"})

    @my.get("/wallet")
    def wallet(request: Request):
        user = me(request)
        accounts.sweep()
        qr = bank_ready(db.settings())
        return {"balance": accounts.balance(user["id"]), "entries": accounts.entries(user["id"]), "now": time.time(), "auto": bank.working(),
                "topups": [{k: t[k] for k in ("id", "code", "amount", "received", "status", "phase", "note", "created_at", "expires_at")}
                           | {"qr_url": f"/api/my/topups/{t['id']}/qr" if qr and t["phase"] == "open" else None} for t in accounts.topups(user["id"])]}

    @my.post("/topups", status_code=201)
    def topup(request: Request, body: TopupIn):
        row = accounts.request_topup(me(request)["id"], body.amount, db.settings()["topup_minutes"])
        bank.wake()
        return {k: row[k] for k in ("id", "code", "amount", "status")}

    @my.get("/topups/{topup_id}/qr")
    def topup_qr(request: Request, topup_id: str):
        row = accounts.topup(topup_id, me(request)["id"])
        if row["phase"] != "open":
            raise AccountError("Mã QR này đã hết hạn.", 410)
        return draw_qr(row["amount"], row["code"])

    @my.post("/topups/{topup_id}/renew")
    def renew(request: Request, topup_id: str):
        accounts.renew_topup(topup_id, me(request)["id"], db.settings()["topup_minutes"])
        bank.wake()
        return {"done": True}

    @my.post("/topups/{topup_id}/sent")
    def sent(request: Request, topup_id: str):
        accounts.topup_sent(topup_id, me(request)["id"])
        bank.wake()
        return {"done": True}

    @my.delete("/topups/{topup_id}")
    def drop_topup(request: Request, topup_id: str):
        accounts.cancel_topup(topup_id, me(request)["id"])
        return {"done": True}

    @my.get("/tickets")
    def my_tickets(request: Request):
        rows = accounts.tickets(me(request)["id"], kinds=("report",))
        return [{**{k: r[k] for k in ("code", "message", "reply", "status", "created_at")}, "job_code": job_code(r["job_id"]) if r["job_id"] else None} for r in rows]

    @my.post("/tickets", status_code=201)
    def report(request: Request, body: ReportIn):
        user = me(request)
        accounts.throttle(("report", user["id"]), 20, 3600)
        if body.job_id:
            mine(request, body.job_id)
        return {"code": accounts.ticket("report", user["id"], body.message, body.job_id)}

    # --- Video mẫu -------------------------------------------------------------------------------------------------

    def sample_rows() -> list:
        with db.connect() as con:
            return con.execute("SELECT * FROM samples ORDER BY position, title").fetchall()

    def sample(sample_id: str) -> dict:
        row = next((r for r in sample_rows() if r["id"] == sample_id), None)
        if row is None:
            raise AccountError("Không tìm thấy mục mẫu này.", 404)
        return samples.public(row, studio.paths.samples, studio.paths.uploads)

    @app.get("/api/samples")
    def list_samples(request: Request):
        rows = [samples.public(r, studio.paths.samples, studio.paths.uploads) for r in sample_rows()]
        user = request.state.user
        return [r for r in rows if not r["hidden"]] if user and user["role"] != "owner" else rows

    @app.get("/media/samples/{sample_id}")
    def sample_video(sample_id: str):
        path = studio.paths.samples / f"{sample_id}.mp4"
        if not SAMPLE_ID.fullmatch(sample_id) or not path.is_file():
            raise HTTPException(404, "Chưa có video mẫu.")
        return FileResponse(path, media_type="video/mp4")

    # --- Chủ Studio ----------------------------------------------------------------------------------------------------

    admin = APIRouter(prefix="/api/admin")

    @admin.get("/count")
    def todo(request: Request):
        return {"accounts_on": accounts.on, "todo": accounts.todo() if accounts.on else 0}

    @admin.get("/inbox")
    def inbox(request: Request, closed: bool = False):
        me(request)
        accounts.sweep()
        out = []
        for t in accounts.tickets(status="closed" if closed else "open"):
            job = db.get_job(t["job_id"]) if t["job_id"] else None
            why = reasons.of(job) if job else None
            if why is None and t["kind"] == "system":
                kind = reasons.classify(t["message"])
                why = {"code": kind, "title": reasons.REASONS[kind][0], "fix": reasons.REASONS[kind][2]}
            out.append({**t, "reason": why, "job": {"code": job_code(job["id"]), "prompt": job["prompt"], "status": job["status"], "error": job["error"],
                                                    "provider_job_id": job["provider_job_id"], "remote_error": job["cloud"].get("remote_error"),
                                                    **accounts.job_money(job["id"])} if job else None})
        return {"topups": [] if closed else [t for t in accounts.topups(waiting=True) if t["phase"] != "expired" or t["created_at"] > time.time() - 7 * 86400], "tickets": out,
                "bonus_tiers": db.settings()["bonus_tiers"], "auto": bank.working()}

    @admin.post("/topups/{topup_id}")
    def decide(request: Request, topup_id: str, body: DecideIn):
        return {"done": True, "bonus": accounts.decide_topup(topup_id, body.received, me(request)["id"], body.note)}

    @admin.post("/tickets/{ticket_id}")
    def answer(request: Request, ticket_id: int, body: AnswerIn):
        me(request)
        accounts.answer_ticket(ticket_id, body.reply, body.status)
        return {"done": True}

    @admin.post("/jobs/{job_id}/refund")
    def refund(request: Request, job_id: str):
        user, job = me(request), db.get_job(job_id)
        if job is None:
            raise AccountError("Không tìm thấy video này.", 404)
        if job["status"] in ACTIVE:
            raise AccountError("Video chưa xong nên chưa hoàn tiền được.", 409)
        if not accounts.refund(job, "Quản trị viên hoàn token", user["id"]):
            raise AccountError("Video này không có tiền để hoàn, hoặc đã hoàn rồi.", 409)
        return accounts.job_money(job_id)

    @admin.get("/users")
    def users(request: Request):
        me(request)
        return accounts.customers()

    @admin.post("/users", status_code=201)
    def add_user(request: Request, body: SignupIn):
        me(request)
        return accounts.create(body.username, body.password.get_secret_value(), body.name, body.contact, email=body.email)

    @admin.get("/users/{user_id}")
    def user_detail(request: Request, user_id: str):
        me(request)
        found = next((u for u in accounts.customers() if u["id"] == user_id), None)
        if found is None:
            raise AccountError("Không tìm thấy khách này.", 404)
        items, total = db.search(user_id=user_id, limit=30)
        return {"user": found, "entries": accounts.entries(user_id), "tickets": accounts.tickets(user_id), "total": total,
                "jobs": [{"id": j["id"], "code": job_code(j["id"]), "status": j["status"], "prompt": j["prompt"], "created_at": j["created_at"],
                          "reason": reasons.of(j), **accounts.job_money(j["id"])} for j in items]}

    @admin.post("/users/{user_id}/status")
    def user_status(request: Request, user_id: str, body: StatusIn):
        me(request)
        return accounts.set_status(user_id, body.status, body.note)

    @admin.post("/users/{user_id}/password")
    def user_password(request: Request, user_id: str):
        me(request)
        return {"temporary": accounts.reset_password(user_id)}

    @admin.post("/users/{user_id}/email")
    def user_email(request: Request, user_id: str, body: EmailIn):
        me(request)
        accounts._customer(user_id)
        return accounts.set_email(user_id, body.email)

    @admin.post("/users/{user_id}/adjust")
    def user_adjust(request: Request, user_id: str, body: AdjustIn):
        return {"balance": accounts.adjust(user_id, body.amount, body.note, me(request)["id"])}

    @admin.get("/shop")
    def shop(request: Request):
        me(request)
        settings = db.settings()
        with db.connect() as con:
            sold = con.execute("SELECT COALESCE(-SUM(amount), 0) FROM ledger WHERE kind IN ('hold', 'refund')").fetchone()[0]
            cost = con.execute("SELECT COALESCE(SUM(charged_cost_usd), 0) FROM jobs WHERE user_id IS NOT NULL").fetchone()[0]
            owed = con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger").fetchone()[0]
            paid = con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE kind = 'topup'").fetchone()[0]
            free_used, free_usd = con.execute("SELECT COUNT(*), COALESCE(SUM(charged_cost_usd), 0) FROM jobs JOIN ledger ON job_id = jobs.id AND kind = 'hold' AND amount = 0").fetchone()
            given = con.execute("SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE kind = 'adjust' AND note LIKE ?", (f"{BONUS} %",)).fetchone()[0]
        base = cost_per_second(settings)
        # Khách có thể tiêu số dư vào mô hình ít lãi nhất, nên tính theo mô hình đó.
        rates = [b / sale for kind in MODELS if (kind == "main" or settings["lite_open"]) and (b := cost_per_second(settings, kind)) and (sale := settings[PRICE_KEY[kind]])]
        # Tiền thật đã nhận, trừ giá gốc đã trả, trừ giá gốc sẽ phải trả khi khách tiêu hết ví (kể cả tiền thưởng).
        profit = paid - cost * settings["usd_vnd"] - owed * max(rates) if rates else None
        return {**{k: settings[k] for k in ShopIn.model_fields}, "has_qr": settings["has_qr"], "problem": offers()[0]["problem"], "lite_name": MODELS["lite"][0], "lite_problem": not_ready("lite"),
                "lite_cost_vnd": cost_per_second(settings, "lite"), "gift_cost_vnd": gift_cost(settings), "gift_lite": gift_ready(), "lite_margin_percent": worst_margin(settings, "lite"), "token_vnd": config.TOKEN_VND, "margin_percent": worst_margin(settings), "banks": vietqr.BANKS, "auto_qr": bank_ready(settings),
                "cost_vnd_per_second": base, "paid_vnd": paid, "profit_vnd": profit,
                "sold_vnd": sold, "cost_vnd": cost * settings["usd_vnd"], "owed_vnd": owed, "bonus_vnd": given, "free_used": free_used, "free_vnd": free_usd * settings["usd_vnd"]}

    @admin.put("/shop")
    def save_shop(request: Request, body: ShopIn):
        me(request)
        changes = body.model_dump(exclude_none=True)
        if changes.get("backup_dir") and not os.path.isdir(changes["backup_dir"]):
            raise AccountError("Không thấy thư mục sao lưu này. Hãy tạo thư mục trước.", 422)
        if link := changes.get("group_url"):
            link = changes["group_url"] = f"https://{link}" if link.startswith("zalo.me/") else link
            if not re.fullmatch(r"https://zalo\.me/[0-9A-Za-z/_-]+", link):
                raise AccountError("Link nhóm phải có dạng https://zalo.me/g/...", 422)
        if changes.get("bank_bin") and changes["bank_bin"] not in vietqr.BANKS:
            raise AccountError("Ngân hàng này chưa hỗ trợ mã QR tự động.", 422)
        if changes.get("bank_bin") and not vietqr.ACCOUNT.fullmatch(vietqr.clean_account(changes.get("bank_account", db.settings()["bank_account"]))):
            raise AccountError("Số tài khoản cần 4 tới 19 chữ số hoặc chữ cái không dấu.", 422)
        if tiers := changes.get("bonus_tiers"):
            tiers.sort(key=lambda t: t["amount"])
            if any(b["amount"] == a["amount"] or b["percent"] <= a["percent"] for a, b in zip(tiers, tiers[1:])):
                raise AccountError("Mức nạp cao hơn phải được thưởng nhiều hơn mức thấp.", 422)
        if rooms := changes.get("active_tiers"):
            rooms.sort(key=lambda t: t["amount"])
            if any(b["amount"] == a["amount"] or b["limit"] <= a["limit"] for a, b in zip(rooms, rooms[1:])):
                raise AccountError("Mức nạp cao hơn phải được tạo cùng lúc nhiều hơn mức thấp.", 422)
        if any((changes.get(k) or 0) % config.TOKEN_VND for k in PRICE_KEY.values()):
            raise AccountError(f"Giá phải chia hết cho {config.TOKEN_VND}₫, để ra số token chẵn.", 422)
        after = {**db.settings(), **changes}
        margin = min((m for kind in MODELS if (kind == "main" or after["lite_open"]) and (m := worst_margin(after, kind)) is not None), default=None)
        if margin is not None and margin < after["min_margin_percent"] and {*PRICE_KEY.values(), "lite_open", "bonus_tiers", "free_every_vnd", "free_seconds", "min_margin_percent"} & changes.keys():
            raise AccountError(f"Chưa lưu: lãi thấp nhất chỉ còn {margin:.0f}%, dưới mức {after['min_margin_percent']}% bạn đặt. Hãy tăng giá, giảm thưởng hoặc giảm lượt miễn phí.", 422)
        # Chỉ một hạn có hiệu lực: chọn theo phút thì bỏ số ngày, và ngược lại.
        if changes.get("keep_minutes"):
            changes["keep_days"] = 0
        elif changes.get("keep_days"):
            changes["keep_minutes"] = 0
        now, was = time.time(), db.settings()
        shorter = [(a, b) for a, b in zip(studio.keep_periods(was), studio.keep_periods({**was, **changes})) if b and not 0 < a <= b]
        if shorter:  # video đã có được giữ thêm như hạn cũ đã hứa, nhiều nhất một ngày, để khách kịp tải
            changes["keep_grace"] = max(was["keep_since"] + was["keep_grace"] - now, *(min(a or 86400, 86400) for a, _ in shorter))
            changes["keep_since"] = now
        db.save_settings(changes)
        return shop(request)

    # Nhận tiền tự động. Khoá chỉ đi một chiều: chủ dán vào, không trang nào đọc ra được.
    @admin.get("/bank")
    def bank_state(request: Request):
        me(request)
        return bank.state()

    @admin.put("/bank/key")
    def bank_key(request: Request, body: BankKeyIn):
        me(request)
        key = body.api_key.get_secret_value().strip()
        if not KEY.fullmatch(key):
            raise AccountError("Khoá này không đúng dạng. Hãy chép lại nguyên khoá từ trang SePay.", 422)
        bank.save_key(key)
        return bank_try(request)

    @admin.delete("/bank/key")
    def bank_forget(request: Request):
        me(request)
        bank.delete_key()
        return bank.state()

    @admin.post("/bank/check")
    def bank_try(request: Request):
        """Thử khoá. Đang tắt thì chỉ đọc, không cộng ví."""
        me(request)
        try:
            bank.check(credit=db.settings()["auto_topup"])
        except (ApiError, NetworkProblem):
            pass  # lý do nằm trong trạng thái
        return bank.state()

    @admin.post("/bank/enabled")
    def bank_switch(request: Request, body: SwitchIn):
        me(request)
        if body.on:
            if not bank_ready(db.settings()):
                raise AccountError("Hãy lưu ngân hàng và số tài khoản nhận tiền trước.", 409)
            try:
                bank.check(credit=False)
            except (ApiError, NetworkProblem):
                raise AccountError(bank.error or "Chưa có khoá SePay.", 409) from None
        bank.turn(body.on)
        return bank.state()

    @admin.get("/test-qr")
    def test_qr(request: Request):
        me(request)
        return draw_qr(10_000, "THUQR")

    async def receive(request: Request, limit: int, name) -> None:
        """Nhận file thẳng ra đĩa. name(16 byte đầu) trả về tên file, hoặc None nếu sai loại."""
        partial, target, size, pending = studio.paths.samples / f"{uuid.uuid4().hex}.tmp", None, 0, b""
        try:
            with open(partial, "wb") as f:
                async for chunk in request.stream():
                    if target is None:
                        pending += chunk
                        if len(pending) < 16:
                            continue
                        target, chunk = name(pending), pending
                        if target is None:
                            break
                    size += len(chunk)
                    if size > limit:
                        raise AccountError(f"File lớn hơn {limit // 1048576} MB.", 413)
                    f.write(chunk)
            if target is None:
                raise AccountError("Sai loại file.", 415)
            for old in studio.paths.samples.glob(f"{target.split('.')[0]}.*"):
                if old.name != target:
                    old.unlink(missing_ok=True)
            try:
                os.replace(partial, studio.paths.samples / target)
            except PermissionError:
                raise AccountError("Video cũ đang được phát. Dừng phát rồi thử lại.", 409) from None
        finally:
            partial.unlink(missing_ok=True)

    @admin.put("/qr")
    async def put_qr(request: Request):
        me(request)
        await receive(request, 5 * 1048576, lambda head: "qr.png" if head.startswith(b"\x89PNG") else "qr.jpg" if head.startswith(b"\xff\xd8\xff") else None)
        db.save_settings({"has_qr": True})
        return {"done": True}

    @admin.post("/samples", status_code=201)
    def add_sample(request: Request, body: SampleIn):
        me(request)
        sample_id = f"mau-{uuid.uuid4().hex[:8]}"
        with db.connect() as con:
            con.execute("INSERT INTO samples (id, title, note, prompt, ratio, duration, hidden, position) SELECT ?, ?, ?, ?, ?, ?, ?, COALESCE(MAX(position), 0) + 1 FROM samples",
                        (sample_id, body.title, body.note, body.prompt, body.ratio, body.duration, body.hidden))
        return sample(sample_id)

    @admin.put("/samples/{sample_id}")
    def edit_sample(request: Request, sample_id: str, body: SampleIn):
        me(request)
        sample(sample_id)
        with db.connect() as con:
            setup = samples.setup_of(con.execute("SELECT setup FROM samples WHERE id = ?", (sample_id,)).fetchone())
            if setup and body.share_files is not None:
                con.execute("UPDATE samples SET setup = ? WHERE id = ?", (json.dumps({**setup, "share": body.share_files}), sample_id))
            con.execute("UPDATE samples SET title = ?, note = ?, prompt = ?, ratio = ?, duration = ?, hidden = ? WHERE id = ?",
                        (body.title, body.note, body.prompt, body.ratio, body.duration, body.hidden, sample_id))
        return sample(sample_id)

    def mark_video(sample_id: str, at: float | None) -> dict:
        with db.connect() as con:
            con.execute("UPDATE samples SET video_at = ? WHERE id = ?", (at, sample_id))
        return sample(sample_id)

    @admin.put("/samples/{sample_id}/video")
    async def sample_upload(request: Request, sample_id: str):
        me(request)
        sample(sample_id)
        await receive(request, MAX_SAMPLE_BYTES, lambda head: f"{sample_id}.mp4" if head[4:8] == b"ftyp" and head[8:12] != b"qt  " else None)
        return mark_video(sample_id, time.time())

    def own_video(user: dict, job_id: str) -> tuple[dict, Path]:
        """Chỉ video thật của chủ: video của khách là của khách."""
        job, source = db.get_job(job_id), studio.paths.videos / f"{job_id}.mp4"
        if job is None or job["user_id"] not in (None, user["id"]) or job["is_demo"] or not source.is_file():
            raise AccountError("Chỉ dùng được video thật do chính bạn tạo.", 409)
        return job, source

    def copy_video(source: Path, sample_id: str) -> None:
        partial = studio.paths.samples / f"{uuid.uuid4().hex}.tmp"
        try:
            shutil.copyfile(source, partial)
            os.replace(partial, studio.paths.samples / f"{sample_id}.mp4")
        finally:
            partial.unlink(missing_ok=True)

    @admin.post("/samples/from-job", status_code=201)
    def add_sample_from_job(request: Request, body: SampleFromJobIn):
        """Một video của chủ thành mẫu mới, nhớ luôn cách tạo và cài đặt để khách bấm là có sẵn."""
        job, source = own_video(me(request), body.job_id)
        if broken := content_rules.check(body.prompt):
            raise AccountError(f"Khách dùng prompt này sẽ bị chặn ({broken.title}). Hãy sửa prompt rồi thêm lại.", 422)
        options = job["options"]
        files = [{"name": n, "type": t} for t, names in (("image", job["images"]), ("video", options.get("ref_videos")), ("audio", options.get("ref_audios"))) for n in names or []]
        setup = {"mode": job["mode"], "model": "lite" if job["provider"] == MODELS["lite"][1] and not files else "main",  # Flash của khách chỉ nhận mô tả
                 "audio": options.get("audio") is not False, "share": body.share_files and bool(files), "files": files}
        sample_id = f"mau-{uuid.uuid4().hex[:8]}"
        copy_video(source, sample_id)
        with db.connect() as con:
            con.execute("INSERT INTO samples (id, title, note, prompt, ratio, duration, hidden, setup, video_at, position) SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(MIN(position), 0) - 1 FROM samples",
                        (sample_id, body.title, body.note, body.prompt, body.ratio, job["duration"], body.hidden, json.dumps(setup), time.time()))
        return sample(sample_id)

    @admin.delete("/samples/{sample_id}")
    def delete_sample(request: Request, sample_id: str):
        """Xoá mẫu và video của mẫu. Video gốc trong Thư viện và các file đã dùng vẫn còn."""
        me(request)
        if sample(sample_id)["is_guide"]:
            raise AccountError("Mục video hướng dẫn không xoá được, chỉ gỡ video.", 409)
        try:
            (studio.paths.samples / f"{sample_id}.mp4").unlink(missing_ok=True)
        except OSError:
            raise AccountError("Video đang được phát. Dừng phát rồi thử lại.", 409) from None
        with db.connect() as con:
            con.execute("DELETE FROM samples WHERE id = ?", (sample_id,))
        return {"deleted": sample_id}

    @admin.post("/samples/{sample_id}/from-job")
    def sample_from_job(request: Request, sample_id: str, body: FromJobIn):
        """Chép một video đã tạo thành video mẫu. Chỉ video của chủ: video của khách là của khách."""
        user = me(request)
        sample(sample_id)
        copy_video(own_video(user, body.job_id)[1], sample_id)
        return mark_video(sample_id, time.time())

    @admin.delete("/samples/{sample_id}/video")
    def sample_drop_video(request: Request, sample_id: str):
        me(request)
        sample(sample_id)
        (studio.paths.samples / f"{sample_id}.mp4").unlink(missing_ok=True)
        return mark_video(sample_id, None)

    for router in (auth, my, admin):
        app.include_router(router)

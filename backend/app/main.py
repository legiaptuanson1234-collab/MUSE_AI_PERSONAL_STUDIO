"""Ứng dụng FastAPI."""
from __future__ import annotations

import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from starlette.background import BackgroundTask
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config, content_rules, edits, flows, gpu, netguard, portal, reasons, sample_pack, system
from . import stats as numbers
from .accounts import job_code
from .cloud import public as public_cloud
from .credentials import CredentialError
from .db import day_start, month_start
from .bank import BankWatch
from .providers import apimax as apimax_info
from .providers.argolink import EXPECTED_PRICE, MEDIA, MODEL_URL
from .providers.argolink_client import ApiError, NetworkProblem
from .providers.base import CostNotConfirmed, ProviderError, ProviderLocked, Unsupported
from .providers.manager import BudgetExceeded
from .providers.mock import OUTCOMES
from .providers.registry import PRICES_CHECKED_ON, build_providers
from .providers.wan_local import MAX_SEED, QUALITY
from .service import Studio
from .templates import CATEGORIES, TEMPLATES

IMAGE_NAME = re.compile(r"[0-9a-f]{32}\.(png|jpg|webp)")
MEDIA_NAME = re.compile(r"[0-9a-f]{32}\.(png|jpg|webp|mp4|mov|wav|mp3)")
REF_NAME = Annotated[str, Field(max_length=40)]
DAYS, WHO = Annotated[int, Query(ge=1, le=366)], Literal["all", "customers", "mine"]  # bộ lọc của trang Thống kê
JOB_ID = re.compile(r"[0-9a-f]{32}")
CSP = ("default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; style-src 'self'; "
       "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
       "form-action 'none'; frame-ancestors 'none'")


class JobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: Annotated[str, Field(pattern=r"^[0-9A-Za-z-]{8,64}$")]
    mode: Literal[config.JOB_MODES]
    prompt: Annotated[str, Field(max_length=config.MAX_PROMPT_CHARS)]
    ratio: Literal[config.JOB_RATIOS]
    duration: Annotated[int, Field(ge=1, le=60)]  # từng provider tự kiểm tra mức hỗ trợ
    images: Annotated[list[str], Field(max_length=config.MAX_REF_IMAGES)] = []
    ref_videos: Annotated[list[REF_NAME], Field(max_length=5)] = []
    ref_audios: Annotated[list[REF_NAME], Field(max_length=5)] = []
    audio: bool = True
    provider: str | None = None
    mock_outcome: Literal["success", "fail", "random"] = "success"
    wan_quality: Literal[tuple(QUALITY)] = "standard"
    negative_prompt: Annotated[str, Field(max_length=2000)] = ""
    seed: Annotated[int, Field(ge=0, le=MAX_SEED)] | None = None
    # Mức tối đa người dùng đã đồng ý trả cho video này. Chỉ API trả tiền mới cần.
    confirmed_cost_usd: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None = None

    @field_validator("prompt")
    @classmethod
    def prompt_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Prompt đang trống.")
        return value


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jobs: Annotated[list[JobIn], Field(min_length=1, max_length=config.MAX_BATCH)]


class IdsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]], Field(min_length=1, max_length=500)]


class RetryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: Annotated[str, Field(pattern=r"^[0-9A-Za-z-]{8,64}$")]


class PromptIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: Annotated[str, Field(min_length=1, max_length=120)]
    prompt: Annotated[str, Field(min_length=1, max_length=config.MAX_PROMPT_CHARS)]
    negative_prompt: Annotated[str, Field(max_length=2000)] = ""
    category: Literal[("", *CATEGORIES)] = ""
    tags: Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(max_length=20)] = []
    favorite: bool = False


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    studio_name: Annotated[str, Field(min_length=1, max_length=60)] | None = None
    theme: Literal["dark", "light", "system"] | None = None
    default_ratio: Literal[config.RATIOS] | None = None
    default_duration: Annotated[int, Field(ge=1, le=60)] | None = None
    default_quality: Literal[tuple(QUALITY)] | None = None
    trash_days: Literal[0, 7, 30, 90] | None = None
    provider: str | None = None
    reference_provider: str | None = None
    daily_limit_usd: Annotated[float, Field(ge=0, le=10000, allow_inf_nan=False)] | None = None
    monthly_limit_usd: Annotated[float, Field(ge=0, le=100000, allow_inf_nan=False)] | None = None
    per_job_limit_usd: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None = None
    limit_applies_to_demo: bool | None = None
    usd_vnd: Annotated[int, Field(ge=1000, le=1000000)] | None = None


class KeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr


class PromptCheckIn(BaseModel):
    prompt: Annotated[str, Field(max_length=config.MAX_PROMPT_CHARS)]


class RealApiIn(BaseModel):
    enabled: bool


class TestModeIn(RealApiIn):
    confirmed: bool = False  # chủ đã đồng ý tắt dù chưa có video thử nào xong


def image_kind(data: bytes) -> str | None:
    """Nhận dạng theo nội dung, không tin tên file hay Content-Type."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def media_kind(data: bytes) -> str | None:
    """Ảnh, video và âm thanh mà ArgoLink nhận làm file tham chiếu."""
    if (kind := image_kind(data)) in ("png", "jpg"):
        return kind
    if data[4:8] == b"ftyp":
        return "mov" if data[8:12] == b"qt  " else "mp4"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE6 == 0xE2):
        return "mp3"
    return None


def neutral(value):
    """Bỏ tên nơi cung cấp khỏi chữ hiện ra ngoài. Database vẫn giữ nguyên văn để tra lại."""
    if isinstance(value, str):
        return re.sub(r"(^|[.!?:] )ArgoLink", r"\1Máy chủ tạo video", value).replace("ArgoLink", "máy chủ tạo video")
    if isinstance(value, dict):
        return {k: neutral(v) for k, v in value.items()}
    return [neutral(v) for v in value] if isinstance(value, list) else value


class JoinIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: Annotated[list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]], Field(min_length=2, max_length=config.MAX_JOIN)]


def joined(path) -> FileResponse:
    """Gửi video đã ghép rồi xoá file tạm."""
    return FileResponse(path, media_type="video/mp4", filename="video-ghep.mp4", background=BackgroundTask(path.unlink, missing_ok=True))


def public_job(job: dict) -> dict:
    keep = ("id", "provider", "is_demo", "mode", "prompt", "ratio", "duration", "images", "status", "progress",
            "error", "stage", "stage_key", "metadata", "video_path", "est_cost_usd", "confirmed_cost_usd",
            "charged_cost_usd", "created_at", "submitted_at", "finished_at",
            "deleted_at", "user_id")
    out = {k: neutral(job[k]) if k in ("error", "stage") else job[k] for k in keep}
    done = job["status"] == "completed" and not job["deleted_at"]
    out["options"] = {k: job["options"].get(k) for k in ("wan_quality", "negative_prompt", "seed", "mock_outcome",
                                                        "audio", "ref_videos", "ref_audios")}
    out["cloud"] = neutral(public_cloud(job["cloud"]))
    out["code"] = job_code(job["id"])
    out["reason"] = reasons.of(job)
    out["provider_job_id"] = job["provider_job_id"] if job["cloud"] else None
    out["thumb_url"] = f"/media/thumbs/{job['id']}" if done and job["cloud"].get("decoded") else None
    out["video_url"] = f"/media/videos/{job['id']}" if done else None
    return out


def create_app(paths: config.Paths | None = None, providers: dict | None = None) -> FastAPI:
    netguard.install()
    paths = paths or config.default_paths()
    providers = providers or build_providers(paths)
    argolink, apimax = providers["argolink"], providers["apimax"]
    studio = Studio(paths, providers, argolink.credentials)
    bank = BankWatch(studio.accounts, studio.db, argolink.credentials)
    desk = edits.EditDesk(studio)

    def show(job: dict) -> dict:
        """Tác vụ cho chủ Studio, kèm tên khách."""
        return {**public_job(job), "user_name": studio.accounts.names().get(job["user_id"]) if job["user_id"] else None,
                "mine": job["user_id"] is None or job["user_id"] == studio.accounts.owner_id()}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        studio.start()
        bank.start()
        app.state.announce_setup()
        yield
        bank.stop()
        desk.stop()
        studio.stop()

    app = FastAPI(title="Muse AI Personal Studio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.studio = studio
    app.state.bank = bank

    @app.middleware("http")
    async def protect(request: Request, call_next):
        # Trang web khác mở trong cùng trình duyệt không được điều khiển Studio.
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Nguồn không được phép."}, 403)
        response = await app.state.gate(request) or await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/media/"):
            response.headers["Cache-Control"] = "no-cache"
        elif studio.accounts.on:  # máy dùng chung: đăng xuất rồi thì không xem lại được từ bộ nhớ đệm
            response.headers["Cache-Control"] = "private, no-cache"
        return response

    # Chặn DNS rebinding: chỉ nhận tên máy cục bộ và tên miền chủ tự khai.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts())

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        # Bản mặc định của FastAPI gửi trả lại nguyên dữ liệu nhập, có thể chứa API Key.
        return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]}, 422)

    @app.exception_handler(CredentialError)
    async def credential_error(_, exc):
        return JSONResponse({"detail": neutral(str(exc))}, 500)

    @app.exception_handler(ProviderLocked)
    async def locked(_, exc):
        return JSONResponse({"detail": neutral(str(exc))}, 423)

    @app.exception_handler(Unsupported)
    async def unsupported(_, exc):
        return JSONResponse({"detail": neutral(str(exc))}, 422)

    @app.exception_handler(CostNotConfirmed)
    async def not_confirmed(_, exc):
        return JSONResponse({"detail": neutral(str(exc))}, 402)

    @app.exception_handler(ProviderError)
    async def provider_error(_, exc):
        return JSONResponse({"detail": neutral(str(exc))}, 400)

    @app.exception_handler(BudgetExceeded)
    async def budget(_, exc):
        return JSONResponse({"detail": neutral(str(exc))}, 409)

    @app.get("/api/health")
    def health():
        return {"app": "muse-ai-personal-studio", "phase": config.PHASE, "real_api_locked": config.REAL_API_LOCKED}

    @app.get("/api/config")
    def get_config():
        return {
            "phase": config.PHASE, "real_api_locked": config.REAL_API_LOCKED, "ratios": config.RATIOS,
            "durations": config.DURATIONS, "mock_outcomes": OUTCOMES, "max_images": config.MAX_IMAGES,
            "max_batch": config.MAX_BATCH, "max_image_bytes": config.MAX_IMAGE_BYTES, "max_prompt_chars": config.MAX_PROMPT_CHARS,
            "prices_checked_on": PRICES_CHECKED_ON,
            "wan_quality": {k: q["label"] for k, q in QUALITY.items()},
            "wan_minutes": {k: q["minutes"] for k, q in QUALITY.items()},
            "providers": [{
                "id": p.info.id, "name": p.info.name, "kind": p.info.kind, "description": p.info.description,
                "is_real_api": p.info.is_real_api, "usd_per_second": p.info.usd_per_second,
                "fee_note": p.info.fee_note, "docs_url": p.info.docs_url,
                "locked": p.info.is_real_api and config.api_locked(p.info.id), "blockers": studio.manager.blockers(p),
                "is_demo": p.info.is_demo, "ratios": p.info.ratios, "durations": p.info.durations,
                "max_images": p.info.max_images, "limits_note": p.info.limits_note,
                "unavailable": p.unavailable_reason(), "status": studio.manager.status(p),
                "capabilities": asdict(p.capabilities()), "balance_usd": p.balance_usd(),
                "costs": {d: p.estimate_cost(d) for d in config.DURATIONS},
            } for p in studio.providers.values()],
        }

    @app.post("/api/uploads", status_code=201)
    async def upload(request: Request, reference: bool = False):
        if reference:
            return await upload_reference(request)
        too_big = HTTPException(413, f"Ảnh lớn hơn {config.MAX_IMAGE_BYTES // 1048576} MB.")
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > config.MAX_IMAGE_BYTES:
                raise too_big
        kind = image_kind(bytes(data[:16]))
        if kind is None:
            raise HTTPException(415, "Chỉ nhận ảnh PNG, JPG hoặc WebP.")
        name = f"{uuid.uuid4().hex}.{kind}"
        (studio.paths.uploads / name).write_bytes(data)
        return {"name": name, "url": f"/media/uploads/{name}"}

    async def upload_reference(request: Request):
        """File tham chiếu cho ArgoLink. Ghi thẳng ra đĩa vì video có thể tới 100 MB."""
        temporary = studio.paths.uploads / f"{uuid.uuid4().hex}.tmp"
        kind, limit, size = None, 0, 0
        try:
            with open(temporary, "wb") as f:
                pending = b""
                async for chunk in request.stream():
                    if kind is None:
                        pending += chunk
                        if len(pending) < 16:
                            continue
                        kind, chunk = media_kind(pending), pending
                        if kind is None:
                            break
                        limit = MEDIA[f".{kind}"][2]
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, f"File lớn hơn mức cho phép ({limit // 1000000} MB cho loại này).")
                    f.write(chunk)
            if kind is None:
                raise HTTPException(415, "Chỉ nhận ảnh JPG hoặc PNG, video MP4 hoặc MOV, âm thanh WAV hoặc MP3.")
            name = f"{temporary.stem}.{kind}"
            os.replace(temporary, studio.paths.uploads / name)
        finally:
            temporary.unlink(missing_ok=True)
        return {"name": name, "url": f"/media/uploads/{name}", "type": MEDIA[f".{kind}"][0]}

    def checked(body: JobIn) -> dict:
        if body.mode == "image_to_video" and not body.images:
            raise HTTPException(422, "Image to Video cần ít nhất một ảnh.")
        if body.mode == "text_to_video" and body.images:
            raise HTTPException(422, "Text to Video không dùng ảnh.")
        if body.mode != "reference_to_video" and (body.ref_videos or body.ref_audios):
            raise HTTPException(422, "Chế độ này không dùng video hoặc âm thanh tham chiếu.")
        for name in (*body.ref_videos, *body.ref_audios):
            if not MEDIA_NAME.fullmatch(name) or not (studio.paths.uploads / name).is_file():
                raise HTTPException(422, "Không tìm thấy file tham chiếu đã tải lên. Hãy chọn lại.")
        for name in body.images:
            if not IMAGE_NAME.fullmatch(name) or not (studio.paths.uploads / name).is_file():
                raise HTTPException(422, "Không tìm thấy ảnh đã tải lên. Hãy chọn lại ảnh.")
        return {"request_id": body.request_id, "mode": body.mode, "prompt": body.prompt, "ratio": body.ratio,
                "duration": body.duration, "images": body.images, "provider_id": body.provider,
                "confirmed_cost_usd": body.confirmed_cost_usd,
                "options": {"mock_outcome": body.mock_outcome, "wan_quality": body.wan_quality,
                            "negative_prompt": body.negative_prompt.strip(), "seed": body.seed, "audio": body.audio,
                            "ref_videos": body.ref_videos, "ref_audios": body.ref_audios}}

    @app.post("/api/jobs", status_code=201)
    def create_job(body: JobIn):
        return show(studio.create_job(**checked(body)))

    @app.post("/api/jobs/batch", status_code=201)
    def create_batch(body: BatchIn):
        return [show(j) for j in studio.create_jobs([checked(j) for j in body.jobs])]

    @app.get("/api/queue")
    def queue():
        # Kèm cả tác vụ đang hoạt động, theo đúng thứ tự sẽ chạy.
        return {**studio.queue(), "jobs": [show(j) for j in studio.db.active_jobs()]}

    @app.post("/api/queue/pause")
    def pause_queue():
        studio.pause()
        return studio.queue()

    @app.post("/api/queue/resume")
    def resume_queue():
        studio.resume()
        return studio.queue()

    @app.post("/api/queue/cancel-pending")
    def cancel_pending():
        return {"cancelled": studio.cancel_pending(), **studio.queue()}

    @app.get("/api/gpu")
    def gpu_state():
        return gpu.read()

    @app.get("/api/jobs")
    def list_jobs(status: Literal["waiting", "processing", "completed", "failed", "cancelled"] | None = None,
                  limit: Annotated[int, Query(ge=1, le=500)] = 200, offset: Annotated[int, Query(ge=0)] = 0):
        return [show(j) for j in studio.db.list_jobs(status, limit, offset)]

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        job = studio.db.get_job(job_id)
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        return show(job)

    def found(job: dict | None) -> dict:
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        return show(job)

    @app.put("/api/jobs/{job_id}")
    def edit_job(job_id: str, body: JobIn):
        return found(studio.edit_job(job_id, checked(body)))

    @app.post("/api/jobs/{job_id}/retry", status_code=201)
    def retry_job(job_id: str, body: RetryIn):
        return found(studio.retry_job(job_id, body.request_id))

    @app.get("/api/library")
    def library(q: Annotated[str, Query(max_length=200)] = "", provider: str | None = None,
                mode: Literal[config.JOB_MODES] | None = None,
                status: Literal["waiting", "processing", "completed", "failed", "cancelled"] | None = None,
                since: float | None = None, until: float | None = None, sort: Literal["newest", "oldest"] = "newest",
                deleted: bool = False, limit: Annotated[int, Query(ge=1, le=200)] = 48, offset: Annotated[int, Query(ge=0)] = 0):
        items, total = studio.db.search(
            q=q, provider=provider, mode=mode, statuses=(status,) if status else (), since=since, until=until,
            oldest=sort == "oldest", deleted=deleted, limit=limit, offset=offset)
        return {"items": [show(j) for j in items], "total": total}

    @app.post("/api/library/join")
    def join_videos(body: JoinIn):
        jobs = [studio.db.get_job(i) for i in body.ids]
        if None in jobs:
            raise HTTPException(404, "Không tìm thấy video.")
        return joined(studio.join_videos(jobs))

    @app.post("/api/library/delete")
    def delete_videos(body: IdsIn):
        return studio.delete_jobs(body.ids)

    @app.post("/api/library/restore")
    def restore_videos(body: IdsIn):
        return studio.restore_jobs(body.ids)

    @app.post("/api/library/purge")
    def purge_videos(body: IdsIn):
        return studio.purge_jobs(body.ids)

    app.include_router(flows.router(lambda _: studio.paths.flows))
    app.include_router(edits.router(desk))

    @app.get("/api/my/flow-samples")
    def flow_samples():
        return sample_pack.flows(studio.paths)

    def own_flows(request: Request):
        if request.state.user is None:
            raise HTTPException(409, "Cần tạo tài khoản chủ trước.")
        return studio.paths.flows / "khach" / request.state.user["id"]

    app.include_router(flows.router(own_flows, "/api/my/flows", most=20, max_bytes=300_000))

    @app.get("/api/prompts")
    def prompts():
        return {"items": studio.db.prompts(), "categories": CATEGORIES, "templates": TEMPLATES}

    @app.get("/api/prompts/history")
    def prompt_history():
        return studio.db.prompt_history()

    @app.post("/api/prompts", status_code=201)
    def add_prompt(body: PromptIn):
        row = {"id": uuid.uuid4().hex, **body.model_dump(), "created_at": time.time(), "updated_at": time.time()}
        studio.db.save_prompt(row)
        return row

    @app.put("/api/prompts/{prompt_id}")
    def edit_prompt(prompt_id: str, body: PromptIn):
        old = studio.db.get_prompt(prompt_id)
        if old is None:
            raise HTTPException(404, "Không tìm thấy prompt.")
        row = {**old, **body.model_dump(), "updated_at": time.time()}
        studio.db.save_prompt(row)
        return row

    @app.delete("/api/prompts/{prompt_id}")
    def delete_prompt(prompt_id: str):
        if not studio.db.delete_prompt(prompt_id):
            raise HTTPException(404, "Không tìm thấy prompt.")
        return {"deleted": prompt_id}

    @app.get("/api/overview")
    def overview(days: Annotated[int, Query(ge=1, le=366)] = 14):
        return {"all": studio.db.counts(), "by_provider": studio.db.by_provider(),
                "daily": studio.db.daily(day_start() - (days - 1) * 86400), "today": time.strftime("%Y-%m-%d")}

    # Thống kê tách khách và chủ. Như mọi địa chỉ ngoài /api/my, chỉ chủ mở được.
    @app.get("/api/statistics")
    def statistics(days: DAYS = 7, who: WHO = "all"):
        return numbers.report(studio.db, days, who)

    @app.get("/api/statistics/videos")
    def statistics_videos(days: DAYS = 7, who: WHO = "all", status: Literal["active", "completed", "failed", "cancelled"] | None = None,
                          limit: Annotated[int, Query(ge=1, le=200)] = 20, offset: Annotated[int, Query(ge=0)] = 0):
        return numbers.videos(studio.db, days, who, status, limit, offset)

    @app.get("/api/statistics/table.csv")
    def statistics_table(days: DAYS = 7, who: WHO = "all"):
        names = {k: p.info.name for k, p in studio.providers.items()}
        return Response(numbers.table(studio.db, days, who, names), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="thong-ke-{who}-{days}-ngay-{time.strftime("%Y-%m-%d")}.csv"'})

    @app.get("/api/system")
    def system_state():
        wan = studio.providers.get("wan")
        used = system.storage(studio.paths)
        if studio.db.pg is not None:
            used["database_bytes"] = studio.db.pg.size()
        return {"gpu": gpu.read(), "memory": system.memory(), "storage": used,
                "wan": {"unavailable": wan.unavailable_reason(), "files": wan.model_files(), "worker": wan.worker_state()}
                if hasattr(wan, "model_files") else None}

    @app.post("/api/storage/open")
    def open_videos():
        if not hasattr(os, "startfile"):
            raise ProviderError("Studio đang chạy trong Docker nên không mở được thư mục. Hãy tải video từ Thư viện.")
        os.startfile(studio.paths.videos)  # chỉ mở đúng thư mục này, không nhận đường dẫn từ trang
        return {"opened": str(studio.paths.videos)}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, abandon: bool = False):
        job = studio.cancel_job(job_id, abandon)
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        return show(job)

    @app.get("/api/stats")
    def stats():
        return {"all": studio.db.counts(), "today": studio.db.counts(day_start()),
                "month": studio.db.counts(month_start()), "by_provider": studio.db.by_provider()}

    @app.get("/api/settings")
    def get_settings():
        settings = studio.db.settings()
        return {**settings, "real_api_enabled": bool(settings["enabled_cloud"])}

    @app.put("/api/settings")
    def put_settings(body: SettingsIn):
        changes = body.model_dump(exclude_none=True)
        if "provider" in changes:
            studio.manager.for_new_job(changes["provider"])
        if "reference_provider" in changes:
            ref = studio.providers.get(changes["reference_provider"])
            if ref is None or ref.runs_itself or not ref.info.is_real_api or ref.info.usd_per_second is None:
                raise HTTPException(422, "Nhà cung cấp tham chiếu giá không hợp lệ.")
        studio.db.save_settings(changes)
        return get_settings()

    @app.post("/api/real-api")
    def real_api(body: RealApiIn):
        if body.enabled:
            raise ProviderLocked("Không có công tắc chung cho mọi API trả tiền. Muse Video 2 có công tắc riêng; các API khác bị khoá trong mã.")
        return {"real_api_enabled": False}

    @app.post("/api/providers/{provider_id}/enabled")
    def enable_provider(provider_id: str, body: RealApiIn):
        studio.manager.set_cloud_enabled(provider_id, body.enabled)
        if not body.enabled:
            leave_cloud(provider_id)
        return get_settings()

    # --- ArgoLink. Không đường nào dưới đây trả API Key về, hay tạo video. ---------------------------

    def leave_cloud(provider_id: str = "argolink") -> None:
        if studio.db.settings()["provider"] == provider_id:
            studio.db.save_settings({"provider": "mock" if studio.providers["wan"].unavailable_reason() else "wan"})

    def argolink_state() -> dict:
        settings = studio.db.settings()
        enabled = "argolink" in settings["enabled_cloud"]
        price = argolink.price
        return {
            "has_key": argolink.has_key(), "key_store": getattr(argolink.credentials, "label", "Windows Credential Manager"), "enabled": enabled, "state": argolink.state(enabled), "connection": argolink.connection,
            "balance": argolink.balance, "model_url": MODEL_URL, "test": studio.cloud.test_state(),
            "price": {"usd_per_second": price.usd_per_second if price else None, "revision": price.revision if price else None,
                      "checked_at": price.checked_at if price else None, "expected_usd_per_second": EXPECTED_PRICE,
                      "state": "unverified" if price is None or argolink.price_problem else price.state, "problem": argolink.price_problem},
            "blockers": studio.manager.blockers(argolink), "active": [j["id"] for j in studio.cloud.jobs()],
        }

    @app.get("/api/argolink")
    def get_argolink():
        return argolink_state()

    @app.post("/api/argolink/refresh")
    def refresh_argolink(force: bool = False):
        """Đọc lại giá và số dư. Không ép thì mỗi 30 giây mới gọi ArgoLink một lần."""
        for read in ([argolink.refresh_price] + ([argolink.refresh_balance] if argolink.has_key() else [])):
            try:
                read(2 if force else 30)
            except (ApiError, NetworkProblem, CredentialError, ProviderError):
                pass  # lý do nằm trong connection hoặc price.problem
        return argolink_state()

    @app.put("/api/argolink/key")
    def save_argolink_key(body: KeyIn):
        argolink.save_key(body.api_key.get_secret_value().strip())
        studio.manager.set_cloud_enabled("argolink", False)  # key mới thì phải kiểm tra và bật lại
        leave_cloud()
        return argolink_state()

    @app.delete("/api/argolink/key")
    def delete_argolink_key():
        argolink.delete_key()
        studio.manager.set_cloud_enabled("argolink", False)
        leave_cloud()
        return argolink_state()

    @app.post("/api/argolink/test-mode")
    def argolink_test_mode(body: TestModeIn):
        if not body.enabled and not body.confirmed and not studio.cloud.test_state()["passed"]:
            raise ProviderError("Chỉ tắt được chế độ thử sau khi video thử đầu tiên đã hoàn thành.")
        studio.db.save_settings({"argolink_test_mode": body.enabled})
        return argolink_state()

    @app.post("/api/content-check")
    def content_check(body: PromptCheckIn):
        """Xét prompt trước khi hỏi giá. Lúc nhận tác vụ và ngay trước khi gửi, backend xét lại lần nữa."""
        if broken := content_rules.check(body.prompt):
            raise Unsupported(broken.message)
        return {"warnings": content_rules.warnings(body.prompt)}

    @app.post("/api/argolink/quote")
    def argolink_quote(duration: Annotated[int, Query(ge=4, le=30)]):
        """Giá và số dư mới đọc, để hiện trong hộp xác nhận."""
        quote = studio.cloud.preflight(duration)
        return {**quote, "test": studio.cloud.test_state()}

    # --- APIMax: nguồn thứ hai, chỉ chủ dùng. Cũng không trả API Key về và không tạo video. -----------------

    def apimax_state() -> dict:
        enabled = "apimax" in studio.db.settings()["enabled_cloud"]
        return {
            "has_key": apimax.has_key(), "key_store": getattr(apimax.credentials, "label", "Windows Credential Manager"), "enabled": enabled,
            "connection": apimax.connection, "balance": apimax.balance, "model_url": apimax_info.MODEL_URL, "keys_url": apimax_info.KEYS_URL,
            "price": {"usd_per_second": apimax_info.USD_PER_SECOND, "listed": apimax_info.LISTED_PRICE, "checked_on": apimax_info.PRICE_CHECKED_ON},
            "blockers": studio.manager.blockers(apimax), "active": [j["id"] for j in studio.clouds["apimax"].jobs()],
        }

    @app.get("/api/apimax")
    def get_apimax():
        return apimax_state()

    @app.post("/api/apimax/refresh")
    def refresh_apimax(force: bool = False):
        if apimax.has_key():
            try:
                apimax.refresh_balance(2 if force else 30)
            except (ApiError, NetworkProblem, CredentialError, ProviderError):
                pass  # lý do nằm trong connection
        return apimax_state()

    @app.put("/api/apimax/key")
    def save_apimax_key(body: KeyIn):
        apimax.save_key(body.api_key.get_secret_value().strip())
        studio.manager.set_cloud_enabled("apimax", False)
        leave_cloud("apimax")
        return apimax_state()

    @app.delete("/api/apimax/key")
    def delete_apimax_key():
        apimax.delete_key()
        studio.manager.set_cloud_enabled("apimax", False)
        leave_cloud("apimax")
        return apimax_state()

    @app.post("/api/apimax/quote")
    def apimax_quote(duration: Annotated[int, Query(ge=1, le=60)]):
        return studio.clouds["apimax"].preflight(duration)

    @app.post("/api/jobs/{job_id}/follow")
    def follow_job(job_id: str):
        job = studio.db.get_job(job_id)
        runner = studio.clouds.get(job["provider"]) if job else None
        return found(runner.follow_again(job_id) if runner else None)

    @app.get("/media/videos/{job_id}")
    def video(job_id: str, download: bool = False):
        path = studio.paths.videos / f"{job_id}.mp4"
        if not JOB_ID.fullmatch(job_id) or not path.is_file():
            raise HTTPException(404, "Không tìm thấy video.")
        return FileResponse(path, media_type="video/mp4", filename=f"studio-{job_id[:8]}.mp4",
                            content_disposition_type="attachment" if download else "inline")

    @app.get("/media/thumbs/{job_id}")
    def thumbnail(job_id: str):
        path = studio.paths.thumbs / f"{job_id}.jpg"
        if not JOB_ID.fullmatch(job_id) or not path.is_file():
            raise HTTPException(404, "Không tìm thấy ảnh đại diện.")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/media/uploads/{name}")
    def upload_file(name: str):
        path = studio.paths.uploads / name
        if not MEDIA_NAME.fullmatch(name) or not path.is_file():
            raise HTTPException(404, "Không tìm thấy file.")
        return FileResponse(path)

    app.state.neutral, app.state.joined = neutral, joined
    portal.install(app, studio, upload_reference, argolink)
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
    return app

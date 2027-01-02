"""Trang Dựng video của chủ: dự án là file JSON, bản xuất là MP4, đều nằm trong storage/edits.

/api/edits nằm ngoài /api/my nên chỉ chủ mở được. Dựng chạy trên máy này, không gọi nhà cung cấp nào, không mất tiền.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from fastapi import Path as InPath
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import config

log = logging.getLogger("studio")
WORKER = config.ROOT / "backend" / "media_worker" / "edit_video.py"
MAX_PROJECTS, MAX_BYTES, MAX_SECONDS = 200, 2_000_000, 900
MAX_PICTURES = 60_000_000  # tổng số byte ảnh chữ gửi kèm một lần xuất
EditId = Annotated[str, InPath(pattern=r"^[0-9a-f]{32}$")]
SOURCE = r"^(job:[0-9a-f]{32}|up:[0-9a-f]{32}\.(png|jpg|mp4|mov|wav|mp3))$"
Source = Annotated[str, Field(pattern=SOURCE)]
Seconds = Annotated[float, Field(ge=0, le=7200, allow_inf_nan=False)]
Shift = Annotated[float, Field(ge=-2, le=2, allow_inf_nan=False)]
Name = Annotated[str, Field(min_length=1, max_length=80)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProjectIn(Strict):
    name: Name
    data: dict


class ProjectEdit(Strict):
    """base là updated_at của bản đang sửa: có bản mới hơn thì từ chối, để hai nơi cùng mở không ghi đè nhau."""
    name: Name | None = None
    data: dict | None = None
    base: float | None = None


class Clip(Strict):
    kind: Literal["video", "still", "image"]
    src: Source
    from_: Seconds = Field(0, alias="from")
    to: Seconds = 0
    speed: Annotated[float, Field(ge=.25, le=4)] = 1
    hold: Annotated[float, Field(ge=0, le=60)] = 0
    volume: Annotated[float, Field(ge=0, le=4)] = 1
    fit: Literal["cover", "contain", "blur"] = "cover"
    zoom: Annotated[float, Field(ge=.2, le=4)] = 1
    x: Shift = 0
    y: Shift = 0
    flip: bool = False
    light: Annotated[float, Field(ge=-.5, le=.5)] = 0
    contrast: Annotated[float, Field(ge=.3, le=2)] = 1
    color: Annotated[float, Field(ge=0, le=3)] = 1
    warm: Annotated[float, Field(ge=-.2, le=.2)] = 0
    trans: Literal["", "fade", "black", "white", "slideleft", "slideup", "wipe", "circle"] = ""
    trans_s: Annotated[float, Field(ge=0, le=2)] = 0

    @model_validator(mode="after")
    def has_length(self):
        if (self.to - self.from_ if self.kind == "video" else self.hold) < .03:
            raise ValueError("Có đoạn ngắn hơn một khung hình.")
        return self


class Layer(Strict):
    picture: Annotated[int, Field(ge=0, le=999)]  # thứ tự trong pictures
    x: Annotated[int, Field(ge=-8000, le=8000)]
    y: Annotated[int, Field(ge=-8000, le=8000)]
    start: Seconds
    end: Seconds
    anim: Literal["none", "fade", "rise"] = "none"


class Sound(Strict):
    src: Source
    from_: Seconds = Field(0, alias="from")
    start: Seconds
    length: Annotated[float, Field(gt=0, le=MAX_SECONDS)]
    volume: Annotated[float, Field(ge=0, le=4)] = 1
    fade_in: Annotated[float, Field(ge=0, le=20)] = 0
    fade_out: Annotated[float, Field(ge=0, le=20)] = 0
    duck: bool = False


class ExportIn(Strict):
    name: Name
    width: Annotated[int, Field(ge=240, le=1920, multiple_of=2)]
    height: Annotated[int, Field(ge=240, le=1920, multiple_of=2)]
    fps: Literal[24, 25, 30, 60] = 24
    clips: Annotated[list[Clip], Field(min_length=1, max_length=400)]
    layers: Annotated[list[Layer], Field(max_length=600)] = []
    sounds: Annotated[list[Sound], Field(max_length=100)] = []
    pictures: Annotated[list[str], Field(max_length=600)] = []  # PNG dạng base64, trình duyệt vẽ sẵn


class EditDesk:
    def __init__(self, studio):
        self.studio = studio
        self.folder = studio.paths.edits
        self.out = self.folder / "xuat"
        self.out.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._busy: dict | None = None  # bản đang xuất
        self._process: subprocess.Popen | None = None
        self._cancelled = False
        self._thread: threading.Thread | None = None
        for path in self.out.glob("*.json"):  # Studio tắt giữa chừng
            if (row := self.read(path)) and row["status"] == "running":
                self._end(row, "failed", "Studio đã tắt khi đang xuất. Hãy xuất lại.")
        for left in self.out.glob("*.tmp"):
            left.unlink(missing_ok=True)

    @staticmethod
    def read(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    @staticmethod
    def write(path: Path, row: dict) -> None:
        data = json.dumps(row, ensure_ascii=False).encode()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Dự án này quá lớn để lưu.")
        temporary = path.parent / f"{uuid.uuid4().hex}.tmp"
        temporary.write_bytes(data)
        for left in range(40, -1, -1):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:  # Windows không cho thay file đúng lúc có nơi khác đang đọc
                if not left:
                    temporary.unlink(missing_ok=True)
                    raise
                time.sleep(.05)

    # --- Dự án ------------------------------------------------------------------------------------------------

    @staticmethod
    def brief(row: dict) -> dict:
        return {k: row[k] for k in ("id", "name", "updated_at")} | {"clips": len(row["data"].get("clips") or [])}

    def load(self, project_id: str) -> dict:
        if (row := self.read(self.folder / f"{project_id}.json")) is None:
            raise HTTPException(404, "Không tìm thấy dự án này.")
        return row

    # --- Xuất -------------------------------------------------------------------------------------------------

    def source(self, src: str) -> Path:
        """Đường dẫn thật của một file nguồn. Chỉ nhận video của chủ và file đã tải lên."""
        kind, name = src.split(":", 1)
        if kind == "up":
            path = self.studio.paths.uploads / name
        else:
            job = self.studio.db.get_job(name)
            if job is None or job["user_id"] not in (None, self.studio.accounts.owner_id()):
                raise HTTPException(422, "Có video không phải của bạn hoặc không còn trong Thư viện.")
            path = self.studio.paths.videos / f"{name}.mp4"
        if not path.is_file():
            raise HTTPException(422, "Có video, ảnh hoặc nhạc không còn trên máy. Hãy bỏ đoạn đó rồi xuất lại.")
        return path

    def start(self, body: ExportIn) -> dict:
        if not config.WAN_PYTHON.is_file():
            raise HTTPException(503, "Máy này không có PyAV nên chưa xuất được video.")
        frames = total = 0
        for n, clip in enumerate(body.clips):  # cùng cách tính với edit_video.py: chuyển cảnh chồng lên đuôi đoạn trước
            before, frames = frames, max(1, math.floor(((clip.to - clip.from_) / clip.speed if clip.kind == "video" else clip.hold) * body.fps + .5))
            total += frames - (min(math.floor(clip.trans_s * body.fps + .5), frames // 2, before // 2) if n and clip.trans else 0)
        seconds = total / body.fps
        if seconds > MAX_SECONDS:
            raise HTTPException(422, f"Video dài tối đa {MAX_SECONDS // 60} phút.")
        if sum(map(len, body.pictures)) > MAX_PICTURES * 4 / 3:
            raise HTTPException(413, "Chữ và ảnh chồng lên quá nhiều. Hãy bớt lớp hoặc xuất ở 720p.")
        if any(x.picture >= len(body.pictures) for x in body.layers):
            raise HTTPException(422, "Thiếu ảnh của một lớp chữ.")
        job = body.model_dump(by_alias=True, exclude={"pictures", "name"})
        for item in [*job["clips"], *job["sounds"]]:
            item["path"] = str(self.source(item.pop("src")))
        try:
            pictures = [base64.b64decode(p, validate=True) for p in body.pictures]
        except (binascii.Error, ValueError):
            raise HTTPException(422, "Ảnh của lớp chữ bị hỏng.") from None
        if any(not p.startswith(b"\x89PNG\r\n\x1a\n") for p in pictures):
            raise HTTPException(422, "Ảnh của lớp chữ bị hỏng.")
        with self._lock:
            if self._busy:
                raise HTTPException(409, "Đang xuất một video khác. Chờ xong rồi xuất tiếp nhé.")
            row = {"id": uuid.uuid4().hex, "name": body.name, "status": "running", "progress": 0, "error": None, "seconds": round(seconds, 2), "width": body.width, "height": body.height,
                   "size": 0, "created_at": time.time(), "finished_at": None}
            self.write(self.out / f"{row['id']}.json", row)
            self._busy, self._cancelled = row, False
            self._thread = threading.Thread(target=self._run, args=(row, job, pictures), name="studio-edit", daemon=True)
            self._thread.start()
        return dict(row)

    def _run(self, row: dict, job: dict, pictures: list[bytes]) -> None:
        target = self.out / f"{row['id']}.tmp"
        work = Path(tempfile.mkdtemp(prefix="studio-dung-"))
        try:
            for n, data in enumerate(pictures):
                (work / f"{n}.png").write_bytes(data)
            for layer in job["layers"]:
                layer["path"] = str(work / f"{layer.pop('picture')}.png")
            (work / "viec.json").write_text(json.dumps(job), encoding="utf-8")
            with open(work / "loi.txt", "w+b") as errors:
                with self._lock:
                    if self._cancelled:
                        raise InterruptedError
                    self._process = subprocess.Popen([str(config.WAN_PYTHON), "-I", str(WORKER), str(work / "viec.json"), str(target)], stdout=subprocess.PIPE, stderr=errors, stdin=subprocess.DEVNULL,
                                                     creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
                for line in self._process.stdout:
                    if re.fullmatch(rb"[\d.]+\s*", line):
                        row["progress"] = min(99, int(float(line) * 100))
                code = self._process.wait()
                errors.seek(0)
                problem = errors.read().decode("utf-8", "replace").strip().splitlines()
            if self._cancelled:
                raise InterruptedError
            if code:
                raise RuntimeError(problem[-1][:300] if problem else f"mã {code}")
            os.replace(target, self.out / f"{row['id']}.mp4")
            row["size"] = (self.out / f"{row['id']}.mp4").stat().st_size
            self._end(row, "completed")
        except InterruptedError:
            self._end(row, "cancelled")
        except Exception as exc:
            log.warning("Xuất video dựng lỗi: %s", exc)
            self._end(row, "failed", f"Không xuất được: {exc}")
        finally:
            target.unlink(missing_ok=True)
            shutil.rmtree(work, ignore_errors=True)
            with self._lock:
                self._busy = self._process = None

    def _end(self, row: dict, status: str, error: str | None = None) -> None:
        row.update(status=status, error=error, finished_at=time.time(), progress=100 if status == "completed" else row["progress"])
        self.write(self.out / f"{row['id']}.json", row)

    def cancel(self, export_id: str) -> None:
        with self._lock:
            if not self._busy or self._busy["id"] != export_id:
                raise HTTPException(409, "Bản này không còn đang xuất.")
            self._cancelled = True
            if self._process:
                self._process.kill()

    def stop(self) -> None:
        with self._lock:
            self._cancelled = True
            if self._process:
                self._process.kill()
        if self._thread:
            self._thread.join(timeout=10)

    def exports(self) -> list[dict]:
        rows = [r for p in self.out.glob("*.json") if (r := self.read(p))]
        busy = self._busy
        return sorted(({**r, "progress": busy["progress"]} if busy and busy["id"] == r["id"] else r for r in rows), key=lambda r: -r["created_at"])


def router(desk: EditDesk) -> APIRouter:
    api = APIRouter(prefix="/api/edits")
    writing = threading.Lock()

    @api.get("/projects")
    def projects():
        return sorted((desk.brief(r) for p in desk.folder.glob("*.json") if (r := desk.read(p))), key=lambda r: -r["updated_at"])

    @api.get("/projects/{project_id}")
    def project(project_id: EditId):
        return desk.load(project_id)

    @api.post("/projects", status_code=201)
    def add(body: ProjectIn):
        with writing:
            if sum(1 for _ in desk.folder.glob("*.json")) >= MAX_PROJECTS:
                raise HTTPException(409, f"Đã có {MAX_PROJECTS} dự án. Hãy xoá bớt dự án cũ.")
            now = time.time()
            row = {"id": uuid.uuid4().hex, **body.model_dump(), "created_at": now, "updated_at": now}
            desk.write(desk.folder / f"{row['id']}.json", row)
        return desk.brief(row)

    @api.put("/projects/{project_id}")
    def edit(project_id: EditId, body: ProjectEdit):
        with writing:
            old = desk.load(project_id)
            if body.base is not None and body.base != old["updated_at"]:
                raise HTTPException(409, "Dự án này vừa được sửa ở nơi khác.")
            row = {**old, **body.model_dump(exclude_none=True, exclude={"base"}), "updated_at": time.time()}
            desk.write(desk.folder / f"{project_id}.json", row)
        return desk.brief(row)

    @api.delete("/projects/{project_id}")
    def delete(project_id: EditId):
        desk.load(project_id)
        (desk.folder / f"{project_id}.json").unlink(missing_ok=True)
        return {"deleted": project_id}

    @api.get("/exports")
    def exports():
        return desk.exports()

    @api.post("/exports", status_code=202)
    def export(body: ExportIn):
        return desk.start(body)

    def made(export_id: str) -> dict:
        if (row := desk.read(desk.out / f"{export_id}.json")) is None:
            raise HTTPException(404, "Không tìm thấy bản xuất này.")
        return row

    @api.post("/exports/{export_id}/cancel")
    def cancel(export_id: EditId):
        made(export_id)
        desk.cancel(export_id)
        return {"cancelled": export_id}

    @api.delete("/exports/{export_id}")
    def remove(export_id: EditId):
        if made(export_id)["status"] == "running":
            raise HTTPException(409, "Bản này đang xuất. Hãy huỷ trước.")
        try:
            (desk.out / f"{export_id}.mp4").unlink(missing_ok=True)
        except OSError:
            raise HTTPException(409, "Video đang được phát hoặc chương trình khác đang mở.") from None
        (desk.out / f"{export_id}.json").unlink(missing_ok=True)
        return {"deleted": export_id}

    @api.get("/exports/{export_id}/file")
    def file(export_id: EditId, download: bool = False):
        row, path = made(export_id), desk.out / f"{export_id}.mp4"
        if not path.is_file():
            raise HTTPException(404, "Không tìm thấy video.")
        return FileResponse(path, media_type="video/mp4", filename=f"{re.sub(r'[^\w -]+', '', row['name']).strip() or 'video'}.mp4", content_disposition_type="attachment" if download else "inline")

    return api

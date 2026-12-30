"""WanLocalProvider: tạo video thật bằng Wan 2.2 TI2V 5B trên GPU của máy.

Wan chạy trong tiến trình riêng (backend/wan_worker/worker.py) bằng Python của ComfyUI, làm
lần lượt từng tác vụ. Studio không nạp torch nên không bị treo. Hết việc khoảng 15 giây, có
lỗi, hoặc bị huỷ thì tiến trình thoát và VRAM được trả lại toàn bộ. Trạng thái nằm trong
storage/wan_jobs/<mã>/ nên đọc lại được sau khi Studio khởi động lại.
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from dataclasses import replace
from pathlib import Path

if sys.platform == "win32":
    import msvcrt

from .. import config
from .base import Capabilities, EnvironmentProblem, ProviderError, ProviderInfo, ProviderStatus, VideoProvider, VideoRequest

WORKER = config.ROOT / "backend" / "wan_worker" / "worker.py"
MODEL_NAME = "Wan 2.2 TI2V 5B (fp8)"
MODEL_FILES = {
    "diffusion_model": ("models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors", 9.0),
    "text_encoder": ("models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", 6.0),
    "vae": ("models/vae/wan2.2_vae.safetensors", 1.2),
}
# Đúng tỷ lệ, chia hết cho 32 theo yêu cầu của model, cùng khoảng 0,59 triệu điểm ảnh.
SIZES = {"16:9": (1024, 576), "9:16": (576, 1024), "1:1": (768, 768), "4:3": (896, 672), "3:4": (672, 896)}
FPS = 24
FRAMES = {3: 73, 5: 121}  # model cần 4n+1 khung và được huấn luyện tới 121 khung
# minutes: thời gian đo hoặc suy ra từ số đo trên RTX 4060 Laptop, xem docs/PERFORMANCE_BENCHMARK.md
QUALITY = {
    "standard": {"label": "Chuẩn (30 bước)", "steps": 30, "minutes": {3: 8, 5: 13}},
    # EasyCache bỏ qua những lần chạy model gần như không đổi. Đổi hình ảnh, nên là lựa chọn riêng chứ không tự bật.
    "boost": {"label": "Tăng tốc (30 bước)", "steps": 30, "easycache": 0.05, "minutes": {3: 6, 5: 8},
              "note": "Nhanh hơn Chuẩn từ một phần ba tới gần một nửa. Hình khác đôi chút dù cùng seed, và chi tiết nhỏ như hoa, lá có thể nhoè hơn."},
    "balanced": {"label": "Cân bằng (20 bước)", "steps": 20, "minutes": {3: 6, 5: 10}},
    "fast": {"label": "Nháp nhanh (15 bước)", "steps": 15, "minutes": {3: 4, 5: 8}},
}
# Danh sách mặc định, giống hệt Phase 03. Negative prompt của người dùng được nối thêm vào sau.
NEGATIVE = ("blurry, low quality, jpeg artifacts, overexposed, static, subtitles, text, watermark, "
            "deformed, disfigured, extra fingers, fused fingers, messy background, ugly")
MAX_SEED = 2 ** 32 - 1
MIN_FREE_VRAM_GB = 6.0
MIN_FREE_RAM_GB = 3.0
MIN_FREE_DISK_GB = 1.0
STALL_SECONDS = 20 * 60

# (phần trăm bắt đầu, phần trăm kết thúc, lời hiển thị)
STAGES = {
    "starting": (0, 3, "Đang khởi động Wan"),
    "text": (3, 5, "Đang đọc prompt"),
    "image": (5, 6, "Đang đọc ảnh"),
    "model": (6, 8, "Đang nạp model lên GPU"),
    "sampling": (8, 90, "Đang tạo hình"),
    "decoding": (90, 98, "Đang dựng khung hình"),
    "saving": (98, 99, "Đang lưu MP4"),
    "retry": (8, 8, "Thiếu VRAM, đang dọn và thử lại cách ít tốn bộ nhớ hơn"),
}
# Lỗi do máy: tác vụ sau chạy ngay cũng sẽ lỗi như vậy.
# Bước của worker -> bước hiển thị. "copying" là lúc Studio chép MP4 vào thư viện.
STAGE_KEYS = {"starting": "loading", "text": "preparing", "image": "preparing", "model": "loading_model",
              "sampling": "generating", "retry": "generating", "decoding": "decoding", "saving": "encoding"}
ENVIRONMENT_CODES = {"no_gpu", "low_vram", "low_ram", "bad_model"}
JOB_ID = re.compile(r"wan-[0-9a-f]{32}")


class WanLocalProvider(VideoProvider):
    info = ProviderInfo(
        id="wan",
        name="Wan 2.2 Local",
        description="Tạo video thật bằng Wan 2.2 TI2V 5B trên GPU của máy này. Miễn phí, không gọi mạng.",
        is_real_api=False,
        usd_per_second=0.0,
        ratios=tuple(SIZES),
        durations=tuple(FRAMES),
        max_images=1,
        max_parallel=1,
        limits_note="Wan chỉ tạo 3 hoặc 5 giây, dùng tối đa 1 ảnh làm khung mở đầu (ảnh được cắt giữa cho khớp tỷ lệ), không có âm thanh.",
    )

    def __init__(self, jobs_dir: Path, comfy_dir: Path = config.WAN_COMFY_DIR, python: Path = config.WAN_PYTHON,
                 worker: Path = WORKER, overrides: dict | None = None):
        self.jobs_dir, self.comfy_dir, self.python, self.worker = jobs_dir, comfy_dir, python, worker
        self.overrides = overrides or {}  # chỉ dùng khi kiểm thử
        self.processes: dict[str, subprocess.Popen] = {}
        self.session: subprocess.Popen | None = None  # tiến trình đang chờ hoặc đang làm việc
        self.next_prompts: list[str] = []
        self.log = jobs_dir / "worker.log"

    def unavailable_reason(self) -> str | None:
        if sys.platform != "win32":
            return "Wan Local chỉ chạy được khi mở Studio trực tiếp trên Windows, không chạy trong Docker."
        if not self.python.is_file():
            return f"Không tìm thấy Python của ComfyUI tại {self.python}."
        for relative, min_gb in MODEL_FILES.values():
            path = self.comfy_dir / relative
            if not path.is_file():
                return f"Thiếu file model {path}. Studio không tự tải model."
            if path.stat().st_size < min_gb * 1024 ** 3:
                return f"File model {path.name} chưa đủ dung lượng, có thể tải dở."
        return None

    def _dir(self, provider_job_id: str) -> Path:
        if not JOB_ID.fullmatch(provider_job_id):
            raise ProviderError("Mã tác vụ Wan không hợp lệ.")
        return self.jobs_dir / provider_job_id

    def capabilities(self) -> Capabilities:
        return Capabilities(
            qualities=QUALITY, resolutions=SIZES, seed=True, negative_prompt=True, default_negative_prompt=NEGATIVE,
            stages=("loading", "preparing", "loading_model", "generating", "decoding", "encoding"))

    def model_files(self) -> list[dict]:
        out = []
        for key, (relative, min_gb) in MODEL_FILES.items():
            path = self.comfy_dir / relative
            size = path.stat().st_size if path.is_file() else 0
            out.append({"id": key, "name": path.name, "size_gb": round(size / 1024 ** 3, 2), "ok": size >= min_gb * 1024 ** 3})
        return out

    def worker_state(self) -> str:
        """busy: đang tạo video. idle: đã xong, còn chờ việc vài giây. stopped: không chạy, không giữ VRAM."""
        if self.session is None or self.session.poll() is not None:
            return "stopped"
        return "busy" if self.processes else "idle"

    def upcoming(self, prompts: list[str]) -> None:
        self.next_prompts = prompts[:10]

    def create(self, request: VideoRequest) -> str:
        if reason := self.unavailable_reason():
            raise ProviderError(reason)
        self.check(request)
        job_id = f"wan-{uuid.uuid4().hex}"
        folder = self._dir(job_id)
        folder.mkdir(parents=True)
        if shutil.disk_usage(folder).free < MIN_FREE_DISK_GB * 1024 ** 3:
            raise EnvironmentProblem("Ổ đĩa chứa Studio còn dưới 1 GB trống.")
        width, height = SIZES[request.ratio]
        spec = {
            "comfy_dir": str(self.comfy_dir),
            **{key: str(self.comfy_dir / relative) for key, (relative, _) in MODEL_FILES.items()},
            "prompt_cache": str(self.jobs_dir.parent / "wan_prompts"), "prompt": request.prompt, "next_prompts": self.next_prompts,
            "negative": ", ".join(filter(None, (NEGATIVE, request.options.get("negative_prompt", "").strip()))),
            "image": str(request.images[0]) if request.images else None,
            "width": width, "height": height, "frames": FRAMES[request.duration], "fps": FPS,
            "quality": request.options.get("wan_quality", "standard"),
            "steps": QUALITY[request.options.get("wan_quality", "standard")]["steps"],
            "easycache": QUALITY[request.options.get("wan_quality", "standard")].get("easycache"),
            "cfg": 5.0, "shift": 8.0, "seed": random.randrange(2 ** 32) if (seed := request.options.get("seed")) is None else seed,
            "min_free_vram_gb": MIN_FREE_VRAM_GB, "min_free_ram_gb": MIN_FREE_RAM_GB,
            "output": str(folder / "output.mp4"), "lock": str(folder / "alive.lock"),
            **self.overrides,
        }
        (folder / "job.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        self.processes[job_id] = self._send(folder / "job.json")
        return job_id

    def _send(self, job_file: Path) -> subprocess.Popen:
        """Giao việc cho tiến trình đang rảnh, không có thì mở tiến trình mới."""
        line = f"{job_file}\n".encode()
        if self.session is not None and self.session.poll() is None:
            try:
                self.session.stdin.write(line)
                self.session.stdin.flush()
                return self.session
            except OSError:
                pass  # vừa thoát vì hết giờ chờ
        self._close_session()
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONFAULTHANDLER": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        with open(self.log, "wb") as log:
            # Ưu tiên thấp để máy và Studio vẫn mượt. Không tách khỏi cửa sổ dòng lệnh:
            # đóng cửa sổ Studio thì tiến trình này cũng dừng.
            self.session = subprocess.Popen(
                [str(self.python), str(self.worker)], cwd=self.jobs_dir, env=env, stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=log, creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        self.session.stdin.write(line)
        self.session.stdin.flush()
        return self.session

    def _close_session(self) -> None:
        if self.session is not None:
            try:
                self.session.stdin.close()
            except OSError:
                pass
            self.session = None

    # --- Đọc trạng thái ------------------------------------------------------------

    @staticmethod
    def _events(folder: Path) -> list[dict]:
        try:
            lines = (folder / "events.jsonl").read_text(encoding="utf-8").split("\n")
        except FileNotFoundError:
            return []
        return [json.loads(line) for line in lines[:-1] if line]  # dòng cuối có thể đang ghi dở

    @staticmethod
    def _vram(folder: Path) -> dict | None:
        """Số đo lúc đang chạy: before là dòng đầu, now là dòng cuối, peak là lớn nhất tới giờ."""
        try:
            lines = (folder / "vram.jsonl").read_text(encoding="utf-8").split("\n")[:-1]
        except FileNotFoundError:
            return None
        rows = [json.loads(line) for line in lines if line]
        if not rows:
            return None
        return {"before": rows[0], "now": rows[-1],
                "peak": {k: max(r[k] for r in rows) for k in ("allocated", "reserved", "gpu")}}

    def _alive(self, job_id: str, folder: Path) -> bool:
        process = self.processes.get(job_id)
        if process is not None:
            return process.poll() is None
        if sys.platform != "win32":
            return False  # không có tiến trình Wan nào ở đây
        try:
            with open(folder / "alive.lock", "r+b") as f:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            return False
        except FileNotFoundError:
            return False
        except OSError:
            return True

    def get_status(self, provider_job_id: str) -> ProviderStatus:
        folder = self._dir(provider_job_id)
        alive = self._alive(provider_job_id, folder)  # hỏi trước khi đọc, để không bỏ lỡ sự kiện cuối
        events = self._events(folder)
        last = events[-1] if events else {}
        if last.get("event") == "done":
            return ProviderStatus("completed", 100, metadata=self._metadata(folder, last), vram=last["vram"])
        if last.get("event") == "error":
            return self._failed(provider_job_id, last["message"], self._vram(folder), last["code"] in ENVIRONMENT_CODES)
        if not alive:
            process = self.processes.get(provider_job_id)
            if process is None:
                return self._failed(provider_job_id, "Studio bị tắt khi đang tạo video. Hãy tạo lại.")
            code = process.returncode & 0xFFFFFFFF
            return self._failed(provider_job_id, f"Wan dừng đột ngột (mã {code:#x}). Chi tiết: {self.log}", self._vram(folder))
        since = last.get("t") or (folder / "job.json").stat().st_mtime
        if time.time() - since > STALL_SECONDS:
            self.cancel(provider_job_id)
            return ProviderStatus("failed", error="Wan không phản hồi trong 20 phút nên Studio đã dừng nó.")
        return replace(self._progress(events), vram=self._vram(folder))

    @staticmethod
    def _progress(events: list[dict]) -> ProviderStatus:
        last = events[-1] if events else {"stage": "starting"}
        begin, end, text = STAGES[last["stage"]]
        if last["stage"] != "sampling":
            return ProviderStatus("processing", begin, stage=text, stage_key=STAGE_KEYS[last["stage"]])
        step, steps = last["step"], last["steps"]
        marks = [e for e in events if e.get("stage") == "sampling" and e["step"] > 0]
        text = f"{text}: bước {step}/{steps}"
        if len(marks) >= 2 and step < steps:
            left = (marks[-1]["t"] - marks[0]["t"]) / (len(marks) - 1) * (steps - step)
            text += f", còn khoảng {max(1, round(left / 60))} phút"
        return ProviderStatus("processing", begin + (end - begin) * step // steps, stage=text, stage_key="generating")

    @staticmethod
    def _metadata(folder: Path, done: dict) -> dict:
        spec = json.loads((folder / "job.json").read_text(encoding="utf-8"))
        return {
            "model": MODEL_NAME, "width": done["width"], "height": done["height"], "fps": done["fps"],
            "frames": done["frames"], "video_seconds": round(done["frames"] / done["fps"], 2),
            "render_seconds": done["seconds"], "stage_seconds": done["times"], "reused": done["reused"],
            "oom_retry": done["oom_retry"], "stage_vram": done["stage_vram"], "worker_job": done["worker_job"],
            "steps": spec["steps"], "cfg": spec["cfg"], "seed": spec["seed"], "audio": False,
            "negative_prompt": spec["negative"], "quality": spec["quality"], "easycache": spec["easycache"], "model_calls": done.get("model_calls"),
            "peak_vram_gb": done["vram"]["peak"]["gpu"], "peak_worker_vram_gb": done["vram"]["peak"]["reserved"],
        }

    def _failed(self, job_id: str, message: str, vram: dict | None = None, environment: bool = False) -> ProviderStatus:
        self._drop_output(job_id)
        self.processes.pop(job_id, None)
        return ProviderStatus("failed", error=message, vram=vram, environment_error=environment)

    def _drop_output(self, job_id: str) -> None:
        try:
            (self._dir(job_id) / "output.mp4").unlink(missing_ok=True)
        except OSError:
            pass  # tiến trình vừa bị dừng có thể còn giữ file

    # --- Kết thúc -------------------------------------------------------------------

    def download(self, provider_job_id: str, request: VideoRequest, target: Path) -> None:
        output = self._dir(provider_job_id) / "output.mp4"
        if not output.is_file() or output.stat().st_size == 0:
            raise ProviderError("Wan báo xong nhưng không có file MP4.")
        shutil.copyfile(output, target)

    def cleanup(self, provider_job_id: str) -> None:
        self.processes.pop(provider_job_id, None)
        folder = self._dir(provider_job_id)
        for _ in range(20):  # worker còn giữ file trong tích tắc sau sự kiện cuối
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                return
            time.sleep(0.05)

    def cancel(self, provider_job_id: str) -> None:
        folder = self._dir(provider_job_id)
        if self._alive(provider_job_id, folder):
            # python.exe của venv chỉ là trình mở; tiến trình giữ GPU có pid ghi trong sự kiện
            # đầu. Khoá còn bị giữ nên pid đó chắc chắn vẫn là của Wan.
            pid = next((e["pid"] for e in self._events(folder) if "pid" in e), None)
            process = self.processes.get(provider_job_id)
            if pid:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            if process is not None:
                process.kill()
                process.wait(10)
        self._drop_output(provider_job_id)
        self.processes.pop(provider_job_id, None)

    def shutdown(self) -> None:
        for job_id in list(self.processes):
            self.cancel(job_id)
        self._close_session()  # tiến trình đang rảnh thấy stdin đóng thì tự thoát

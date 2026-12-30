"""Tạo video bằng Wan 2.2 TI2V 5B, lần lượt từng tác vụ.

Chạy bằng Python của ComfyUI (có torch), không phải .venv của Studio:

    python worker.py              đọc đường dẫn job.json từ stdin, mỗi dòng một tác vụ
    python worker.py <job.json>   làm một tác vụ rồi thoát

Mỗi thư mục tác vụ nhận: events.jsonl (tiến trình), vram.jsonl (số đo VRAM), alive.lock (khoá
giữ khi đang làm) và output.mp4. Log của thư viện đi ra stderr.

Vòng đời VRAM:
- Mỗi lúc chỉ một model lớn nằm trên GPU. Trước khi nạp model kế tiếp, make_room() bỏ model
  đang giữ nếu không đủ chỗ; đủ chỗ thì giữ lại cho tác vụ sau.
- release() chỉ được gọi giữa các giai đoạn, không gọi trong từng bước tạo hình.
- Xong tác vụ thì đo lại. Nếu tensor còn chiếm nhiều hơn mức cho phép, tiến trình tự thoát để
  Windows thu hồi toàn bộ, và Studio mở tiến trình mới cho tác vụ sau.
- Có lỗi thì luôn thoát, không dùng tiếp trạng thái không chắc chắn.
"""
from __future__ import annotations

import contextlib
import ctypes
import gc
import hashlib
import itertools
import json
import msvcrt
import os
import queue
import sys
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEGATIVE = ("blurry, low quality, jpeg artifacts, overexposed, static, subtitles, text, watermark, "
            "deformed, disfigured, extra fingers, fused fingers, messy background, ugly")
GB = 1024 ** 3
TILE, SMALL_TILE, TILE_OVERLAP = 36, 24, 8  # đơn vị latent, 1 = 16 pixel
# VRAM mỗi giai đoạn cần, GB, gồm cả model của nó (đo thật, xem docs/GPU_STABILITY_REPORT.md).
NEED_TEXT, NEED_IMAGE, NEED_DECODE = 6.4, 2.0, 5.8
LEAK_LIMIT_GB = 0.3
PROMPT_CACHE_FILES = 200


class WorkerError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Job:
    """Thư mục của một tác vụ: khoá, sự kiện và số đo VRAM."""

    def __init__(self, path: str):
        self.folder = Path(path).parent
        self.spec = {"negative": NEGATIVE, **json.loads(Path(path).read_text(encoding="utf-8"))}
        # Studio nhìn vào khoá để biết tác vụ còn sống, kể cả sau khi Studio khởi động lại.
        self.lock = open(self.spec["lock"], "a+b")  # noqa: SIM115
        msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
        self.events = open(self.folder / "events.jsonl", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        self.vram = open(self.folder / "vram.jsonl", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        self.stage = "starting"

    def emit(self, event: str, **data) -> None:
        self.stage = data.get("stage", self.stage)
        self.events.write(json.dumps({"event": event, "t": round(time.time(), 1), **data}, ensure_ascii=False) + "\n")

    def close(self) -> None:
        # Khoá thả sau cùng: Studio không được thấy "đã chết" trước khi đọc được sự kiện cuối.
        self.vram.close()
        self.events.close()
        self.lock.close()


class VramMeter(threading.Thread):
    """Theo dõi VRAM trong lúc làm một tác vụ.

    allocated: tensor đang dùng thật. reserved: PyTorch đang giữ, gồm cả phần trống để dùng lại.
    gpu: cả GPU, gồm chương trình khác.
    """

    def __init__(self, torch, job: Job):
        super().__init__(daemon=True)
        import psutil
        self.torch, self.job, self.done = torch, job, threading.Event()
        self.ram = psutil.virtual_memory
        self.min_ram = self.ram().available
        self.before = self.read()
        self.peak = dict(self.before)

    def read(self) -> dict:
        free, total = self.torch.cuda.mem_get_info()
        return {"allocated": round(self.torch.cuda.memory_allocated() / GB, 2),
                "reserved": round(self.torch.cuda.memory_reserved() / GB, 2),
                "gpu": round((total - free) / GB, 2), "total": round(total / GB, 2)}

    def note(self, value: dict) -> None:
        for key in ("allocated", "reserved", "gpu"):
            self.peak[key] = max(self.peak[key], value[key])

    def run(self):
        written = 0.0
        while not self.done.wait(0.25):
            value = self.read()
            self.note(value)
            self.min_ram = min(self.min_ram, self.ram().available)
            if time.time() - written >= 2:
                written = time.time()
                with contextlib.suppress(ValueError):  # file vừa đóng
                    self.job.vram.write(json.dumps({"stage": self.job.stage, **value}) + "\n")

    def stop(self) -> None:
        self.done.set()
        self.join()


def read_safetensors(path: str, torch, fp8: bool = False, device: str = "cpu") -> dict:
    """Đọc từng tensor bằng lệnh đọc file thường.

    safetensors.safe_open ánh xạ cả file vào bộ nhớ và làm torch 2.7 trên Windows sập
    (access violation) khi mở file lớn thứ hai, nên không dùng ở đây.
    fp8=True chuyển ma trận trọng số sang fp8 ngay khi đọc để chỉ chiếm một nửa chỗ.
    device="cuda" đưa từng tensor lên GPU ngay, RAM không phải chứa cả model.
    """
    types = {"F32": torch.float32, "F16": torch.float16, "BF16": torch.bfloat16, "F8_E4M3": torch.float8_e4m3fn,
             "U8": torch.uint8, "I8": torch.int8, "I32": torch.int32, "I64": torch.int64, "BOOL": torch.bool}
    out = {}
    with open(path, "rb", buffering=0) as f, ThreadPoolExecutor(1) as reader:
        size = int.from_bytes(f.read(8), "little")
        header = json.loads(f.read(size))
        header.pop("__metadata__", None)

        def read(info):
            begin, end = info["data_offsets"]
            raw = torch.empty(end - begin, dtype=torch.uint8)
            view = memoryview(raw.numpy())
            f.seek(8 + size + begin)
            done = 0
            while done < len(view):
                got = f.readinto(view[done:])
                if not got:
                    raise WorkerError("bad_model", f"File model bị thiếu dữ liệu: {Path(path).name}")
                done += got
            return raw.view(types[info["dtype"]]).reshape(info["shape"])

        # Đọc trước tensor kế tiếp trong lúc tensor này đang được chuyển lên GPU.
        ahead = deque()
        todo = iter(sorted(header.items(), key=lambda kv: kv[1]["data_offsets"][0]))
        ahead.extend((name, reader.submit(read, info)) for name, info in itertools.islice(todo, 2))
        while ahead:
            name, pending = ahead.popleft()
            tensor = pending.result()
            del pending
            ahead.extend((n, reader.submit(read, info)) for n, info in itertools.islice(todo, 1))
            # Dữ liệu tokenizer (uint8) phải ở CPU.
            if tensor.is_floating_point():
                tensor = tensor.to(device)
                if fp8 and tensor.ndim == 2:
                    tensor = tensor.to(torch.float8_e4m3fn)
            out[name] = tensor
    return out


class Engine:
    """Thư viện và model dùng chung cho các tác vụ trong cùng một tiến trình."""

    def __init__(self, spec: dict):
        sys.path.insert(0, str(HERE.parent / "app"))
        import netguard
        netguard.install()
        sys.path.pop(0)
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1")
        sys.path.insert(0, spec["comfy_dir"])
        import torch
        self.torch = torch
        if not torch.cuda.is_available():
            raise WorkerError("no_gpu", "PyTorch không thấy GPU CUDA. Hãy kiểm tra driver NVIDIA.")
        if spec.get("vram_fraction"):  # chỉ dùng để kiểm thử tình huống thiếu VRAM
            torch.cuda.set_per_process_memory_fraction(spec["vram_fraction"])
        self.gpu = torch.device("cuda", 0)
        self.comfy = None
        self.model = None  # model tạo hình đang giữ trên GPU, nếu có
        self.model_gb = 0.0
        self.prompts: dict[str, list] = {}  # kết quả đọc prompt, nằm ở RAM
        self.jobs_done = 0

    # --- VRAM ---------------------------------------------------------------------

    def free_gb(self) -> float:
        """Phần tác vụ này dùng được: trống trên GPU cộng phần PyTorch đang giữ mà chưa dùng."""
        cuda = self.torch.cuda
        return (cuda.mem_get_info()[0] + cuda.memory_reserved() - cuda.memory_allocated()) / GB

    def release(self) -> None:
        """Trả bộ nhớ của mọi thứ không còn ai giữ. self.model và self.prompts vẫn còn nguyên."""
        if self.comfy:
            self.comfy.model_management.current_loaded_models.clear()
        gc.collect()
        self.torch.cuda.empty_cache()

    def make_room(self, need_gb: float) -> None:
        if self.model is not None and self.free_gb() < need_gb:
            self.model, self.model_gb = None, 0.0
        self.release()

    def check_machine(self, spec: dict) -> None:
        """Chạy trước mỗi tác vụ. Chờ một lúc vì chương trình vừa đóng có thể chưa trả VRAM."""
        import psutil
        self.release()
        end = time.time() + spec.get("vram_wait_seconds", 15)
        need = spec["min_free_vram_gb"]
        while (free := self.free_gb() + self.model_gb) < need:
            if time.time() > end:
                raise WorkerError("low_vram", f"GPU chỉ còn {free:.1f} GB VRAM trống, cần ít nhất {need:.1f} GB. "
                                              "Hãy đóng game hoặc ứng dụng đang dùng GPU rồi thử lại.")
            time.sleep(1)
        ram = psutil.virtual_memory().available / GB
        if ram < spec["min_free_ram_gb"]:
            raise WorkerError("low_ram", f"Máy chỉ còn {ram:.1f} GB RAM trống, cần ít nhất {spec['min_free_ram_gb']:.1f} GB. "
                                         "Hãy đóng bớt ứng dụng rồi thử lại.")

    def import_comfy(self) -> None:
        if self.comfy:
            return
        import comfy.model_management
        import comfy.model_patcher
        import comfy.ops
        import comfy.sample
        import comfy.samplers
        import comfy.sd
        import comfy.utils
        # Tính prompt và negative prompt lần lượt. Gộp một lô cần thêm bộ nhớ tạm, dễ tràn sang
        # RAM và chậm đi nhiều lần trên GPU 8 GB.
        comfy.model_patcher.ModelPatcher.get_free_memory = lambda self, device: 0
        self.comfy = comfy

    @contextlib.contextmanager
    def assign_weights(self):
        """Dùng luôn tensor đã đọc làm trọng số, thay vì chép sang bản thứ hai."""
        patcher = self.comfy.model_patcher.ModelPatcher
        original = patcher.is_dynamic
        patcher.is_dynamic = lambda self: True
        try:
            yield
        finally:
            patcher.is_dynamic = original

    # --- Từng giai đoạn -------------------------------------------------------------

    def read_prompts(self, spec: dict, texts: list[str]) -> bool:
        """Trả về True nếu phải nạp bộ đọc prompt. Kết quả giống hệt nên được lưu lại để dùng tiếp."""
        torch = self.torch
        folder = Path(spec["prompt_cache"]) if spec.get("prompt_cache") else None
        encoder = Path(spec["text_encoder"])
        stat = encoder.stat()

        def file(text: str) -> Path:
            key = json.dumps(["wan22-v1", encoder.name, stat.st_size, stat.st_mtime_ns, text])
            return folder / f"{hashlib.sha256(key.encode()).hexdigest()}.pt"

        for text in texts:
            if folder and text not in self.prompts and file(text).is_file():
                try:
                    self.prompts[text] = torch.load(file(text), weights_only=True, map_location="cpu")
                    os.utime(file(text))
                except Exception:  # noqa: BLE001 - file hỏng thì đọc lại prompt từ đầu
                    traceback.print_exc()
        if all(t in self.prompts for t in texts):
            return False
        # Đã phải nạp bộ đọc prompt (khoảng 10 giây) thì đọc luôn prompt của các tác vụ đang chờ.
        missing = [t for t in dict.fromkeys([*texts, *spec.get("next_prompts", [])]) if t not in self.prompts]
        self.make_room(NEED_TEXT)
        comfy = self.comfy
        on_gpu = {"load_device": self.gpu, "offload_device": self.gpu, "initial_device": torch.device("cpu")}
        # Bắt buộc: gắn hệ số tỷ lệ của bản fp8. Thiếu bước này model vẫn chạy nhưng bỏ qua prompt.
        weights, _ = comfy.utils.convert_old_quants(read_safetensors(str(encoder), torch, device="cuda"))
        with self.assign_weights():
            clip = comfy.sd.load_text_encoder_state_dicts([weights], clip_type=comfy.sd.CLIPType.WAN, model_options=on_gpu)
        del weights
        for text in missing:
            encoded = clip.encode_from_tokens_scheduled(clip.tokenize(text))
            self.prompts[text] = [[c.cpu(), {k: v.cpu() if torch.is_tensor(v) else v for k, v in extra.items()}]
                                  for c, extra in encoded]
        del clip, encoded
        self.release()
        if folder:
            folder.mkdir(parents=True, exist_ok=True)
            for text in missing:
                part = file(text).with_suffix(f".{os.getpid()}.part")
                torch.save(self.prompts[text], part)
                os.replace(part, file(text))
            for old in sorted(folder.glob("*.pt"), key=lambda f: f.stat().st_mtime, reverse=True)[PROMPT_CACHE_FILES:]:
                old.unlink(missing_ok=True)
        return True

    def start_latent(self, spec: dict) -> dict:
        if not spec.get("image"):
            # Đúng như Wan22ImageToVideoLatent trả về khi không có ảnh; không cần nạp VAE.
            return {"samples": self.torch.zeros(
                [1, 48, (spec["frames"] - 1) // 4 + 1, spec["height"] // 16, spec["width"] // 16])}
        import numpy as np
        from comfy_extras.nodes_wan import Wan22ImageToVideoLatent
        from PIL import Image, ImageOps
        self.make_room(NEED_IMAGE)
        with Image.open(spec["image"]) as source:
            picture = ImageOps.exif_transpose(source).convert("RGB")
        image = self.torch.from_numpy(np.asarray(picture).astype("float32") / 255.0)[None]
        vae = self.comfy.sd.VAE(sd=read_safetensors(spec["vae"], self.torch))
        latent = Wan22ImageToVideoLatent.execute(vae, spec["width"], spec["height"], spec["frames"], 1, image)[0]
        latent = {k: v.cpu() if self.torch.is_tensor(v) else v for k, v in latent.items()}
        del vae  # VAE còn giữ 1,4 GB VRAM; để lại thì lúc tạo hình bị tràn sang RAM
        self.release()
        return latent

    def load_model(self, spec: dict) -> bool:
        """Trả về True nếu phải nạp, False nếu dùng lại model đang giữ trên GPU."""
        if self.model is not None:
            return False
        torch, sd = self.torch, self.comfy.sd
        from comfy_extras.nodes_model_advanced import ModelSamplingSD3
        before = torch.cuda.memory_allocated()
        with self.assign_weights():
            model = sd.load_diffusion_model_state_dict(
                read_safetensors(spec["diffusion_model"], torch, True, "cuda"),
                model_options={"dtype": torch.float8_e4m3fn, "offload_device": torch.device("cpu")})
        model.offload_device = self.gpu  # trọng số đã nằm trên GPU, không chuyển đi đâu nữa
        torch.cuda.empty_cache()
        for block in model.model.diffusion_model.blocks:
            block.ffn.whole = block.ffn.forward
        self.model = ModelSamplingSD3().patch(model, spec["shift"])[0]
        self.model_gb = (torch.cuda.memory_allocated() - before) / GB
        return True

    def split_ffn(self, parts: int) -> None:
        # FFN xử lý từng vị trí độc lập, nên chia nhỏ cho cùng kết quả với ít bộ nhớ tạm hơn.
        cat = self.torch.cat
        blocks = self.model.model.diffusion_model.blocks
        for block in blocks:
            block.ffn.forward = lambda x, whole=block.ffn.whole: cat([whole(c) for c in x.chunk(parts, dim=1)], dim=1)
        first = blocks[0].ffn.forward
        self.model_calls = 0  # số lần model thật sự chạy; EasyCache bỏ qua một phần

        def counted(x):
            self.model_calls += 1
            return first(x)
        blocks[0].ffn.forward = counted

    @contextlib.contextmanager
    def fp8_matmul(self, on: bool):
        """Nhân ma trận bằng fp8 trên phần cứng RTX 40. Nhanh hơn nhưng kết quả lệch nhẹ."""
        ops = self.comfy.ops
        layers = [m for m in self.model.model.diffusion_model.blocks.modules()
                  if type(m) is ops.manual_cast.Linear] if on else []
        for m in layers:
            m.__class__ = ops.fp8_ops.Linear
        try:
            yield
        finally:
            for m in layers:
                m.__class__ = ops.manual_cast.Linear

    def sample(self, spec: dict, latent: dict, job: Job):
        torch, comfy = self.torch, self.comfy
        steps, model = spec["steps"], self.model
        if spec.get("easycache"):
            # Bỏ qua lần chạy model khi kết quả gần như không đổi so với bước trước. Có đổi hình ảnh.
            from comfy_extras.nodes_easycache import EasyCacheNode
            model = EasyCacheNode.execute(model, spec["easycache"], 0.15, 0.95, False)[0]
        job.emit("stage", stage="sampling", step=0, steps=steps)
        samples = comfy.sample.sample(
            model, comfy.sample.prepare_noise(latent["samples"], spec["seed"]), steps, spec["cfg"],
            "uni_pc", "simple", self.prompts[spec["prompt"]], self.prompts[spec["negative"]], latent["samples"], denoise=1.0,
            noise_mask=latent.get("noise_mask"), seed=spec["seed"], disable_pbar=True,
            callback=lambda i, x0, x, n: job.emit("stage", stage="sampling", step=i + 1, steps=n))
        if not torch.isfinite(samples).all():
            raise WorkerError("bad_output", "Model trả về dữ liệu hỏng (NaN). Hãy thử lại với seed khác.")
        return samples.cpu()

    def decode(self, spec: dict, samples, tile: int):
        # Giải mã nguyên khung cần khoảng 10 GB, tràn sang RAM và chậm gấp nhiều lần.
        vae = self.comfy.sd.VAE(sd=read_safetensors(spec["vae"], self.torch))
        images = vae.decode_tiled(samples, tile_x=tile, tile_y=tile, overlap=TILE_OVERLAP)
        return images.reshape(-1, *images.shape[-3:]).cpu()

    def without_oom(self, job: Job, name: str, *attempts):
        """Thử lần lượt; hết VRAM thì dọn sạch rồi dùng cách ít tốn bộ nhớ hơn."""
        for n, attempt in enumerate(attempts):
            try:
                return attempt(), n
            except self.torch.OutOfMemoryError:
                if n == len(attempts) - 1:
                    raise
                traceback.print_exc()
            # Ra khỏi except thì biến tạm của lần lỗi mới được giải phóng.
            self.release()
            job.emit("stage", stage="retry", reason=name)

    # --- Một tác vụ -------------------------------------------------------------------

    def run(self, job: Job) -> bool:
        """Trả về True nếu bộ nhớ sạch và tiến trình dùng tiếp được."""
        torch, spec, started = self.torch, job.spec, time.time()
        self.check_machine(spec)
        meter = VramMeter(torch, job)
        meter.start()
        times, stage_peaks, reused = {}, {}, []

        @contextlib.contextmanager
        def lap(name):
            torch.cuda.reset_peak_memory_stats()
            began = time.time()
            yield
            times[name] = round(time.time() - began, 1)
            stage_peaks[name] = {"allocated": round(torch.cuda.max_memory_allocated() / GB, 2),
                                 "reserved": round(torch.cuda.max_memory_reserved() / GB, 2)}

        try:
            with torch.inference_mode():
                with lap("libraries"):
                    self.import_comfy()
                job.emit("stage", stage="text")
                with lap("text"):
                    if not self.read_prompts(spec, [spec["prompt"], spec["negative"]]):
                        reused.append("prompt")
                if spec.get("image"):
                    job.emit("stage", stage="image")
                with lap("image"):
                    latent = self.start_latent(spec)
                job.emit("stage", stage="model")
                with lap("model"):
                    if not self.load_model(spec):
                        reused.append("model")
                with lap("sampling"):
                    def sampling(parts):
                        self.split_ffn(parts)
                        with self.fp8_matmul(spec.get("fp8_matmul", False)):
                            return self.sample(spec, latent, job)
                    samples, retry = self.without_oom(job, "sampling", lambda: sampling(4), lambda: sampling(16))
                self.make_room(spec.get("decode_need_gb", NEED_DECODE))
                job.emit("stage", stage="decoding")
                with lap("decoding"):
                    tile = spec.get("tile", TILE)
                    images, small = self.without_oom(job, "decoding", lambda: self.decode(spec, samples, tile),
                                                     lambda: self.decode(spec, samples, SMALL_TILE))
            job.emit("stage", stage="saving")
            with lap("saving"):
                save_mp4(images, spec["output"], spec["fps"])
            frames, height, width = images.shape[:3]
            del images, samples, latent
            if len(self.prompts) > 50:
                self.prompts = {}  # vẫn còn trên đĩa
            self.release()
        finally:
            meter.stop()
        for value in stage_peaks.values():
            for key in ("allocated", "reserved"):
                meter.peak[key] = max(meter.peak[key], value[key])
        after = meter.read()
        clean = after["allocated"] <= self.model_gb + LEAK_LIMIT_GB
        self.jobs_done += 1
        job.emit("done", frames=frames, width=width, height=height, fps=spec["fps"],
                 seconds=round(time.time() - started, 1), times=times, reused=reused,
                 model_calls=self.model_calls,
                 oom_retry=[n for n, used in (("sampling", retry), ("decoding", small)) if used],
                 vram={"before": meter.before, "peak": meter.peak, "after": after}, stage_vram=stage_peaks,
                 min_free_ram_gb=round(meter.min_ram / GB, 2), worker_job=self.jobs_done, worker_kept=clean)
        return clean


def save_mp4(images, target: str, fps: int) -> None:
    from fractions import Fraction

    import av
    with av.open(target, "w", format="mp4", options={"movflags": "+faststart"}) as box:
        stream = box.add_stream("libx264", rate=fps, options={"crf": "17", "preset": "medium"})
        ctx = stream.codec_context
        ctx.width, ctx.height, ctx.pix_fmt = images.shape[2], images.shape[1], "yuv420p"
        for i, image in enumerate(images):
            pixels = (image.clamp(0, 1) * 255).round().byte().numpy()
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, fps)
            box.mux(stream.encode(frame))
        box.mux(stream.encode())
    with av.open(target) as box:  # đọc lại: chỉ báo thành công khi file thật sự mở được
        count = sum(1 for _ in box.decode(video=0))
    if count != len(images):
        raise WorkerError("bad_output", f"File MP4 chỉ có {count}/{len(images)} khung hình.")


def classify(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, KeyboardInterrupt):
        return "interrupted", "Studio bị tắt khi đang tạo video. Hãy tạo lại."
    if isinstance(exc, WorkerError):
        return exc.code, str(exc)
    text = f"{type(exc).__name__}: {exc}"
    if "OutOfMemory" in text or "CUDA out of memory" in text:
        return "oom", "Hết VRAM khi tạo video. Hãy đóng ứng dụng đang dùng GPU, hoặc chọn thời lượng ngắn hơn."
    if isinstance(exc, MemoryError) or "not enough memory" in text or "paging file" in text or "os error 1455" in text:
        return "low_ram", "Máy hết RAM khi nạp model. Hãy đóng bớt ứng dụng rồi thử lại."
    if "CUDA" in text or "cuda" in text:
        return "gpu", f"Lỗi GPU: {text.splitlines()[0][:300]}"
    return "internal", f"Wan gặp lỗi: {text.splitlines()[0][:300]}"


def job_paths():
    """Đường dẫn tác vụ. Hết việc quá STUDIO_WAN_IDLE giây, hoặc Studio đóng stdin, thì dừng."""
    if len(sys.argv) > 1:
        yield sys.argv[1]
        return
    lines: queue.Queue[str] = queue.Queue()
    # Windows treo mọi lời gọi tới stdin khi một luồng khác đang chờ đọc nó, mà DLL của numpy
    # hỏi stdin lúc được nạp. Nên đọc qua bản riêng và để stdin chính trỏ vào NUL.
    source = os.fdopen(os.dup(0), "rb")
    with open(os.devnull, "rb") as nothing:
        os.dup2(nothing.fileno(), 0)
    ctypes.windll.kernel32.SetStdHandle(-10, ctypes.c_void_p(msvcrt.get_osfhandle(0)))

    def pump():
        for line in source:
            lines.put(line.decode("utf-8").strip())
        lines.put("")

    threading.Thread(target=pump, daemon=True).start()
    wait = 30.0
    while True:
        try:
            path = lines.get(timeout=wait)
        except queue.Empty:
            return
        if not path:
            return
        yield path
        wait = float(os.environ.get("STUDIO_WAN_IDLE", 15))


def main() -> int:
    engine = None
    for path in job_paths():
        job = Job(path)
        try:
            job.emit("stage", stage="starting", pid=os.getpid())
            if engine is None:
                engine = Engine(job.spec)
            if not engine.run(job):
                return 0  # còn bộ nhớ chưa trả: thoát để Windows thu hồi
        except BaseException as error:  # noqa: BLE001 - mọi lỗi đều phải tới được Studio
            traceback.print_exc()
            code, message = classify(error)
            job.emit("error", code=code, message=message)
            return 1
        finally:
            job.close()
    return 0


if __name__ == "__main__":
    code = main()
    sys.stderr.flush()
    os._exit(code)  # thoát ngay, không chờ luồng đọc stdin; GPU do Windows thu hồi

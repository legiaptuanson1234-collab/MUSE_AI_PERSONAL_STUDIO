"""Đo riêng từng phần của Wan trên GPU thật, cùng đầu vào cho mọi cấu hình.

    <python của ComfyUI> -X utf8 -B backend\\tools\\profile_wan.py steps|load|vae <file_kết_quả.json> [latent.pt]

steps: một lượt chạy model (forward) với các cấu hình attention, FFN, fp8 khác nhau, kèm độ lệch so với cấu hình gốc.
load:  tốc độ khởi động, đọc file và chuyển lên GPU.
vae:   dựng khung hình với các cỡ ô khác nhau.
"""
import json
import sys
import time
from pathlib import Path

BEGIN = time.time()
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend" / "wan_worker")]
COMFY = Path("D:/AICR/ComfyUI_repo")
MODEL = COMFY / "models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"
VAE = COMFY / "models/vae/wan2.2_vae.safetensors"

import worker  # noqa: E402

mode, target = sys.argv[1], Path(sys.argv[2])
result = {}
sys.path.insert(0, str(COMFY))
t = time.time()
import torch  # noqa: E402

result["import_torch"] = round(time.time() - t, 2)
t = time.time()
import comfy.model_management as mm  # noqa: E402
import comfy.model_patcher  # noqa: E402
import comfy.ops  # noqa: E402
import comfy.sd  # noqa: E402

result["import_comfy"] = round(time.time() - t, 2)
GB = 1024 ** 3


def log(name, value):
    result[name] = value
    print(name, value, file=sys.stderr, flush=True)


def load_model():
    patcher = comfy.model_patcher.ModelPatcher
    original, patcher.is_dynamic = patcher.is_dynamic, lambda self: True
    try:
        model = comfy.sd.load_diffusion_model_state_dict(
            worker.read_safetensors(str(MODEL), torch, True, "cuda"),
            model_options={"dtype": torch.float8_e4m3fn, "offload_device": torch.device("cpu")})
    finally:
        patcher.is_dynamic = original
    model.offload_device = torch.device("cuda", 0)
    torch.cuda.empty_cache()
    mm.load_models_gpu([model], force_full_load=True)
    return model


def steps():
    from torch.nn.attention import SDPBackend, sdpa_kernel
    t = time.time()
    model = load_model()
    log("load_model", round(time.time() - t, 1))
    net = model.model.diffusion_model
    dtype = model.model.manual_cast_dtype or model.model.get_dtype()
    log("compute_dtype", str(dtype))
    plain = [b.ffn.forward for b in net.blocks]
    context = torch.randn(1, 512, 4096, device="cuda", dtype=dtype, generator=torch.Generator("cuda").manual_seed(2))

    def chunk(n):
        for b, whole in zip(net.blocks, plain, strict=True):
            b.ffn.forward = whole if n == 1 else (
                lambda x, whole=whole: torch.cat([whole(c) for c in x.chunk(n, dim=1)], dim=1))

    def forward(frames, i2v, repeat=2):
        gen = torch.Generator("cuda").manual_seed(3)
        x = torch.randn(1, 48, frames, 36, 64, device="cuda", dtype=dtype, generator=gen)
        step = torch.full((1, frames) if i2v else (1,), 700.0, device="cuda", dtype=dtype)
        if i2v:
            step[:, 0] = 0
        out, took = None, []
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        for _ in range(repeat):
            torch.cuda.synchronize()
            t = time.time()
            out = net(x, step, context)
            torch.cuda.synchronize()
            took.append(time.time() - t)
        return out.float().cpu(), {
            "seconds": round(min(took), 2), "first": round(took[0], 2),
            "peak_allocated_gb": round(torch.cuda.max_memory_allocated() / GB, 2),
            "peak_reserved_gb": round(torch.cuda.max_memory_reserved() / GB, 2)}

    chunk(4)
    for frames, i2v in ((19, False), (19, True), (31, False), (31, True)):
        log(f"goc_{'i2v' if i2v else 't2v'}_{(frames - 1) * 4 + 1}khung", forward(frames, i2v)[1])

    base, _ = forward(31, True)
    original_sdpa = comfy.ops.scaled_dot_product_attention

    def compare(name, make):
        try:
            with make():
                out, info = forward(31, True)
            info["rel_diff"] = float(((out - base).norm() / base.norm()))
            log(name, info)
        except Exception as e:  # noqa: BLE001
            log(name, f"không chạy được: {type(e).__name__}: {str(e).splitlines()[0][:160]}")
            torch.cuda.empty_cache()

    import contextlib

    @contextlib.contextmanager
    def backend(b):
        def sdpa(q, k, v, *a, **kw):
            with sdpa_kernel(b):
                return torch.nn.functional.scaled_dot_product_attention(q, k, v, *a, **kw)
        comfy.ops.scaled_dot_product_attention = sdpa
        try:
            yield
        finally:
            comfy.ops.scaled_dot_product_attention = original_sdpa

    @contextlib.contextmanager
    def ffn(n):
        chunk(n)
        try:
            yield
        finally:
            chunk(4)

    @contextlib.contextmanager
    def flags(**kw):
        old = {k: getattr(torch.backends.cuda.matmul, k) for k in kw}
        for k, v in kw.items():
            setattr(torch.backends.cuda.matmul, k, v)
        try:
            yield
        finally:
            for k, v in old.items():
                setattr(torch.backends.cuda.matmul, k, v)

    @contextlib.contextmanager
    def fp8_matmul():
        kinds = [m for m in net.blocks.modules() if isinstance(m, comfy.ops.manual_cast.Linear)]
        old = kinds[0].__class__
        for m in kinds:
            m.__class__ = comfy.ops.fp8_ops.Linear
        try:
            yield
        finally:
            for m in kinds:
                m.__class__ = old

    compare("attn_flash", lambda: backend(SDPBackend.FLASH_ATTENTION))
    compare("attn_efficient", lambda: backend(SDPBackend.EFFICIENT_ATTENTION))
    compare("attn_cudnn", lambda: backend(SDPBackend.CUDNN_ATTENTION))
    compare("ffn_2_phan", lambda: ffn(2))
    compare("ffn_8_phan", lambda: ffn(8))
    compare("fp8_matmul", fp8_matmul)

    # Thời gian của từng nhóm việc trong một lượt chạy.
    parts = {}

    def timed(name, fn):
        def inner(*a, **k):
            torch.cuda.synchronize()
            t = time.time()
            r = fn(*a, **k)
            torch.cuda.synchronize()
            parts[name] = parts.get(name, 0) + time.time() - t
            return r
        return inner

    for b in net.blocks:
        b.self_attn.forward = timed("self_attention_ca_lop", b.self_attn.forward)
        b.cross_attn.forward = timed("cross_attention", b.cross_attn.forward)
        b.ffn.forward = timed("ffn", b.ffn.forward)
    comfy.ops.scaled_dot_product_attention = timed("rieng_phep_attention", original_sdpa)
    whole = forward(31, True, 1)[1]["seconds"]
    log("chia_theo_viec_i2v_121khung", {"tong": whole, **{k: round(v, 2) for k, v in parts.items()}})


def load():
    for path in (COMFY / "models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", MODEL, VAE):
        t = time.time()
        data = open(path, "rb", buffering=0)  # noqa: SIM115
        buf, total = memoryview(bytearray(64 << 20)), 0
        while n := data.readinto(buf):
            total += n
        took = time.time() - t
        log(f"doc_{path.name}", {"gb": round(total / GB, 2), "seconds": round(took, 1), "gb_s": round(total / GB / took, 2)})
        t = time.time()
        worker.read_safetensors(str(path), torch, path == MODEL, "cuda")
        torch.cuda.synchronize()
        log(f"nap_{path.name}", round(time.time() - t, 1))
        torch.cuda.empty_cache()


def vae():
    latent = torch.load(sys.argv[3], weights_only=True)
    base = None
    for bench in (False, True):
        torch.backends.cudnn.benchmark = bench
        for tile, overlap in ((36, 8), (32, 8), (24, 8), (48, 8)):
            if bench and tile != 36:
                continue
            model = comfy.sd.VAE(sd=worker.read_safetensors(str(VAE), torch))
            torch.cuda.reset_peak_memory_stats()
            t = time.time()
            try:
                images = model.decode_tiled(latent, tile_x=tile, tile_y=max(tile, 36), overlap=overlap).float().cpu()
            except torch.OutOfMemoryError:
                log(f"o_{tile}", "hết VRAM")
                continue
            info = {"seconds": round(time.time() - t, 1), "dtype": str(model.vae_dtype),
                    "peak_allocated_gb": round(torch.cuda.max_memory_allocated() / GB, 2),
                    "peak_reserved_gb": round(torch.cuda.max_memory_reserved() / GB, 2)}
            if base is None:
                base = images
            else:
                mse = float(((images - base) ** 2).mean())
                info["psnr_voi_o_36"] = round(-10 * __import__("math").log10(max(mse, 1e-12)), 1)
            log(f"o_{tile}{'_benchmark' if bench else ''}", info)
            del model, images
            mm.current_loaded_models.clear()
            __import__("gc").collect()
            torch.cuda.empty_cache()


with torch.inference_mode():
    {"steps": steps, "load": load, "vae": vae}[mode]()
result["total"] = round(time.time() - BEGIN, 1)
target.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

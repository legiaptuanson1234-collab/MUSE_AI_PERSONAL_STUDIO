"""So các cách tăng tốc có đổi hình ảnh, cùng prompt và seed, trên GPU thật.

    <python của ComfyUI> -X utf8 -B backend\\tools\\compare_speedups.py <job.json mẫu> <thư mục kết quả> [tên,tên...]

Nạp model một lần, tạo latent cho từng cấu hình rồi dựng MP4. Ghi compare.json gồm thời gian,
số lần chạy model và độ giống (PSNR) của từng khung hình so với cấu hình gốc.
"""
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "wan_worker"))
import worker  # noqa: E402

CASES = {
    "goc": {}, "easycache_005": {"easycache": 0.05}, "easycache_010": {"easycache": 0.10},
    "easycache_020": {"easycache": 0.20}, "fp8_matmul": {"fp8_matmul": True},
}


class Quiet:
    def emit(self, *a, **k):
        pass


spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(CASES)
engine = worker.Engine(spec)
torch = engine.torch
engine.import_comfy()
result, latents = {}, {}
with torch.inference_mode():
    engine.read_prompts(spec, [spec["prompt"], worker.NEGATIVE])
    start = engine.start_latent(spec)
    engine.load_model(spec)
    for name in names:
        engine.split_ffn(4)
        torch.cuda.reset_peak_memory_stats()
        t = time.time()
        with engine.fp8_matmul(CASES[name].get("fp8_matmul", False)):
            latents[name] = engine.sample({**spec, **CASES[name]}, start, Quiet())
        result[name] = {"sampling_seconds": round(time.time() - t, 1), "model_calls": engine.model_calls,
                        "peak_allocated_gb": round(torch.cuda.max_memory_allocated() / worker.GB, 2),
                        "peak_reserved_gb": round(torch.cuda.max_memory_reserved() / worker.GB, 2)}
        torch.save(latents[name], out / f"{name}.latent.pt")
        print(name, result[name], flush=True)
    engine.make_room(99)
    base = None
    for name in names:
        images = engine.decode(spec, latents[name], worker.TILE).clamp(0, 1)
        worker.save_mp4(images, str(out / f"{name}.mp4"), spec["fps"])
        engine.release()
        small = images.half()
        if base is None:
            base = small
            continue
        psnr = [-10 * math.log10(max(float(((a.float() - b.float()) ** 2).mean()), 1e-12)) for a, b in zip(small, base, strict=True)]
        result[name] |= {"psnr_mean": round(sum(psnr) / len(psnr), 1), "psnr_min": round(min(psnr), 1)}
        print(name, result[name], flush=True)
(out / "compare.json").write_text(json.dumps(result, indent=1), encoding="utf-8")

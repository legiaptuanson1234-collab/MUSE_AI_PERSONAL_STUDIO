"""Kiểm thử lỗi trên GPU thật, dùng worker thật và thư mục tạm riêng.

    .venv\\Scripts\\python.exe -X utf8 backend\\tools\\check_wan_failures.py

Không chạy khi Studio đang tạo video. Mất khoảng 3 phút.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.providers.base import VideoRequest  # noqa: E402
from app.providers.wan_local import WanLocalProvider  # noqa: E402

REQUEST = VideoRequest("text_to_video", "A red ball rolls on grass", "16:9", 3, (), {"wan_quality": "fast"})


def vram() -> int:
    return int(subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0])


def run(name, root, until, **overrides):
    provider = WanLocalProvider(Path(root) / name, overrides=overrides)
    job = provider.create(REQUEST)
    end = time.time() + 180
    while time.time() < end:
        s = provider.get_status(job)
        if until(s):
            return provider, job, s
        time.sleep(0.3)
    provider.shutdown()
    raise SystemExit(f"FAIL {name}: hết giờ, {s}")


def expect(name, ok, detail):
    print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
    return ok


def failed(s):
    return s.state != "processing"


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
    idle, ok = vram(), True
    s = run("low_vram", root, failed, min_free_vram_gb=20)[2]
    ok &= expect("thiếu VRAM trước khi chạy", s.state == "failed" and "VRAM trống" in s.error, s.error)
    s = run("low_ram", root, failed, min_free_ram_gb=100)[2]
    ok &= expect("thiếu RAM trước khi chạy", s.state == "failed" and "RAM trống" in s.error, s.error)
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    s = run("no_gpu", root, failed)[2]
    del os.environ["CUDA_VISIBLE_DEVICES"]
    ok &= expect("không thấy GPU", s.state == "failed" and "không thấy GPU" in s.error, s.error)
    s = run("oom", root, failed, vram_fraction=0.4)[2]
    ok &= expect("hết VRAM giữa chừng", s.state == "failed" and "Hết VRAM" in s.error, s.error)

    first, job, s = run("cancel", root, lambda s: failed(s) or "bước 1/" in (s.stage or ""))
    busy = vram()
    # Provider mới, như khi Studio bị tắt đột ngột rồi mở lại trong lúc Wan vẫn chạy.
    second = WanLocalProvider(first.jobs_dir)
    seen = second.get_status(job)
    ok &= expect("Studio mở lại vẫn theo dõi được Wan", seen.state == "processing", seen.stage)
    began = time.time()
    second.cancel(job)
    first.processes[job].wait(10)
    took = time.time() - began
    time.sleep(1.5)
    after = vram()
    ok &= expect("huỷ khi đang tạo hình, trả lại VRAM", after < idle + 300 and second.get_status(job).state == "failed",
                 f"{busy} -> {after} MiB, ban đầu {idle} MiB, dừng trong {took:.1f} giây")
sys.exit(not ok)

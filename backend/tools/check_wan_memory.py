"""Hai phép thử bộ nhớ trên GPU thật, video 3 giây chỉ 2 bước nên hình không dùng được.

    .venv\\Scripts\\python.exe -X utf8 backend\\tools\\check_wan_memory.py <file kết quả.json>

1. Hết VRAM giữa chừng: worker có tự dọn rồi chạy lại bằng cách ít tốn bộ nhớ không.
2. Giữ model trên GPU lúc giải mã: có vừa 8 GB không, có nhanh hơn không.
Không chạy khi Studio đang tạo video.
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.providers.base import VideoRequest  # noqa: E402
from app.providers.wan_local import WanLocalProvider  # noqa: E402

REQUEST = VideoRequest("text_to_video", "A red ball rolls on grass", "16:9", 3, (), {"wan_quality": "fast", "seed": 1})
CASES = {
    "mac_dinh": ({}, 2),
    "gioi_han_066": ({"vram_fraction": 0.66}, 1),
    "gioi_han_060": ({"vram_fraction": 0.60}, 1),
    "giu_model_o_16": ({"decode_need_gb": 2.0, "tile": 16}, 2),
    "giu_model_o_36": ({"decode_need_gb": 0.5}, 1),
}
out, result = Path(sys.argv[1]), {}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
    for name, (overrides, times) in CASES.items():
        provider = WanLocalProvider(Path(root) / name, overrides={"steps": 2, **overrides})
        rows = []
        for _ in range(times):
            began = time.time()
            job = provider.create(REQUEST)
            while (s := provider.get_status(job)).state == "processing" and time.time() - began < 300:
                time.sleep(0.3)
            done = [json.loads(line) for line in (provider.jobs_dir / job / "events.jsonl").read_text(encoding="utf-8").splitlines()]
            last = done[-1]
            rows.append({"state": s.state, "error": s.error, "wall": round(time.time() - began, 1),
                         "retries": [e["reason"] for e in done if e.get("stage") == "retry"],
                         **{k: last.get(k) for k in ("times", "reused", "oom_retry", "vram", "stage_vram")}})
            print(name, rows[-1], flush=True)
        provider.shutdown()
        result[name] = rows
        out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(2)

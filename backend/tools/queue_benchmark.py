"""Thêm loạt video chuẩn vào hàng đợi của một Studio đang chạy, chờ xong và ghi số đo thật.

    .venv\\Scripts\\python.exe -X utf8 backend\\tools\\queue_benchmark.py http://127.0.0.1:8791 <ảnh.png> <kết quả.json>

Nên dùng một Studio riêng (đặt STUDIO_STORAGE và STUDIO_PORT) để không lẫn vào thư viện.
"""
import json
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

base, picture, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
LIGHTHOUSE = ("A stylized 2D animated lighthouse on a rocky cliff at sunrise, violet and gold sky, waves breaking on the rocks, "
              "seagulls flying, the camera slowly pulls back over the sea.")
ROSES = ("The rose field sways gently in the wind, petals drift through the air, the sun glows, the camera slowly moves forward "
         "along the path. 2D animation style.")
CASES = [
    ("T2V 3 giây, 20 bước", LIGHTHOUSE, False, "16:9", 3, "balanced", 3054079943),
    ("I2V 5 giây, 30 bước", ROSES, True, "16:9", 5, "standard", 1847238361),
    ("I2V 5 giây, 30 bước, tăng tốc", ROSES, True, "16:9", 5, "boost", 1847238361),
    ("T2V 3 giây, 15 bước", LIGHTHOUSE, False, "16:9", 3, "fast", 3054079943),
    ("T2V 3 giây dọc, 15 bước", "A paper lantern floats above a quiet river at night, warm light on the water, slow upward camera.",
     False, "9:16", 3, "fast", 7),
    ("I2V 3 giây, 15 bước", ROSES, True, "16:9", 3, "fast", 1847238361),
]


def call(path, data=None, raw=None):
    body = raw if raw is not None else json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(base + path, body, {"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(r) as f:
        return json.load(f)


def gpu():
    text = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu,temperature.gpu,power.draw",
                                    "--format=csv,noheader,nounits"], text=True)
    return [float(v) for v in text.split(",")]


image = call("/api/uploads", raw=picture.read_bytes())["name"]
before = gpu()[0]
jobs = call("/api/jobs/batch", {"jobs": [
    {"request_id": str(uuid.uuid4()), "provider": "wan", "mode": "image_to_video" if i else "text_to_video", "prompt": p,
     "ratio": r, "duration": d, "images": [image] if i else [], "wan_quality": q, "seed": s} for _, p, i, r, d, q, s in CASES]})
samples, rows = {j["id"]: [] for j in jobs}, {}
while len(rows) < len(jobs):
    reading = gpu()
    for (name, *_), job in zip(CASES, jobs, strict=True):
        if job["id"] in rows:
            continue
        now = call(f"/api/jobs/{job['id']}")
        if now["status"] == "processing":
            samples[job["id"]].append(reading)
        if now["finished_at"]:
            g = samples[job["id"]]
            rows[job["id"]] = {"name": name, "id": job["id"], "status": now["status"], "error": now["error"],
                               "wall_seconds": round(now["finished_at"] - now["submitted_at"], 1), "metadata": now["metadata"],
                               "gpu_mib_max": max((x[0] for x in g), default=None), "temp_max": max((x[2] for x in g), default=None),
                               "util_mean": round(sum(x[1] for x in g) / len(g)) if g else None,
                               "watt_mean": round(sum(x[3] for x in g) / len(g), 1) if g else None}
            print(name, now["status"], rows[job["id"]]["wall_seconds"], now["metadata"].get("vram"), flush=True)
            out.write_text(json.dumps({"gpu_mib_before": before, "jobs": list(rows.values())}, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(2)
time.sleep(25)  # quá thời gian chờ việc, worker phải tắt và trả VRAM
after = gpu()[0]
out.write_text(json.dumps({"gpu_mib_before": before, "gpu_mib_after": after, "jobs": list(rows.values())}, ensure_ascii=False, indent=1), encoding="utf-8")
print("VRAM cả GPU trước", before, "sau", after)

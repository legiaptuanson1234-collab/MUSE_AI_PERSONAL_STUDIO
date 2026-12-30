"""Thay cho worker thật khi kiểm thử: cùng giao thức, không cần GPU. Prompt chọn kịch bản."""
import json
import msvcrt
import os
import sys
import time
from pathlib import Path

VRAM = {"allocated": 5.0, "reserved": 6.0, "gpu": 6.4, "total": 8.0}
IDLE = {"allocated": 0.0, "reserved": 0.0, "gpu": 0.3, "total": 8.0}


def run(path, number):
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    lock = open(spec["lock"], "a+b")
    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    events = open(Path(path).parent / "events.jsonl", "a", encoding="utf-8", buffering=1)
    vram = open(Path(path).parent / "vram.jsonl", "a", encoding="utf-8", buffering=1)

    def emit(event, **data):
        events.write(json.dumps({"event": event, "t": time.time(), **data}) + "\n")

    emit("stage", stage="starting", pid=os.getpid())
    vram.write(json.dumps(IDLE) + "\n" + json.dumps(VRAM) + "\n")
    scenario = spec["prompt"]
    if scenario in ("oom", "low_vram"):
        emit("error", code=scenario, message="Hết VRAM khi tạo video.")
        os._exit(1)
    if scenario == "crash":
        os._exit(5)
    if scenario == "hang":
        time.sleep(60)
    for step in range(5):
        emit("stage", stage="sampling", step=step, steps=4)
        time.sleep(0.1)
    if scenario != "no file":
        Path(spec["output"]).write_bytes(b"real video bytes")
    emit("done", frames=spec["frames"], width=spec["width"], height=spec["height"], fps=24, seconds=1.0, times={},
         reused=[], oom_retry=[], stage_vram={}, vram={"before": IDLE, "peak": VRAM, "after": IDLE},
         min_free_ram_gb=4.0, worker_job=number, worker_kept=True)
    vram.close()
    events.close()
    lock.close()


for n, line in enumerate(sys.stdin.buffer, 1):
    run(line.decode("utf-8").strip(), n)

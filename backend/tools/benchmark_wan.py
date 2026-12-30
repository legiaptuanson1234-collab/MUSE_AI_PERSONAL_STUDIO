"""Chạy worker Wan thật với prompt, ảnh và seed cố định, ghi số đo mỗi giây.

    .venv\\Scripts\\python.exe -X utf8 backend\\tools\\benchmark_wan.py <kế_hoạch.json>

Kế hoạch: {"worker": đường dẫn worker.py, "out": thư mục kết quả, "cases": [{"name": ..., ...ghi đè job}]}
Mỗi trường hợp tạo <out>/<name>/ gồm output.mp4, events.jsonl, samples.csv, result.json.
Trường hợp đã có result.json thì bỏ qua, không ghi đè.
"""
import json
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config  # noqa: E402
from app.providers.wan_local import MODEL_FILES  # noqa: E402

QUERY = "memory.used,utilization.gpu,clocks.sm,power.draw,temperature.gpu"
RAM = ("import psutil,time,sys\npsutil.cpu_percent()\nwhile 1:\n time.sleep(1); m=psutil.virtual_memory();"
       " print(time.time(), psutil.cpu_percent(), round(m.available/2**30,2), flush=True)")


class Monitor:
    """GPU và CPU/RAM của cả máy, mỗi giây một dòng."""

    def __init__(self):
        self.rows, self.ram = [], []
        self.gpu_process = subprocess.Popen(
            ["nvidia-smi", f"--query-gpu={QUERY}", "--format=csv,noheader,nounits", "-l", "1"],
            stdout=subprocess.PIPE, text=True)
        self.ram_process = subprocess.Popen([str(config.WAN_PYTHON), "-c", RAM], stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._gpu, daemon=True).start()
        threading.Thread(target=self._ram, daemon=True).start()

    def _gpu(self):
        for line in self.gpu_process.stdout:
            try:
                self.rows.append((time.time(), *map(float, line.split(","))))
            except ValueError:
                pass

    def _ram(self):
        for line in self.ram_process.stdout:
            self.ram.append(tuple(map(float, line.split())))

    def stop(self):
        self.gpu_process.kill()
        self.ram_process.kill()


def stage_table(events, monitor):
    """Mỗi giai đoạn: thời gian, VRAM đỉnh cả GPU, mức dùng GPU, xung, công suất, CPU, RAM trống."""
    marks = []
    for e in events:
        name = e.get("stage") or e["event"]
        if not marks or marks[-1][0] != name:
            marks.append((name, e["t"]))
    out = {}
    for (name, begin), (_, end) in zip(marks, marks[1:], strict=False):
        g = [r for r in monitor.rows if begin <= r[0] <= end]
        c = [r for r in monitor.ram if begin <= r[0] <= end]
        row = {"seconds": round(end - begin, 1)}
        if g:
            row |= {"vram_peak_mib": max(r[1] for r in g), "gpu_util": round(statistics.mean(r[2] for r in g)),
                    "sm_mhz": round(statistics.mean(r[3] for r in g)), "watt": round(statistics.mean(r[4] for r in g), 1),
                    "temp_max": max(r[5] for r in g)}
        if c:
            row |= {"cpu": round(statistics.mean(r[1] for r in c)), "ram_free_min_gb": min(r[2] for r in c)}
        out[name] = row
    return out


def run(case, worker, out):
    case = dict(case)
    folder = out / case.pop("name")
    if (folder / "result.json").exists():
        print("bỏ qua", folder.name, flush=True)
        return
    folder.mkdir(parents=True, exist_ok=True)
    spec = {
        "comfy_dir": str(config.WAN_COMFY_DIR),
        **{k: str(config.WAN_COMFY_DIR / p) for k, (p, _) in MODEL_FILES.items()},
        "weights": "fp8", "image": None, "width": 1024, "height": 576, "frames": 73, "fps": 24, "steps": 15,
        "cfg": 5.0, "shift": 8.0, "seed": 1, "min_free_vram_gb": 6.0, "min_free_ram_gb": 2.0,
        "output": str(folder / "output.mp4"), "lock": str(folder / "alive.lock"), **case,
    }
    (folder / "job.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    monitor = Monitor()
    time.sleep(2.5)
    began = time.time()
    # Worker Phase 03 ghi sự kiện ra stdout; worker mới tự ghi events.jsonl.
    old = "phase03" in str(worker)
    with open(folder / ("events.jsonl" if old else "stdout.txt"), "wb") as events, open(folder / "log.txt", "wb") as log:
        code = subprocess.call([str(config.WAN_PYTHON), "-X", "utf8", "-B", str(worker), str(folder / "job.json")],
                               cwd=folder, stdout=events, stderr=log)
    wall = time.time() - began
    time.sleep(2.5)
    monitor.stop()
    lines = [json.loads(x) for x in (folder / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    steps = [e["t"] for e in lines if e.get("stage") == "sampling"]
    gaps = [b - a for a, b in zip(steps, steps[1:], strict=False)]
    result = {
        "name": folder.name, "exit": code, "wall_seconds": round(wall, 1), "last_event": lines[-1] if lines else None,
        "startup_seconds": round(lines[1]["t"] - began, 1) if len(lines) > 1 else None,
        "step_seconds_median": round(statistics.median(gaps[1:] or gaps), 2) if gaps else None,
        "step_seconds_first": round(gaps[0], 2) if gaps else None,
        "vram_before_mib": monitor.rows[0][1], "vram_after_mib": monitor.rows[-1][1],
        "stages": stage_table(lines, monitor),
    }
    ram = {int(r[0]): r for r in monitor.ram}
    with open(folder / "samples.csv", "w", encoding="utf-8") as f:
        f.write("second,vram_mib,gpu_util,sm_mhz,watt,temp,cpu,ram_free_gb\n")
        for r in monitor.rows:
            m = ram.get(int(r[0]), (0, "", ""))
            f.write(",".join(map(str, (round(r[0] - began, 1), *r[1:], m[1], m[2]))) + "\n")
    (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(folder.name, "exit", code, "wall", result["wall_seconds"], "step", result["step_seconds_median"], flush=True)


if __name__ == "__main__":
    plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for item in plan["cases"]:
        run(item, Path(plan["worker"]), Path(plan["out"]))

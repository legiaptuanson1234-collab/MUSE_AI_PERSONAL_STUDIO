"""WanLocalProvider với worker giả lập. Lần chạy GPU thật được ghi trong docs/TEST_REPORT.md."""
import json
import os
import queue
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from conftest import PNG, body, wait_done

from app import netguard
from app.db import Database
from app.providers import wan_local
from app.providers.base import Unsupported, VideoRequest
from app.providers.mock import MockProvider
from app.providers.registry import build_providers
from app.providers.wan_local import SIZES, WanLocalProvider

FAKE = Path(__file__).with_name("fake_wan_worker.py")
WORKER = Path(os.environ.get("TEST_WAN_WORKER") or Path(__file__).parents[1] / "backend" / "wan_worker" / "worker.py")


@pytest.fixture
def make_wan(tmp_path, monkeypatch):
    comfy = tmp_path / "comfy"
    monkeypatch.setattr(wan_local, "MODEL_FILES", {k: (p, 0) for k, (p, _) in wan_local.MODEL_FILES.items()})
    for relative, _ in wan_local.MODEL_FILES.values():
        (comfy / relative).parent.mkdir(parents=True, exist_ok=True)
        (comfy / relative).write_bytes(b"x")
    made = []

    def make():
        made.append(WanLocalProvider(tmp_path / "storage" / "wan_jobs", comfy, Path(sys.executable), FAKE))
        return made[-1]
    yield make
    for p in made:
        p.shutdown()


@pytest.fixture
def wan_client(make_client, make_wan, paths):
    def make():
        return make_client(providers={**build_providers(paths), "mock": MockProvider(0.3), "wan": make_wan()})
    return make


def wan(**over):
    return body(provider="wan", **over)


def test_video_and_model_info_are_saved(wan_client, paths):
    with wan_client() as c:
        job, seen = wait_done(c, c.post("/api/jobs", json=wan(ratio="9:16", duration=3)).json()["id"])
        assert job["status"] == "completed" and c.get(job["video_url"]).content == b"real video bytes"
    assert job["is_demo"] is False and job["charged_cost_usd"] == 0
    m = job["metadata"]
    assert m["model"].startswith("Wan 2.2") and (m["width"], m["height"], m["frames"]) == (576, 1024, 73)
    assert m["render_seconds"] == 1.0 and m["audio"] is False and m["seed"] >= 0
    progress = [p for _, p in seen]
    assert progress == sorted(progress)
    assert not any((paths.storage / "wan_jobs").glob("wan-*"))  # đã dọn file tạm
    with wan_client() as c:  # mở lại Studio
        assert c.get("/api/jobs").json() == [job]


def test_only_one_wan_job_runs_but_demo_is_not_blocked(wan_client):
    with wan_client() as c:
        first = c.post("/api/jobs", json=wan(prompt="hang")).json()["id"]
        second = c.post("/api/jobs", json=wan()).json()["id"]
        demo = c.post("/api/jobs", json=body(provider="mock")).json()["id"]
        assert wait_done(c, demo)[0]["status"] == "completed"
        assert c.get(f"/api/jobs/{first}").json()["status"] == "processing"
        assert c.get(f"/api/jobs/{second}").json()["status"] == "waiting"
        assert "huỷ" in c.post(f"/api/jobs/{first}/cancel").json()["error"]
        assert wait_done(c, second)[0]["status"] == "completed"  # huỷ xong thì tới lượt tác vụ sau
        assert c.get(f"/api/jobs/{first}").json()["status"] == "cancelled"


def test_cancel_waiting_and_unknown_job(wan_client):
    with wan_client() as c:
        first = c.post("/api/jobs", json=wan(prompt="hang")).json()["id"]
        second = c.post("/api/jobs", json=wan()).json()["id"]
        assert c.post(f"/api/jobs/{second}/cancel").json()["status"] == "cancelled"
        assert c.post(f"/api/jobs/{first}/cancel").json()["status"] == "cancelled"
        assert c.post("/api/jobs/nope/cancel").status_code == 404


@pytest.mark.parametrize("prompt, words", [
    ("oom", "Hết VRAM"), ("crash", "dừng đột ngột"), ("no file", "không có file MP4")])
def test_errors_are_never_success(wan_client, prompt, words):
    with wan_client() as c:
        job, _ = wait_done(c, c.post("/api/jobs", json=wan(prompt=prompt)).json()["id"])
    assert job["status"] == "failed" and words in job["error"] and job["video_url"] is None


def test_unsupported_options_are_refused(wan_client):
    with wan_client() as c:
        for duration in (8, 10, 15):
            r = c.post("/api/jobs", json=wan(duration=duration))
            assert r.status_code == 422 and "không hỗ trợ" in r.json()["detail"]
        names = [c.post("/api/uploads", content=PNG).json()["name"] for _ in range(2)]
        r = c.post("/api/jobs", json=wan(mode="image_to_video", images=names))
        assert r.status_code == 422 and "chỉ dùng được 1 ảnh" in r.json()["detail"]
        assert c.post("/api/jobs", json=body(provider="mock", duration=3)).status_code == 422
        assert c.get("/api/stats").json()["all"]["total"] == 0


def test_closing_studio_stops_wan(wan_client, make_wan):
    with wan_client() as c:
        job_id = c.post("/api/jobs", json=wan(prompt="hang")).json()["id"]
        while not c.get(f"/api/jobs/{job_id}").json()["stage"]:
            time.sleep(0.05)
        time.sleep(0.5)
    with wan_client() as c:
        job, _ = wait_done(c, job_id)
    assert job["status"] == "failed" and "Studio bị tắt" in job["error"]


def wait_status(provider, job_id, state):
    end = time.time() + 10
    while (s := provider.get_status(job_id)).state != state:
        assert time.time() < end, s
        time.sleep(0.05)
    return s


def test_new_studio_follows_worker_that_survived(make_wan):
    first = make_wan()
    job_id = first.create(VideoRequest("text_to_video", "x", "16:9", 5))
    time.sleep(0.3)
    assert make_wan().get_status(job_id).state == "processing"
    assert wait_status(make_wan(), job_id, "completed").metadata["frames"] == 121


def test_new_studio_can_cancel_surviving_worker(make_wan):
    first = make_wan()
    job_id = first.create(VideoRequest("text_to_video", "hang", "16:9", 5))
    while not first._events(first._dir(job_id)):
        time.sleep(0.05)
    make_wan().cancel(job_id)
    first.processes[job_id].wait(5)
    assert make_wan().get_status(job_id).state == "failed"


def test_silent_worker_is_stopped(make_wan, monkeypatch):
    p = make_wan()
    job_id = p.create(VideoRequest("text_to_video", "hang", "16:9", 5))
    process = p.processes[job_id]
    monkeypatch.setattr(wan_local, "STALL_SECONDS", -1)
    assert "không phản hồi" in p.get_status(job_id).error
    assert process.poll() is not None


def test_job_spec(make_wan, tmp_path):
    p = make_wan()
    image = tmp_path / "a.png"
    job_id = p.create(VideoRequest("image_to_video", "x", "4:3", 5, (image,), {"wan_quality": "fast"}))
    spec = json.loads((p._dir(job_id) / "job.json").read_text(encoding="utf-8"))
    assert (spec["image"], spec["frames"], spec["steps"]) == (str(image), 121, 15)
    wait_status(p, job_id, "completed")
    for ratio, (w, h) in SIZES.items():
        a, b = map(int, ratio.split(":"))
        assert w * b == h * a and w % 32 == h % 32 == 0


def test_missing_model_is_reported_not_downloaded(wan_client, tmp_path):
    with wan_client() as c:
        (tmp_path / "comfy/models/vae/wan2.2_vae.safetensors").unlink()
        info = next(p for p in c.get("/api/config").json()["providers"] if p["id"] == "wan")
        assert "Thiếu file model" in info["unavailable"]
        assert c.put("/api/settings", json={"provider": "wan"}).status_code == 400
        assert c.post("/api/jobs", json=wan()).status_code == 400


def test_job_id_cannot_leave_folder(make_wan):
    with pytest.raises(Exception, match="không hợp lệ"):
        make_wan().get_status("wan-../../x")


def test_wan_never_counts_against_budget(wan_client):
    with wan_client() as c:
        c.put("/api/settings", json={"daily_limit_usd": 0, "monthly_limit_usd": 0, "limit_applies_to_demo": True})
        assert c.post("/api/jobs", json=wan()).status_code == 201
        assert c.post("/api/jobs", json=body(provider="mock")).status_code == 409


def test_wan_flow_attempts_no_outbound_call(wan_client):
    before = len(netguard.blocked)
    with wan_client() as c:
        wait_done(c, c.post("/api/jobs", json=wan()).json()["id"])
    assert len(netguard.blocked) == before


def test_phase02_database_is_upgraded_with_backup(paths):
    paths.ensure()
    db = Database(paths.db)
    db.insert_job({"id": "a" * 32, "request_id": "old-job-1", "provider": "mock", "is_demo": True,
                   "mode": "text_to_video", "prompt": "cũ", "ratio": "16:9", "duration": 5, "images": [], "options": {},
                   "status": "completed", "progress": 100, "est_cost_usd": 0.4, "created_at": 1.0})
    con = sqlite3.connect(paths.db)
    con.executescript("ALTER TABLE jobs DROP COLUMN stage; ALTER TABLE jobs DROP COLUMN metadata; PRAGMA user_version=1;")
    con.close()
    job = Database(paths.db).get_job("a" * 32)
    assert job["prompt"] == "cũ" and job["metadata"] == {}
    con = sqlite3.connect(paths.db.with_name("studio.phase02.bak.db"))
    assert con.execute("PRAGMA user_version").fetchone()[0] == 1
    assert con.execute("SELECT prompt FROM jobs").fetchone()[0] == "cũ"
    con.close()
    Database(paths.db)  # mở lần nữa không nâng cấp lại


def test_unsupported_is_a_clear_error(make_wan):
    with pytest.raises(Unsupported):
        make_wan().create(VideoRequest("text_to_video", "x", "16:9", 15))


def test_worker_waiting_for_jobs_does_not_block_stdin():
    """Lỗi thật đã gặp: worker treo khi nạp DLL của numpy, vì luồng nhận việc đang giữ stdin."""
    code = f"""
import ctypes, sys, time
sys.argv = ["worker"]
sys.path.insert(0, {str(WORKER.parent)!r})
import worker
paths = worker.job_paths()
first = next(paths)
time.sleep(0.3)
kernel = ctypes.windll.kernel32
kernel.GetStdHandle.restype = ctypes.c_void_p
kernel.PeekNamedPipe(ctypes.c_void_p(kernel.GetStdHandle(-10)), None, 0, None, None, None)  # treo nếu stdin đang bị giữ
print(first, flush=True)
print(next(paths), flush=True)
"""
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
    try:
        p.stdin.write("một\n")
        p.stdin.flush()
        lines = queue.Queue()
        threading.Thread(target=lambda: [lines.put(line.strip()) for line in p.stdout], daemon=True).start()
        assert lines.get(timeout=15) == "một"
        p.stdin.write("hai\n")
        p.stdin.flush()
        assert lines.get(timeout=15) == "hai"
    finally:
        p.kill()

"""Hàng đợi, Provider Manager và ngân sách (Phase 04)."""
import sqlite3
import time

import pytest
from conftest import PNG, body, wait_done
from test_wan import make_wan, wan, wan_client  # noqa: F401 - fixture

from app import config
from app.db import Database
from app.providers.base import ProviderInfo, ProviderStatus, VideoProvider
from app.providers.mock import MockProvider
from app.providers.registry import build_providers
from app.service import Studio


def batch(c, *jobs):
    return c.post("/api/jobs/batch", json={"jobs": list(jobs)})


def states(c, jobs):
    return [c.get(f"/api/jobs/{j['id']}").json()["status"] for j in jobs]


# --- Thêm nhiều tác vụ --------------------------------------------------------------

def test_many_prompts_run_in_order_one_at_a_time(wan_client):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, *[wan(prompt=f"cảnh {i}") for i in range(5)]).json()
        assert c.get("/api/queue").json()["pending"][-1] == jobs[-1]["id"]
        while "completed" not in (now := states(c, jobs)) or "waiting" in now or "processing" in now:
            assert now.count("processing") <= 1
            assert now == sorted(now, key=["completed", "processing", "waiting"].index)
            time.sleep(0.03)
        done = [c.get(f"/api/jobs/{j['id']}").json() for j in jobs]
        # Cùng một tiến trình làm cả năm video, không khởi động lại từ đầu.
        assert [j["metadata"]["worker_job"] for j in done] == [1, 2, 3, 4, 5]
        assert len({j["metadata"]["seed"] for j in done}) == 5


def test_many_images(wan_client):  # noqa: F811
    with wan_client() as c:
        names = [c.post("/api/uploads", content=PNG).json()["name"] for _ in range(3)]
        jobs = batch(c, *[wan(mode="image_to_video", images=[n]) for n in names]).json()
        assert [wait_done(c, j["id"])[0]["images"] for j in jobs] == [[n] for n in names]


def test_batch_is_all_or_nothing(client):
    good = body()
    assert batch(client, good, body(prompt=" ")).status_code == 422
    assert batch(client, good, body(provider="wan", duration=15)).status_code == 422
    assert batch(client, *[body() for _ in range(config.MAX_BATCH + 1)]).status_code == 422
    assert batch(client, good, good).status_code == 400
    assert client.get("/api/stats").json()["all"]["total"] == 0
    first = batch(client, good, body(request_id="second-one")).json()
    again = batch(client, good, body(request_id="second-one")).json()
    assert [j["id"] for j in first] == [j["id"] for j in again]


def test_batch_budget_counts_the_whole_batch(client):
    client.put("/api/settings", json={"daily_limit_usd": 1.0, "limit_applies_to_demo": True})
    assert batch(client, body(), body(), body()).status_code == 409  # 3 x 0,40
    assert client.get("/api/stats").json()["all"]["total"] == 0
    assert batch(client, body(), body()).status_code == 201


# --- Tạm dừng, huỷ -------------------------------------------------------------------

def test_pause_keeps_running_job_and_holds_the_rest(make_client, paths):
    slow = {**build_providers(paths), "mock": MockProvider(1.0)}
    slow["mock"].info = ProviderInfo("mock", "Demo", "", False, 0, is_demo=True, max_parallel=1)
    with make_client(providers=slow) as c:
        jobs = batch(c, body(), body()).json()
        while states(c, jobs)[0] == "waiting":
            time.sleep(0.02)
        assert c.post("/api/queue/pause").json()["paused"] is True
        assert wait_done(c, jobs[0]["id"])[0]["status"] == "completed"
        time.sleep(0.6)
        assert states(c, jobs)[1] == "waiting"
    with make_client(providers=slow) as c:  # mở lại Studio vẫn đang tạm dừng, không mất tác vụ
        time.sleep(0.5)
        q = c.get("/api/queue").json()
        assert q["paused"] is True and q["pending"] == [jobs[1]["id"]]
        c.post("/api/queue/resume")
        assert wait_done(c, jobs[1]["id"])[0]["status"] == "completed"


def test_cancel_pending_leaves_running_job(wan_client):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, wan(prompt="hang"), wan(), wan()).json()
        while not c.get("/api/queue").json()["running"]:
            time.sleep(0.02)
        assert c.post("/api/queue/cancel-pending").json()["cancelled"] == 2
        assert states(c, jobs)[1:] == ["cancelled", "cancelled"]
        assert c.get("/api/queue").json()["running"] == [jobs[0]["id"]]
        stats = c.get("/api/stats").json()["all"]
        assert stats["cancelled"] == 2 and stats["failed"] == 0


def test_cancel_running_then_next_starts_in_new_worker(wan_client):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, wan(prompt="hang"), wan()).json()
        while not c.get(f"/api/jobs/{jobs[0]['id']}").json()["stage"]:
            time.sleep(0.02)
        assert c.post(f"/api/jobs/{jobs[0]['id']}/cancel").json()["status"] == "cancelled"
        done, _ = wait_done(c, jobs[1]["id"])
        assert done["status"] == "completed" and done["metadata"]["worker_job"] == 1


# --- Lỗi không kéo theo cả hàng đợi -----------------------------------------------------

@pytest.mark.parametrize("prompt", ["oom", "crash"])
def test_failed_job_does_not_stop_the_queue(wan_client, prompt):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, wan(prompt=prompt), wan()).json()
        assert wait_done(c, jobs[0]["id"])[0]["status"] == "failed"
        assert wait_done(c, jobs[1]["id"])[0]["status"] == "completed"


def test_low_vram_holds_the_queue_instead_of_burning_it(wan_client):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, wan(prompt="low_vram"), wan(), wan()).json()
        assert wait_done(c, jobs[0]["id"])[0]["status"] == "failed"
        time.sleep(0.6)
        q = c.get("/api/queue").json()
        assert q["paused"] is True and "tự tạm dừng" in q["note"] and len(q["pending"]) == 2
        q = c.post("/api/queue/resume").json()
        assert q["note"] == ""
        assert all(wait_done(c, j["id"])[0]["status"] == "completed" for j in jobs[1:])


def test_restart_never_reports_unfinished_video_as_done(wan_client, paths):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, wan(prompt="hang"), wan()).json()
        while not c.get(f"/api/jobs/{jobs[0]['id']}").json()["stage"]:
            time.sleep(0.02)
    (paths.videos / "leftover.part").write_bytes(b"half")
    with wan_client() as c:
        first, _ = wait_done(c, jobs[0]["id"])
        assert first["status"] == "failed" and first["video_url"] is None and "Studio bị tắt" in first["error"]
        assert wait_done(c, jobs[1]["id"])[0]["status"] == "completed"  # tác vụ đang chờ vẫn được làm
    assert [f.name for f in paths.videos.iterdir()] == [f"{jobs[1]['id']}.mp4"]


# --- VRAM ----------------------------------------------------------------------------------

def test_vram_before_during_after(wan_client):  # noqa: F811
    with wan_client() as c:
        job = c.post("/api/jobs", json=wan(prompt="hang")).json()
        while "vram" not in (m := c.get(f"/api/jobs/{job['id']}").json()["metadata"]):
            time.sleep(0.02)
        assert m["vram"]["before"]["allocated"] == 0 and m["vram"]["now"]["allocated"] == 5.0
        c.post(f"/api/jobs/{job['id']}/cancel")
        done, _ = wait_done(c, c.post("/api/jobs", json=wan()).json()["id"])
        v = done["metadata"]["vram"]
        assert v["peak"]["allocated"] < v["peak"]["reserved"] and v["after"]["allocated"] == 0
        assert "available" in c.get("/api/gpu").json()


# --- Provider Manager ------------------------------------------------------------------------

class PaidProvider(VideoProvider):
    """API trả tiền giả, không gọi mạng, chỉ để thử các cổng."""
    info = ProviderInfo("paid", "Paid", "", is_real_api=True, usd_per_second=0.08)
    created = 0

    def create(self, request):
        type(self).created += 1
        return "paid-1"

    def get_status(self, provider_job_id):
        return ProviderStatus("completed")

    def download(self, provider_job_id, request, target):
        target.write_bytes(b"paid video")


class Keys:
    def has(self, provider_id):
        return provider_id == "paid"


@pytest.fixture
def paid(paths, monkeypatch):
    PaidProvider.created = 0
    studio = Studio(paths, {**build_providers(paths), "paid": PaidProvider()}, credentials=Keys())
    monkeypatch.setattr(config, "REAL_API_LOCKED", False)  # chỉ trong bài test này
    return studio


def order(studio, n=1, **over):
    return studio.create_jobs([{
        "request_id": f"paid-{n}-{time.time_ns()}", "mode": "text_to_video", "prompt": "x", "ratio": "16:9", "duration": 5,
        "images": [], "options": {}, "provider_id": "paid", **over} for _ in range(1)])[0]


def test_paid_provider_needs_every_gate(paid, monkeypatch):
    with pytest.raises(Exception, match="Bạn chưa bật"):
        order(paid, confirmed_cost_usd=1)
    paid.manager.set_cloud_enabled("paid", True)
    with pytest.raises(Exception, match="xác nhận"):
        order(paid)
    with pytest.raises(Exception, match="xác nhận"):
        order(paid, confirmed_cost_usd=0.39)
    paid.db.save_settings({"per_job_limit_usd": 0.3})
    with pytest.raises(Exception, match="giới hạn mỗi video"):
        order(paid, confirmed_cost_usd=0.4)
    paid.db.save_settings({"per_job_limit_usd": 1, "daily_limit_usd": 0.7})
    job = order(paid, confirmed_cost_usd=0.4)
    with pytest.raises(Exception, match="giới hạn ngày"):
        order(paid, confirmed_cost_usd=0.4)
    assert PaidProvider.created == 0
    monkeypatch.setattr(config, "REAL_API_LOCKED", True)
    paid.tick()  # khoá lại sau khi đã xếp hàng: vẫn không được gửi
    assert paid.db.get_job(job["id"])["status"] == "failed" and PaidProvider.created == 0


def test_paid_cost_is_recorded_per_job_and_kept_when_disabled_midway(paid):
    paid.manager.set_cloud_enabled("paid", True)
    job = order(paid, confirmed_cost_usd=0.4)
    paid.tick()
    paid.manager.set_cloud_enabled("paid", False)
    paid.tick()
    job = paid.db.get_job(job["id"])
    assert (job["status"], job["charged_cost_usd"], job["confirmed_cost_usd"]) == ("completed", 0.4, 0.4)
    assert next(p for p in paid.db.by_provider() if p["provider"] == "paid")["charged_usd"] == 0.4


def test_cancelled_before_sending_costs_nothing(paid):
    paid.manager.set_cloud_enabled("paid", True)
    paid.pause()
    job = order(paid, confirmed_cost_usd=0.4)
    assert paid.db.committed_usd(0, []) == 0.4
    paid.cancel_job(job["id"])
    assert paid.db.committed_usd(0, []) == 0 and PaidProvider.created == 0


def test_cloud_cannot_be_enabled_through_the_api(client):
    for pid in ("meta", "fal", "openrouter"):
        r = client.post(f"/api/providers/{pid}/enabled", json={"enabled": True})
        assert r.status_code == 423
    assert client.post("/api/providers/wan/enabled", json={"enabled": True}).status_code == 400
    info = {p["id"]: p for p in client.get("/api/config").json()["providers"]}
    assert (info["mock"]["kind"], info["wan"]["kind"], info["meta"]["kind"]) == ("demo", "local", "cloud")
    assert len(info["meta"]["blockers"]) == 4
    assert client.get("/api/settings").json()["enabled_cloud"] == []


def test_poll_interval_is_respected(paid):
    calls = []

    class Slow(PaidProvider):
        info = ProviderInfo("paid", "Paid", "", is_real_api=True, usd_per_second=0.08, poll_seconds=30)

        def get_status(self, provider_job_id):
            calls.append(1)
            return ProviderStatus("processing", 0)
    paid.providers["paid"] = Slow()
    paid.manager.set_cloud_enabled("paid", True)
    order(paid, confirmed_cost_usd=0.4)
    for _ in range(5):
        paid.tick()
    assert len(calls) == 1


# --- Nâng cấp dữ liệu ---------------------------------------------------------------------------

def test_phase03_database_is_upgraded_with_backup(paths):
    paths.ensure()
    con = sqlite3.connect(paths.db)
    con.executescript("""
        CREATE TABLE jobs (id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE, provider TEXT NOT NULL,
          is_demo INTEGER NOT NULL, mode TEXT NOT NULL, prompt TEXT NOT NULL, ratio TEXT NOT NULL, duration INTEGER NOT NULL,
          images TEXT NOT NULL DEFAULT '[]', options TEXT NOT NULL DEFAULT '{}',
          status TEXT NOT NULL CHECK (status IN ('waiting','processing','completed','failed')), progress INTEGER, error TEXT,
          video_path TEXT, est_cost_usd REAL NOT NULL, charged_cost_usd REAL NOT NULL DEFAULT 0, provider_job_id TEXT,
          submitted_at REAL, created_at REAL NOT NULL, finished_at REAL, stage TEXT, metadata TEXT NOT NULL DEFAULT '{}');
        CREATE INDEX jobs_created ON jobs (created_at DESC);
        CREATE INDEX jobs_status ON jobs (status);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO settings VALUES ('daily_limit_usd', '2.5');
        INSERT INTO jobs (id, request_id, provider, is_demo, mode, prompt, ratio, duration, status, error, est_cost_usd, created_at, metadata)
          VALUES ('a', 'r1', 'wan', 0, 'text_to_video', 'xong', '16:9', 3, 'completed', NULL, 0.24, 1, '{"model": "Wan"}'),
                 ('b', 'r2', 'wan', 0, 'text_to_video', 'huỷ', '16:9', 3, 'failed', 'Bạn đã huỷ tác vụ này.', 0.24, 2, '{}'),
                 ('c', 'r3', 'wan', 0, 'text_to_video', 'lỗi', '16:9', 3, 'failed', 'Hết VRAM', 0.24, 3, '{}');
        PRAGMA user_version=2;""")
    con.close()
    db = Database(paths.db)
    assert [(j["id"], j["status"]) for j in db.list_jobs()] == [("c", "failed"), ("b", "cancelled"), ("a", "completed")]
    assert db.get_job("a")["metadata"] == {"model": "Wan"} and db.settings()["daily_limit_usd"] == 2.5
    con = sqlite3.connect(paths.db.with_name("studio.phase03.bak.db"))
    assert con.execute("SELECT COUNT(*) FROM jobs WHERE status = 'failed'").fetchone()[0] == 2
    con.close()
    Database(paths.db)


def test_waiting_prompts_are_read_ahead(make_wan, paths):  # noqa: F811
    provider = make_wan()
    provider.upcoming(["cảnh hai", "cảnh ba"])
    studio = Studio(paths, {**build_providers(paths), "wan": provider})
    items = [{"request_id": f"ahead-{n}", "mode": "text_to_video", "prompt": p, "ratio": "16:9", "duration": 3, "images": [],
              "options": {}, "provider_id": "wan"} for n, p in enumerate(["hang", "sau 1", "sau 2"])]
    jobs = studio.create_jobs(items)
    studio.tick()
    assert provider.next_prompts == ["sau 1", "sau 2"]
    studio.cancel_job(jobs[0]["id"])

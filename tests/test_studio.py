import ast
import asyncio
import socket
import sqlite3
import time

import httpx
import pytest
from conftest import PNG, ROOT, body, wait_done

from app import netguard
from app.config import DURATIONS, RATIOS, SAMPLES_DIR
from app.db import Database
from app.providers.base import ProviderInfo, ProviderLocked, ProviderStatus, VideoProvider, VideoRequest
from app.providers.registry import build_providers, usable
from app.service import Studio


# --- Khởi động ---------------------------------------------------------------

def test_starts_and_serves_ui(client):
    assert client.get("/api/health").json() == {"app": "muse-ai-personal-studio", "phase": "06", "real_api_locked": True}
    page = client.get("/")
    assert page.status_code == 200 and "Muse AI" in page.text
    for f in ("app.js", "styles.css", "icon.svg"):
        assert client.get(f"/{f}").status_code == 200


# --- Tác vụ Demo --------------------------------------------------------------

def test_demo_job_goes_through_states_and_costs_nothing(make_client):
    with make_client(1.5) as c:
        r = c.post("/api/jobs", json=body())
        assert r.status_code == 201
        job, seen = wait_done(c, r.json()["id"])
    states = [s for s, _ in seen]
    assert states[0] == "waiting" and "processing" in states and states[-1] == "completed"
    progress = [p for _, p in seen]
    assert progress == sorted(progress) and progress[-1] == 100 and len(set(progress)) >= 3
    assert job["is_demo"] is True and job["charged_cost_usd"] == 0 and job["est_cost_usd"] == 0.40


def test_demo_failure(client):
    job, _ = wait_done(client, client.post("/api/jobs", json=body(mock_outcome="fail")).json()["id"])
    assert job["status"] == "failed" and "mô phỏng" in job["error"]
    assert job["video_url"] is None
    assert client.get(f"/media/videos/{job['id']}").status_code == 404


@pytest.mark.parametrize("ratio", RATIOS)
@pytest.mark.parametrize("duration", DURATIONS)
def test_every_sample_exists(ratio, duration):
    data = (SAMPLES_DIR / f"sample_{ratio.replace(':', 'x')}_{duration}s.mp4").read_bytes()
    assert data[4:8] == b"ftyp"
    assert data.index(b"moov") < data.index(b"mdat")  # phát được khi chưa tải hết


def test_video_is_playable_and_seekable(client, paths):
    job, _ = wait_done(client, client.post("/api/jobs", json=body(ratio="9:16", duration=8)).json()["id"])
    full = client.get(job["video_url"])
    assert full.headers["content-type"] == "video/mp4"
    assert full.content == (SAMPLES_DIR / "sample_9x16_8s.mp4").read_bytes()
    part = client.get(job["video_url"], headers={"Range": "bytes=100-199"})
    assert part.status_code == 206 and part.content == full.content[100:200]
    assert "attachment" in client.get(job["video_url"] + "?download=true").headers["content-disposition"]
    assert (paths.storage / job["video_path"]).is_file()


def test_parallel_limit(make_client):
    with make_client(1.0) as c:
        ids = [c.post("/api/jobs", json=body()).json()["id"] for _ in range(4)]
        time.sleep(0.6)
        assert len(c.get("/api/jobs?status=processing").json()) == 2
        assert all(wait_done(c, i)[0]["status"] == "completed" for i in ids)


def test_same_request_id_creates_one_job(client):
    b = body()
    assert client.post("/api/jobs", json=b).json()["id"] == client.post("/api/jobs", json=b).json()["id"]
    assert client.get("/api/stats").json()["all"]["total"] == 1


# --- Ảnh -----------------------------------------------------------------------

def test_image_to_video(client):
    up = client.post("/api/uploads", content=PNG)
    assert up.status_code == 201
    assert client.get(up.json()["url"]).content == PNG
    r = client.post("/api/jobs", json=body(mode="image_to_video", images=[up.json()["name"]]))
    assert wait_done(client, r.json()["id"])[0]["images"] == [up.json()["name"]]


def test_bad_uploads(client):
    assert client.post("/api/uploads", content=b"<svg onload=alert(1)>").status_code == 415
    assert client.post("/api/uploads", content=PNG + b"\0" * (10 * 1024 * 1024)).status_code == 413


@pytest.mark.parametrize("over", [
    {"prompt": "   "}, {"prompt": "a" * 10001}, {"ratio": "21:9"}, {"duration": 7}, {"mode": "image_to_video"},
    {"images": ["../../studio.db"], "mode": "image_to_video"}, {"images": ["a" * 32 + ".png"], "mode": "image_to_video"},
    {"mock_outcome": "x"}, {"request_id": "x"}, {"api_key": "abc"},
])
def test_invalid_requests(client, over):
    assert client.post("/api/jobs", json=body(**over)).status_code == 422
    assert client.get("/api/stats").json()["all"]["total"] == 0


# --- Lưu trữ -------------------------------------------------------------------

def test_data_survives_restart(make_client, paths):
    with make_client() as c:
        job, _ = wait_done(c, c.post("/api/jobs", json=body(prompt="Giữ lại <b>tôi</b>", ratio="4:3", duration=10)).json()["id"])
        c.put("/api/settings", json={"daily_limit_usd": 2.5})
    with make_client() as c:
        assert c.get("/api/jobs").json() == [job]
        assert c.get(job["video_url"]).status_code == 200
        assert c.get("/api/settings").json()["daily_limit_usd"] == 2.5
    con = sqlite3.connect(paths.db)
    row = con.execute("SELECT prompt, duration, ratio, status, video_path, est_cost_usd FROM jobs").fetchone()
    con.close()
    assert row == ("Giữ lại <b>tôi</b>", 10, "4:3", "completed", f"videos/{job['id']}.mp4", 0.8)


def test_running_job_resumes_after_restart(make_client):
    with make_client(1.5) as c:
        job_id = c.post("/api/jobs", json=body()).json()["id"]
        time.sleep(0.6)
        assert c.get(f"/api/jobs/{job_id}").json()["status"] == "processing"
    with make_client(1.5) as c:
        assert wait_done(c, job_id)[0]["status"] == "completed"
        assert c.get("/api/stats").json()["all"]["total"] == 1


def test_interrupted_submit_is_not_resent(make_client, paths):
    paths.ensure()
    db = Database(paths.db)
    db.insert_job({"id": "f" * 32, "request_id": "crashed-1", "provider": "mock", "is_demo": True, "mode": "text_to_video",
                   "prompt": "x", "ratio": "16:9", "duration": 5, "images": [], "options": {}, "status": "waiting",
                   "progress": 0, "est_cost_usd": 0.4, "created_at": time.time(), "submitted_at": time.time()})
    with make_client() as c:
        job = c.get(f"/api/jobs/{'f' * 32}").json()
    assert job["status"] == "failed" and "không tự gửi lại" in job["error"]


# --- Chi phí --------------------------------------------------------------------

def test_budget_only_blocks_demo_when_asked(client):
    client.put("/api/settings", json={"daily_limit_usd": 0.5})
    assert client.post("/api/jobs", json=body()).status_code == 201
    assert client.post("/api/jobs", json=body()).status_code == 201
    client.put("/api/settings", json={"limit_applies_to_demo": True})
    r = client.post("/api/jobs", json=body())
    assert r.status_code == 409 and "giới hạn ngày" in r.json()["detail"]
    client.put("/api/settings", json={"daily_limit_usd": 100, "monthly_limit_usd": 1.0})
    assert "giới hạn tháng" in client.post("/api/jobs", json=body()).json()["detail"]
    client.put("/api/settings", json={"monthly_limit_usd": 1.2})
    assert client.post("/api/jobs", json=body()).status_code == 201  # vừa đúng giới hạn


@pytest.mark.parametrize("change", [{"daily_limit_usd": -1}, {"usd_vnd": 0}, {"reference_provider": "mock"}, {"api_key": "x"}])
def test_bad_settings(client, change):
    assert client.put("/api/settings", json=change).status_code == 422


def test_estimates_match_phase01(client):
    costs = {p["id"]: p["costs"] for p in client.get("/api/config").json()["providers"]}
    assert costs["mock"] == {"5": 0, "8": 0, "10": 0, "15": 0}
    assert costs["meta"] == costs["fal"] == {"5": 0.4, "8": 0.64, "10": 0.8, "15": 1.2}


# --- Khoá API thật ---------------------------------------------------------------

def test_real_api_cannot_be_enabled(client):
    assert client.post("/api/real-api", json={"enabled": True}).status_code == 423
    for pid in ("meta", "fal", "openrouter"):
        assert client.put("/api/settings", json={"provider": pid}).status_code == 423
    s = client.get("/api/settings").json()
    assert s["provider"] == "mock" and s["real_api_enabled"] is False


def test_lock_holds_even_if_database_is_edited(client, paths):
    Database(paths.db).save_settings({"provider": "meta"})
    assert client.post("/api/jobs", json=body()).status_code == 423
    assert client.get("/api/stats").json()["all"]["total"] == 0


def test_locked_providers_refuse_directly(paths):
    request = VideoRequest("text_to_video", "x", "16:9", 5)
    for pid, p in build_providers(paths).items():
        if pid in ("mock", "wan"):
            continue
        with pytest.raises(ProviderLocked):
            usable(build_providers(paths), pid)
        with pytest.raises(ProviderLocked):
            p.create(request)


def test_backend_has_no_http_client():
    banned = {"httpx", "requests", "aiohttp", "http.client", "urllib.request"}
    files = [*(ROOT / "backend" / "app").rglob("*.py"), *(ROOT / "backend" / "wan_worker").glob("*.py"),
             *(ROOT / "backend" / "media_worker").glob("*.py")]
    # Phase 06: đúng một file được phép gọi ra ngoài.
    only = ROOT / "backend" / "app" / "providers" / "argolink_client.py"
    assert only in files
    for f in files:
        if f == only:
            continue
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not banned & set(names), f"{f.name} import {names}"


def test_frontend_loads_nothing_external(client):
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]
    for f in (ROOT / "frontend").iterdir():
        text = f.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        assert "http://" not in text and "https://" not in text, f.name


def test_outbound_connections_are_blocked(client):
    with pytest.raises(netguard.OutboundBlocked):
        socket.create_connection(("1.1.1.1", 443), 1)
    with pytest.raises(netguard.OutboundBlocked):
        socket.getaddrinfo("api.meta.ai", 443)
    with pytest.raises(netguard.OutboundBlocked):
        asyncio.run(asyncio.open_connection("1.1.1.1", 443))
    with pytest.raises(netguard.OutboundBlocked):
        httpx.get("https://api.meta.ai/v1/videos", trust_env=False)


def test_full_demo_flow_attempts_no_outbound_call(client):
    before = len(netguard.blocked)
    for outcome in ("success", "fail"):
        wait_done(client, client.post("/api/jobs", json=body(mock_outcome=outcome)).json()["id"])
    client.post("/api/real-api", json={"enabled": True})
    assert len(netguard.blocked) == before


def test_other_websites_cannot_control_studio(client):
    assert client.post("/api/jobs", json=body(), headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/jobs", json=body(), headers={"Origin": "null"}).status_code == 403
    assert client.get("/api/jobs", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/jobs", json=body(), headers={"Origin": "http://127.0.0.1"}).status_code == 201


# --- Giao diện Provider ------------------------------------------------------------

class FakeProvider(VideoProvider):
    """Nhà cung cấp mới, để chứng minh thêm được mà không sửa phần còn lại."""
    info = ProviderInfo("fake", "Fake", "", is_real_api=False, usd_per_second=0)

    def create(self, request):
        if request.prompt == "crash":
            raise RuntimeError("bug")
        return "fake-1"

    def get_status(self, provider_job_id):
        return ProviderStatus("completed")

    def download(self, provider_job_id, request, target):
        target.write_bytes(b"video")


def test_new_provider_plugs_in(make_client, paths):
    providers = {**build_providers(paths), "fake": FakeProvider()}
    with make_client(providers=providers) as c:
        assert c.put("/api/settings", json={"provider": "fake"}).status_code == 200
        crash = c.post("/api/jobs", json=body(prompt="crash")).json()["id"]
        good = c.post("/api/jobs", json=body()).json()["id"]
        assert wait_done(c, crash)[0]["status"] == "failed"  # lỗi một tác vụ không làm dừng tác vụ khác
        job = wait_done(c, good)[0]
        assert c.get(job["video_url"]).content == b"video"


def test_real_provider_job_never_polled_while_locked(paths):
    studio = Studio(paths, build_providers(paths))
    studio.db.insert_job({"id": "e" * 32, "request_id": "legacy-01", "provider": "meta", "is_demo": False,
                          "mode": "text_to_video", "prompt": "x", "ratio": "16:9", "duration": 5, "images": [],
                          "options": {}, "status": "processing", "progress": 0, "est_cost_usd": 0.4,
                          "created_at": time.time(), "submitted_at": time.time(), "provider_job_id": "video_1"})
    studio.tick()
    assert studio.db.get_job("e" * 32)["status"] == "failed"

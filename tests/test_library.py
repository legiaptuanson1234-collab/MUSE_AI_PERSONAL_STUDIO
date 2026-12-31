"""Thư viện, prompt, tổng quan, cài đặt và sửa tác vụ (Phase 05)."""
import sqlite3
import time
import uuid

import pytest
from conftest import PNG, body, wait_done
from test_queue import batch
from test_wan import make_wan, wan, wan_client  # noqa: F401 - fixture

from app.db import Database, fold
from app.providers.base import VideoProvider


def make(c, **over):
    return wait_done(c, c.post("/api/jobs", json=body(**over)).json()["id"])[0]


def find(c, **params):
    r = c.get("/api/library", params=params).json()
    assert r["total"] >= len(r["items"])
    return [j["prompt"] for j in r["items"]]


# --- Tìm và lọc --------------------------------------------------------------------

def test_search_filter_sort_and_pages(client):
    a = make(client, prompt="Đêm mưa ở Hà Nội")
    make(client, prompt="Bình minh trên biển", mock_outcome="fail")
    name = client.post("/api/uploads", content=PNG).json()["name"]
    make(client, prompt="Mưa rừng", mode="image_to_video", images=[name])
    assert find(client) == ["Mưa rừng", "Bình minh trên biển", "Đêm mưa ở Hà Nội"]
    assert find(client, sort="oldest")[0] == "Đêm mưa ở Hà Nội"
    assert find(client, q="MUA") == ["Mưa rừng", "Đêm mưa ở Hà Nội"]
    assert find(client, q="noi dem") == ["Đêm mưa ở Hà Nội"]
    assert find(client, q="100%") == []
    assert find(client, status="failed") == ["Bình minh trên biển"]
    assert find(client, mode="image_to_video") == ["Mưa rừng"]
    assert find(client, provider="wan") == []
    assert find(client, since=time.time() + 5) == [] and len(find(client, until=time.time() + 5)) == 3
    page = client.get("/api/library", params={"limit": 1, "offset": 2}).json()
    assert page["total"] == 3 and page["items"][0]["id"] == a["id"]
    assert fold("ĐẸP Ngày") == "dep ngay"


# --- Xoá, khôi phục -------------------------------------------------------------------

def test_delete_restore_purge(client, paths):
    job = make(client)
    video = paths.videos / f"{job['id']}.mp4"
    data = video.read_bytes()
    ids = {"ids": [job["id"]]}
    assert client.post("/api/library/purge", json=ids).json()["done"] == []  # chưa vào thùng rác thì không xoá hẳn
    assert client.post("/api/library/delete", json=ids).json()["done"] == [job["id"]]
    assert not video.exists() and (paths.trash / video.name).read_bytes() == data
    assert find(client) == [] and client.get("/api/jobs").json() == []
    assert client.get(f"/media/videos/{job['id']}").status_code == 404
    assert client.get("/api/library", params={"deleted": True}).json()["total"] == 1
    assert client.post("/api/library/restore", json=ids).json()["done"] == [job["id"]]
    assert client.get(job["video_url"]).content == data
    client.post("/api/library/delete", json=ids)
    assert client.post("/api/library/purge", json=ids).json()["done"] == [job["id"]]
    assert not any(paths.trash.iterdir()) and not any(paths.videos.iterdir())
    assert client.post("/api/library/restore", json=ids).json()["done"] == []
    assert client.get("/api/overview").json()["all"]["total"] == 1  # chi phí và thống kê vẫn giữ


def test_unfinished_job_and_shared_image_are_not_deleted(wan_client, paths):  # noqa: F811
    with wan_client() as c:
        name = c.post("/api/uploads", content=PNG).json()["name"]
        done, _ = wait_done(c, c.post("/api/jobs", json=wan(mode="image_to_video", images=[name])).json()["id"])
        running = c.post("/api/jobs", json=wan(prompt="hang", mode="image_to_video", images=[name])).json()
        r = c.post("/api/library/delete", json={"ids": [done["id"], running["id"], "0" * 32]}).json()
        assert r["done"] == [done["id"]] and [s["id"] for s in r["skipped"]] == [running["id"], "0" * 32]
        assert (paths.uploads / name).is_file()  # tác vụ khác còn dùng ảnh này
        assert c.post("/api/library/delete", json={"ids": ["../../studio"]}).status_code == 422


def test_file_in_use_is_kept(client, paths):
    job = make(client)
    with open(paths.videos / f"{job['id']}.mp4", "rb"):
        r = client.post("/api/library/delete", json={"ids": [job["id"]]}).json()
    assert r["done"] == [] and "đang" in r["skipped"][0]["reason"]
    assert client.get(job["video_url"]).status_code == 200


def test_old_trash_is_emptied_only_when_asked(make_client, paths):
    with make_client() as c:
        old, new = make(c), make(c)
        c.post("/api/library/delete", json={"ids": [old["id"], new["id"]]})
        Database(paths.db).update_job(old["id"], deleted_at=time.time() - 8 * 86400)
    with make_client() as c:
        assert len(list(paths.trash.iterdir())) == 2
        c.put("/api/settings", json={"trash_days": 7})
    with make_client():
        assert [f.stem for f in paths.trash.iterdir()] == [new["id"]]


# --- Sửa và chạy lại --------------------------------------------------------------------

def test_edit_waiting_job_keeps_its_place(wan_client):  # noqa: F811
    with wan_client() as c:
        jobs = batch(c, wan(prompt="hang"), wan(prompt="hai"), wan(prompt="ba")).json()
        while not c.get("/api/queue").json()["running"]:
            time.sleep(0.02)
        r = c.put(f"/api/jobs/{jobs[1]['id']}", json=wan(prompt="hai đã sửa", duration=3, ratio="9:16", seed=7))
        assert r.status_code == 200 and r.json()["options"]["seed"] == 7
        assert c.get("/api/queue").json()["pending"] == [jobs[1]["id"], jobs[2]["id"]]
        assert c.put(f"/api/jobs/{jobs[1]['id']}", json=wan(duration=15)).status_code == 422
        assert c.put(f"/api/jobs/{jobs[0]['id']}", json=wan()).status_code == 400  # đang chạy
        c.post(f"/api/jobs/{jobs[0]['id']}/cancel")
        done, _ = wait_done(c, jobs[1]["id"])
        assert (done["prompt"], done["metadata"]["seed"], done["metadata"]["height"]) == ("hai đã sửa", 7, 1024)
        assert c.put(f"/api/jobs/{jobs[1]['id']}", json=wan()).status_code == 400  # đã xong


def test_retry_makes_a_new_job(wan_client, paths):  # noqa: F811
    with wan_client() as c:
        name = c.post("/api/uploads", content=PNG).json()["name"]
        bad, _ = wait_done(c, c.post("/api/jobs", json=wan(prompt="oom", mode="image_to_video", images=[name], seed=3)).json()["id"])
        r = c.post(f"/api/jobs/{bad['id']}/retry", json={"request_id": str(uuid.uuid4())})
        assert r.status_code == 201 and r.json()["id"] != bad["id"] and r.json()["options"] == bad["options"]
        wait_done(c, r.json()["id"])
        assert c.get(f"/api/jobs/{bad['id']}").json() == bad
        (paths.uploads / name).unlink()
        assert c.post(f"/api/jobs/{bad['id']}/retry", json={"request_id": str(uuid.uuid4())}).status_code == 400
        good, _ = wait_done(c, c.post("/api/jobs", json=wan()).json()["id"])
        assert c.post(f"/api/jobs/{good['id']}/retry", json={"request_id": str(uuid.uuid4())}).status_code == 400


# --- Khả năng của từng provider ------------------------------------------------------------

def test_only_supported_options_are_accepted(wan_client):  # noqa: F811
    with wan_client() as c:
        info = {p["id"]: p for p in c.get("/api/config").json()["providers"]}
        assert info["wan"]["capabilities"]["seed"] and not info["mock"]["capabilities"]["seed"]
        assert info["wan"]["capabilities"]["resolutions"]["16:9"] == [1024, 576] and not info["wan"]["capabilities"]["upscale"]
        assert c.post("/api/jobs", json=body(provider="mock", seed=1)).status_code == 422
        assert c.post("/api/jobs", json=body(provider="mock", negative_prompt="x")).status_code == 422
        assert c.post("/api/jobs", json=wan(seed=-1)).status_code == 422
        assert c.post("/api/jobs", json=wan(seed=2 ** 32)).status_code == 422
        done, _ = wait_done(c, c.post("/api/jobs", json=wan(seed=0, negative_prompt=" con mèo ")).json()["id"])
        assert done["metadata"]["seed"] == 0
        assert done["metadata"]["negative_prompt"].startswith("blurry") and done["metadata"]["negative_prompt"].endswith(", con mèo")


def test_stage_is_reported_only_when_known(wan_client):  # noqa: F811
    with wan_client() as c:
        job = c.post("/api/jobs", json=wan(prompt="hang")).json()
        while not (now := c.get(f"/api/jobs/{job['id']}").json())["stage_key"]:
            time.sleep(0.02)
        assert now["stage_key"] == "loading"
        assert c.post(f"/api/jobs/{job['id']}/cancel").json()["stage_key"] is None


def test_cloud_is_never_shown_as_connected(client):
    cloud = [p for p in client.get("/api/config").json()["providers"] if p["kind"] == "cloud"]
    assert {p["id"] for p in cloud} == {"meta", "fal", "openrouter", "argolink", "apimax"}
    assert all(p["status"] == "not_configured" and p["balance_usd"] is None for p in cloud)
    argo = next(p for p in cloud if p["id"] == "argolink")
    assert argo["usd_per_second"] is None and argo["costs"]["5"] is None and argo["docs_url"] == ""
    assert client.put("/api/settings", json={"reference_provider": "argolink"}).status_code == 422
    assert client.post("/api/providers/argolink/enabled", json={"enabled": True}).status_code == 423
    assert VideoProvider.balance_usd(object()) is None


# --- Prompt -------------------------------------------------------------------------------

def test_prompt_library(make_client):
    item = {"title": " Biển ", "prompt": "sóng", "category": "nature", "tags": ["biển", "đêm"], "favorite": True}
    with make_client() as c:
        saved = c.post("/api/prompts", json=item).json()
        assert saved["title"] == "Biển"
        c.post("/api/prompts", json={"title": "B", "prompt": "b"})
        r = c.put(f"/api/prompts/{saved['id']}", json={**item, "title": "Biển đêm"}).json()
        assert r["title"] == "Biển đêm" and r["created_at"] == saved["created_at"]
        for bad in ({"title": "", "prompt": "x"}, {"title": "x", "prompt": " "}, {**item, "category": "khác"}):
            assert c.post("/api/prompts", json=bad).status_code == 422
        assert c.put("/api/prompts/nope", json=item).status_code == 404
    with make_client() as c:
        data = c.get("/api/prompts").json()
        assert [p["title"] for p in data["items"]] == ["Biển đêm", "B"] and data["items"][0]["tags"] == ["biển", "đêm"]
        assert {t["category"] for t in data["templates"]} == set(data["categories"]) and len(data["categories"]) == 8
        assert c.delete(f"/api/prompts/{saved['id']}").status_code == 200
        assert c.delete(f"/api/prompts/{saved['id']}").status_code == 404


def test_prompt_history_comes_from_real_jobs(client):
    assert client.get("/api/prompts/history").json() == []
    make(client, prompt="một")
    make(client, prompt="hai")
    make(client, prompt="một")
    assert [(h["prompt"], h["times"]) for h in client.get("/api/prompts/history").json()] == [("một", 2), ("hai", 1)]


# --- Tổng quan, hệ thống, cài đặt ------------------------------------------------------------

def test_overview_counts_real_jobs_only(wan_client):  # noqa: F811
    with wan_client() as c:
        empty = c.get("/api/overview").json()
        assert empty["all"]["total"] == 0 and empty["daily"] == [] and empty["by_provider"] == []
        wait_done(c, c.post("/api/jobs", json=wan(duration=3)).json()["id"])
        make(c, provider="mock", mock_outcome="fail")
        o = c.get("/api/overview").json()
        by = {p["provider"]: p for p in o["by_provider"]}
        assert by["wan"]["output_seconds"] == 3.04 and by["wan"]["avg_render_seconds"] == 1.0
        assert by["mock"]["failed"] == 1 and by["mock"]["avg_render_seconds"] is None
        assert {(d["day"], d["provider"]) for d in o["daily"]} == {(o["today"], "wan"), (o["today"], "mock")}


def test_system_state(wan_client, paths):  # noqa: F811
    with wan_client() as c:
        make(c, provider="mock")
        s = c.get("/api/system").json()
        assert s["wan"]["worker"] == "stopped" and all(f["ok"] for f in s["wan"]["files"])
        assert s["storage"]["videos"]["files"] == 1 and s["storage"]["videos"]["bytes"] > 0
        assert s["memory"]["total_gb"] > 0 and "available" in s["gpu"]


def test_settings_are_saved(make_client):
    new = {"studio_name": "Xưởng phim", "theme": "light", "default_ratio": "9:16", "default_duration": 3, "default_quality": "fast"}
    with make_client() as c:
        assert c.put("/api/settings", json=new).status_code == 200
        for bad in ({"studio_name": " "}, {"theme": "pink"}, {"default_ratio": "21:9"}, {"trash_days": 5}):
            assert c.put("/api/settings", json=bad).status_code == 422
    with make_client() as c:
        s = c.get("/api/settings").json()
        assert {k: s[k] for k in new} == new and s["trash_days"] == 0


def test_phase04_database_is_upgraded_with_backup(paths):
    paths.ensure()
    db = Database(paths.db)
    db.insert_job({"id": "a" * 32, "request_id": "old-job-4", "provider": "wan", "is_demo": False, "mode": "text_to_video",
                   "prompt": "cũ", "ratio": "16:9", "duration": 5, "images": [], "options": {}, "status": "completed",
                   "progress": 100, "est_cost_usd": 0.4, "created_at": 1.0})
    con = sqlite3.connect(paths.db)
    con.executescript("ALTER TABLE jobs DROP COLUMN stage_key; ALTER TABLE jobs DROP COLUMN deleted_at; "
                      "DROP TABLE prompts; PRAGMA user_version=3;")
    con.close()
    assert Database(paths.db).list_jobs()[0]["prompt"] == "cũ" and Database(paths.db).prompts() == []
    con = sqlite3.connect(paths.db.with_name("studio.phase04.bak.db"))
    assert con.execute("PRAGMA user_version").fetchone()[0] == 3
    con.close()


@pytest.mark.parametrize("path", ["/api/jobs/nope", "/api/jobs/nope/retry"])
def test_unknown_job(client, path):
    r = client.get(path) if path.endswith("nope") else client.post(path, json={"request_id": "abcdefgh"})
    assert r.status_code == 404




def test_boost_is_opt_in_and_recorded(wan_client):  # noqa: F811
    with wan_client() as c:
        plain, _ = wait_done(c, c.post("/api/jobs", json=wan()).json()["id"])
        fast, _ = wait_done(c, c.post("/api/jobs", json=wan(wan_quality="boost")).json()["id"])
        assert plain["metadata"]["easycache"] is None and plain["metadata"]["quality"] == "standard"
        assert fast["metadata"]["easycache"] == 0.05 and fast["metadata"]["steps"] == 30
        note = {p["id"]: p for p in c.get("/api/config").json()["providers"]}["wan"]["capabilities"]["qualities"]["boost"]["note"]
        assert "Hình khác" in note

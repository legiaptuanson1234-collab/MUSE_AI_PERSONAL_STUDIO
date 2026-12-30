"""ArgoLink (Phase 06), với máy chủ giả trên 127.0.0.1. Không bài nào gọi ArgoLink thật hay mất tiền."""
import json
import logging
import socket
import sqlite3
import time
from pathlib import Path

import pytest
from conftest import PNG, body, wait_done
from fake_argolink import FIXTURES, KEY, FakeArgoLink

from app import cloud as cloud_module
from app import config, media_check, netguard
from app.credentials import WindowsCredentials, fingerprint
from app.db import Database
from app.providers.argolink import ArgoLinkProvider, read_price
from app.providers.argolink_client import ApiError, ArgoLinkClient, NetworkProblem
from app.providers.base import ProviderLocked, VideoRequest
from app.providers.mock import MockProvider
from app.providers.registry import build_providers

SPARE = "fake-standard-key-for-tests-0002"
COST = 4 * 0.00756


class MemoryKeys:
    def __init__(self):
        self.data = {}

    def get(self, pid):
        return self.data.get(pid)

    def has(self, pid):
        return pid in self.data

    def save(self, pid, key):
        self.data[pid] = key

    def delete(self, pid):
        return self.data.pop(pid, None) is not None


@pytest.fixture
def fake():
    server = FakeArgoLink()
    yield server
    server.close()


@pytest.fixture
def keys():
    return MemoryKeys()


@pytest.fixture
def studio(make_client, paths, fake, keys):
    """Mở Studio nối với máy chủ giả. Gọi lại để giả lập tắt và mở lại."""
    def make(scale=0.004):
        provider = ArgoLinkProvider(paths, keys, ArgoLinkClient(fake.url, timeout=3, create_timeout=3))
        c = make_client(providers={**build_providers(paths), "mock": MockProvider(0.2), "argolink": provider})
        c.app.state.studio.cloud.time_scale = scale
        return c
    return make


def ready(c, test_mode=True):
    assert c.put("/api/argolink/key", json={"api_key": KEY}).status_code == 200
    assert c.post("/api/argolink/refresh?force=true").json()["connection"]["state"] == "connected"
    assert c.post("/api/providers/argolink/enabled", json={"enabled": True}).status_code == 200
    if not test_mode:
        c.app.state.studio.db.save_settings({"argolink_test_mode": False})
    return c


def argo(**over):
    return body(provider="argolink", **{"duration": 4, "confirmed_cost_usd": COST, **over})


def settled(c, job_id, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        job = c.get(f"/api/jobs/{job_id}").json()
        if job["status"] not in ("waiting", "processing") and (job["cloud"] or {}).get("charge", {}).get("state") not in ("pending", None):
            return job
        time.sleep(0.03)
    raise AssertionError(job)


def upload(c, data, expect=201):
    r = c.post("/api/uploads?reference=true", content=data)
    assert r.status_code == expect, r.text
    return r.json().get("name")


# --- API Key ------------------------------------------------------------------------------------

def test_windows_credential_manager_round_trip(paths):
    store = WindowsCredentials(paths.storage)
    assert store.get("argolink") is None and store.delete("argolink") is False
    try:
        store.save("argolink", KEY)
        store.save("argolink", SPARE)
        assert WindowsCredentials(paths.storage).get("argolink") == SPARE
        assert WindowsCredentials(paths.storage.parent / "other").get("argolink") is None  # Studio khác không thấy key này
    finally:
        assert store.delete("argolink") is True
    assert not store.has("argolink")
    assert WindowsCredentials(config.ROOT / "storage")._target("argolink") == "MuseAIPersonalStudio/argolink"


def test_key_never_leaves_the_backend(studio, paths, fake, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    with studio() as c:
        seen = []
        c.event_hooks["response"].append(lambda r: (r.read(), seen.append(r.text)))
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "completed"
        fake.create = [(400, {"error": {"code": "bad", "message": f"bad key {KEY}"}})]
        c.app.state.studio.db.save_settings({"argolink_test_mode": False})
        bad = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert "***" in bad["error"]
        fake.keys.clear()  # máy chủ giả nhắc lại key trong lời báo lỗi 401
        c.post("/api/argolink/refresh?force=true")
        assert c.put("/api/argolink/key", json={"api_key": KEY + " x"}).status_code == 400
        assert c.put("/api/argolink/key", json={"api_key": [KEY]}).status_code == 422
        assert c.put("/api/argolink/key", json={"key": KEY}).status_code == 422
        for path in ("/api/config", "/api/settings", "/api/jobs", "/api/queue", "/api/argolink", "/api/system", "/api/overview", f"/api/jobs/{job['id']}"):
            c.get(path)
        c.delete("/api/argolink/key")
    assert len(seen) > 20 and not [t for t in seen if KEY in t]
    out, err = capfd.readouterr()
    assert KEY not in caplog.text + out + err
    files = [f for f in paths.storage.rglob("*") if f.is_file()]
    assert files and not [f for f in files if KEY.encode() in f.read_bytes()]
    assert fingerprint(KEY) not in "".join(seen)


def test_saving_a_key_never_generates_and_never_enables(studio, fake):
    with studio() as c:
        s = c.put("/api/argolink/key", json={"api_key": KEY}).json()
        assert (s["has_key"], s["enabled"], s["state"], s["balance"]) == (True, False, "not_checked", None)
        assert c.post("/api/providers/argolink/enabled", json={"enabled": True}).status_code == 423  # chưa kiểm tra kết nối
        assert c.post("/api/jobs", json=argo()).status_code == 423
        assert c.get("/api/config").json()["providers"][-1]["status"] == "not_checked"
        s = c.post("/api/argolink/refresh?force=true").json()
        assert s["state"] == "disabled" and s["balance"]["available"] == 5 and s["balance"]["held"] == 0 and s["balance"]["checked_at"]
        assert c.post("/api/jobs", json=argo()).status_code == 423  # chưa bật
        c.post("/api/providers/argolink/enabled", json={"enabled": True})
        assert c.get("/api/argolink").json()["state"] == "connected"
        assert c.put("/api/settings", json={"provider": "argolink"}).status_code == 200
        s = c.put("/api/argolink/key", json={"api_key": KEY}).json()  # thay key thì phải bật lại
        assert s["enabled"] is False and c.get("/api/settings").json()["provider"] != "argolink"
        s = c.delete("/api/argolink/key").json()
        assert (s["has_key"], s["state"]) == (False, "not_configured")
    with studio() as c:
        time.sleep(0.3)
    assert fake.posts() == []


@pytest.mark.parametrize("reply, state, words", [
    ((401, {"code": "INVALID_API_KEY", "message": "x"}), "auth_failed", "không nhận"),
    ((401, {"code": "API_KEY_DISABLED", "message": "x"}), "auth_failed", "tạm dừng"),
    ((403, {"code": "API_KEY_EXPIRED", "message": "x"}), "auth_failed", "hết hạn"),
    ((403, {"code": "ACCESS_DENIED", "message": "x"}), "auth_failed", "IP"),
    ((429, {"code": "RATE_LIMITED", "message": "x"}), "unavailable", "quá nhiều"),
    ((503, {"code": "BALANCE_UNAVAILABLE", "message": "x"}), "unavailable", "503"),
    ((200, {"object": "account.balance", "currency": "EUR", "available": 1, "held": 0, "total": 1}), "config_error", "định dạng"),
    ((200, {"currency": "USD", "available": "5", "held": 0, "total": 5}), "config_error", "định dạng"),
    ((200, b"<html>"), "config_error", "định dạng"),
])
def test_connection_states(studio, fake, reply, state, words):
    fake.balance_error = reply
    with studio() as c:
        c.put("/api/argolink/key", json={"api_key": KEY})
        s = c.post("/api/argolink/refresh?force=true").json()
        assert s["state"] == state and words in s["connection"]["message"] and s["balance"] is None
        assert c.post("/api/providers/argolink/enabled", json={"enabled": True}).status_code == 423


def test_network_down_and_model_missing(studio, fake):
    with studio() as c:
        ready(c)
        fake.listed = False
        s = c.post("/api/argolink/refresh?force=true").json()
        time.sleep(2.1)
        s = c.post("/api/argolink/refresh?force=true").json()
        assert s["state"] == "model_unavailable" and s["price"]["state"] == "unverified"
        fake.close()
        time.sleep(2.1)
        s = c.post("/api/argolink/refresh?force=true").json()
        assert s["state"] == "unavailable" and "Không kết nối được" in s["connection"]["message"]


def test_balance_is_not_called_too_often(studio, fake):
    with studio() as c:
        ready(c)
        before = len(fake.calls)
        for _ in range(10):
            c.post("/api/argolink/refresh")
            c.get("/api/argolink")
        assert len(fake.calls) == before


# --- Giá ------------------------------------------------------------------------------------------

def test_price_comes_from_the_catalog(studio, fake):
    with studio() as c:
        assert c.get("/api/argolink").json()["price"]["state"] == "unverified"
        s = c.post("/api/argolink/refresh?force=true").json()  # giá là công khai, không cần key
        assert s["price"]["state"] == "verified" and s["price"]["usd_per_second"] == 0.00756 and s["price"]["revision"] == "rev-1"
        ready(c)
        quote = c.post("/api/argolink/quote?duration=30").json()
        assert quote["cost_usd"] == pytest.approx(0.2268) and quote["balance"]["available"] == 5
        fake.price = 0.009
        time.sleep(2.1)
        s = c.post("/api/argolink/refresh?force=true").json()
        assert s["price"]["state"] == "changed" and s["price"]["usd_per_second"] == 0.009


@pytest.mark.parametrize("change", [{"unit": "minute"}, {"currency": "CNY"}, {"price": 0}, {"price": "0.007"}, {"price": -1}])
def test_unusable_price_blocks_generation(studio, fake, change):
    with studio() as c:
        ready(c)
        for k, v in change.items():
            setattr(fake, k, v)
        c.app.state.studio.cloud.provider.price = None
        r = c.post("/api/jobs", json=argo())
        assert r.status_code == 400 and "chưa mất tiền" in r.json()["detail"]
    assert fake.posts() == []


def test_price_parser_prefers_the_720p_tier():
    price = {"currency": "USD", "unit": "seconds", "generation_per_unit": 1, "tiers": [{"label": "1080p", "price": 3}, {"label": "720p", "price": 2}]}
    assert read_price({"pricing": {"effective": price}}) == 2
    assert read_price({"pricing": {"effective": {**price, "tiers": []}}}) == 1
    with pytest.raises(ApiError):
        read_price({})


def test_price_rise_after_confirming_sends_nothing(studio, fake):
    with studio() as c:
        ready(c)
        c.post("/api/queue/pause")
        job = c.post("/api/jobs", json=argo()).json()
        fake.price = 0.0095  # vẫn dưới trần 0,04 nhưng cao hơn mức đã đồng ý
        c.app.state.studio.cloud.provider.price = None
        c.post("/api/queue/resume")
        job = settled(c, job["id"])
        assert job["status"] == "failed" and "cao hơn mức bạn đồng ý" in job["error"] and job["cloud"]["charge"]["state"] == "none"
    assert fake.posts() == []


# --- Cổng trước khi trả tiền ------------------------------------------------------------------------

def test_every_paid_gate(studio, fake):
    with studio() as c:
        ready(c)
        assert c.post("/api/jobs", json=argo(confirmed_cost_usd=None)).status_code == 402
        assert c.post("/api/jobs", json=argo(confirmed_cost_usd=0.03)).status_code == 402
        for over in ({"duration": 5, "confirmed_cost_usd": 1}, {"ratio": "9:16"}, {"audio": False}):
            r = c.post("/api/jobs", json=argo(**over))
            assert r.status_code == 400 and "Lần thử đầu tiên" in r.json()["detail"]
        assert c.post("/api/jobs/batch", json={"jobs": [argo(), argo()]}).status_code == 400
        assert c.post("/api/jobs/batch", json={"jobs": [argo(), body()]}).status_code == 400
        assert c.post("/api/argolink/test-mode", json={"enabled": False}).status_code == 400
        fake.available = 0.03
        time.sleep(0.01)
        c.app.state.studio.cloud.provider.balance = None
        r = c.post("/api/jobs", json=argo())
        assert r.status_code == 400 and "không đủ" in r.json()["detail"]
        assert c.get("/api/argolink").json()["state"] == "insufficient_balance"
        fake.available, fake.price = 5, 0.0101  # 4 giây = 0,0404
        c.app.state.studio.cloud.provider.balance = c.app.state.studio.cloud.provider.price = None
        r = c.post("/api/jobs", json=argo(confirmed_cost_usd=1))
        assert r.status_code == 400 and "0.04 USD" in r.json()["detail"]
        fake.price = 0.00756
        c.app.state.studio.cloud.provider.price = None
        c.put("/api/settings", json={"daily_limit_usd": 0.01})
        assert c.post("/api/jobs", json=argo()).status_code == 409
        assert c.get("/api/stats").json()["all"]["total"] == 0
    assert fake.posts() == []


@pytest.mark.parametrize("over", [{"duration": 3}, {"duration": 31}, {"duration": 4.5}, {"ratio": "2:1"}, {"ratio": "adaptive"}, {"seed": 5},
                                  {"negative_prompt": "x"}, {"mode": "image_to_video"}, {"mode": "reference_to_video"}, {"ref_audios": ["a" * 32 + ".mp3"]}])
def test_unsupported_options_are_refused(studio, fake, over):
    with studio() as c:
        ready(c, test_mode=False)
        assert c.post("/api/jobs", json=argo(confirmed_cost_usd=1, **over)).status_code == 422
    assert fake.posts() == []


@pytest.mark.parametrize("ratio", ["21:9", "16:9", "4:3", "1:1", "3:4", "9:16"])
@pytest.mark.parametrize("duration", [4, 30])
def test_every_documented_ratio_and_duration(paths, ratio, duration):
    p = ArgoLinkProvider(paths, MemoryKeys())
    r = VideoRequest("text_to_video", "x", ratio, duration)
    p.check(r)
    assert p.payload(r, {}) == {"model": "muse-video-2", "prompt": "x", "duration": duration, "resolution": "720p", "aspect_ratio": ratio, "generate_audio": True}


def test_local_queues_cannot_reach_argolink(studio, fake):
    with studio() as c:
        ready(c)
        s = c.app.state.studio
        with pytest.raises(ProviderLocked):
            s.cloud.provider.create(VideoRequest("text_to_video", "x", "16:9", 4))
        c.put("/api/settings", json={"provider": "argolink"})  # đang chọn ArgoLink nhưng tác vụ không ghi rõ
        assert c.post("/api/jobs", json=body(duration=4, confirmed_cost_usd=1)).status_code in (400, 402)
        c.post("/api/queue/pause")
        local = c.post("/api/jobs", json=body(provider="mock")).json()
        assert c.put(f"/api/jobs/{local['id']}", json=argo()).status_code == 400  # không đổi tác vụ thường thành trả tiền
        c.post("/api/queue/resume")
        assert wait_done(c, local["id"])[0]["status"] == "completed"
        s.cloud._stop.set()
        s.cloud.wake()
        time.sleep(0.2)
        job = c.post("/api/jobs", json=argo()).json()
        for _ in range(5):
            s.tick()  # vòng của Wan và Demo không đụng tới tác vụ trả tiền
        assert c.get(f"/api/jobs/{job['id']}").json()["status"] == "waiting"
    assert fake.posts() == []


# --- Một video từ đầu tới cuối --------------------------------------------------------------------------

def test_full_flow_records_everything(studio, fake, paths):
    with studio() as c:
        ready(c)
        job = c.post("/api/jobs", json=argo(prompt="Ngọn hải đăng trong bão")).json()
        assert c.get(f"/api/jobs/{job['id']}").json()["est_cost_usd"] == pytest.approx(COST)
        stages = set()
        while (now := c.get(f"/api/jobs/{job['id']}").json())["status"] in ("waiting", "processing"):
            stages.add((now["stage_key"], now["progress"]))
            time.sleep(0.005)
        job = settled(c, job["id"])
        assert job["status"] == "completed" and job["error"] is None
        assert ("generating", 40) in stages and any(s == "pending" for s, _ in stages)
        (_, _, headers, sent), = fake.posts()
        assert headers["Authorization"] == f"Bearer {KEY}" and headers["Idempotency-Key"] == job["id"]
        assert json.loads(sent) == {"model": "muse-video-2", "prompt": "Ngọn hải đăng trong bão", "duration": 4, "resolution": "720p",
                                    "aspect_ratio": "16:9", "generate_audio": True}
        assert job["provider_job_id"] in fake.jobs
        m, k = job["metadata"], job["cloud"]
        assert (m["model"], m["width"], m["height"], m["fps"], m["frames"], m["codec"]) == ("Muse Video 2", 1280, 720, 24, 96, "h264")
        assert k["audio"] == {"requested": True, "present": True, "checked": True, "codec": "aac", "sample_rate": 48000, "channels": 2,
                              "samples": 192000, "seconds": 4.0, "peak_db": -6.6, "state": "ok"}
        assert k["warnings"] == [] and k["held_usd"] == pytest.approx(COST) and k["price"]["usd_per_second"] == 0.00756
        assert k["charge"]["state"] == "confirmed" and k["charge"]["wallet_usd"] == pytest.approx(COST) == job["charged_cost_usd"]
        assert k["charge"]["balance_after"]["available"] == pytest.approx(5 - COST)
        assert "payload" not in k and "key_id" not in k
        assert c.get(job["video_url"]).content == (FIXTURES / "with_audio.mp4").read_bytes()
        assert c.get(job["thumb_url"]).content[:3] == b"\xff\xd8\xff"
        assert "attachment" in c.get(job["video_url"] + "?download=true").headers["content-disposition"]
        assert c.get("/api/library?provider=argolink").json()["total"] == 1
        # Lượt thử đã dùng: không tạo thêm được cho tới khi tự tắt chế độ thử.
        r = c.post("/api/jobs", json=argo())
        assert r.status_code == 400 and "đã dùng" in r.json()["detail"]
        assert c.post("/api/argolink/test-mode", json={"enabled": False}).json()["test"]["on"] is False
    with studio() as c:
        assert c.get(f"/api/jobs/{job['id']}").json() == job
        assert c.get(job["video_url"]).status_code == 200
    assert len(fake.posts()) == 1


def test_double_click_and_two_tabs_make_one_video(studio, fake):
    with studio() as c:
        ready(c)
        same = argo()
        ids = {c.post("/api/jobs", json=same).json()["id"] for _ in range(3)}
        assert len(ids) == 1
        r = c.post("/api/jobs", json=argo())
        assert r.status_code == 400
        settled(c, ids.pop())
    assert len(fake.posts()) == 1 and len(fake.jobs) == 1


def test_only_reports_progress_when_argolink_does(studio, fake):
    fake.pending = [{}] * 4
    with studio() as c:
        ready(c)
        job = c.post("/api/jobs", json=argo()).json()
        seen = set()
        while (now := c.get(f"/api/jobs/{job['id']}").json())["status"] in ("waiting", "processing"):
            if now["stage_key"] == "pending":
                seen.add(now["progress"])
            time.sleep(0.005)
        assert seen == {None}


# --- Không trả tiền hai lần ---------------------------------------------------------------------------------

@pytest.mark.parametrize("script", [["drop"], ["lost"], ["drop", "lost", (503, {"message": "x"}), (429, {"code": "rate_limit_exceeded", "message": "x"})],
                                    [(502, b"bad gateway")], [(200, {"status": "pending"})], ["drop", (402, {"code": "INSUFFICIENT_BALANCE", "message": "x"})]])
def test_lost_answer_is_retried_with_the_same_key_and_body(studio, fake, script):
    fake.create = list(script)
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "completed" and job["cloud"]["attempts"] == len(script) + 1
    posts = fake.posts()
    assert len(posts) == len(script) + 1
    assert len({p[2]["Idempotency-Key"] for p in posts}) == 1 and len({p[3] for p in posts}) == 1
    assert len(fake.jobs) == 1 and fake.available == pytest.approx(5 - COST)


def test_restart_while_waiting_for_the_answer(studio, fake):
    fake.create = ["drop"]
    with studio(scale=10) as c:  # chưa kịp hỏi lại thì Studio bị tắt
        ready(c)
        job = c.post("/api/jobs", json=argo()).json()
        while not (now := c.get(f"/api/jobs/{job['id']}").json())["cloud"] or not now["cloud"].get("uncertain"):
            time.sleep(0.02)
    with studio() as c:
        assert settled(c, job["id"])["status"] == "completed"
    assert len(fake.posts()) == 2 and len(fake.jobs) == 1


def test_other_key_never_resends_an_unconfirmed_request(studio, fake, keys):
    fake.create = ["drop"]
    fake.keys.add(SPARE)
    with studio(scale=10) as c:
        ready(c)
        job = c.post("/api/jobs", json=argo()).json()
        while not (now := c.get(f"/api/jobs/{job['id']}").json())["cloud"] or not now["cloud"].get("uncertain"):
            time.sleep(0.02)
    keys.save("argolink", SPARE)
    with studio() as c:
        time.sleep(0.6)
        assert "đúng API Key" in c.get(f"/api/jobs/{job['id']}").json()["stage"] and len(fake.posts()) == 1
        c.put("/api/argolink/key", json={"api_key": KEY})
        assert settled(c, job["id"])["status"] == "completed"
    assert len(fake.jobs) == 1


def test_gives_up_resending_after_the_safe_window(studio, fake, paths):
    fake.create = ["drop"]
    with studio(scale=10) as c:
        ready(c)
        job = c.post("/api/jobs", json=argo()).json()
        while not (now := c.get(f"/api/jobs/{job['id']}").json())["cloud"] or not now["cloud"].get("uncertain"):
            time.sleep(0.02)
    Database(paths.db).update_job(job["id"], submitted_at=time.time() - cloud_module.RESEND_WINDOW - 1)
    with studio() as c:
        job = settled(c, job["id"])
        assert job["status"] == "failed" and "Requests" in job["error"] and job["cloud"]["charge"]["state"] == "unknown"
        assert c.post("/api/jobs", json=argo()).status_code == 400  # có thể đã mất tiền nên lượt thử tính là đã dùng
    assert len(fake.posts()) == 1


@pytest.mark.parametrize("reply, words", [
    ((400, {"error": {"code": "invalid_input", "message": "bad prompt"}}), "bad prompt"),
    ((402, {"error": {"code": "insufficient_balance", "message": "x"}}), "Số dư"),
    ((403, {"code": "API_KEY_READ_ONLY", "message": "x"}), "Standard Key"),
    ((429, {"code": "API_KEY_QUOTA_EXHAUSTED", "message": "x"}), "hạn mức"),
])
def test_clear_refusal_is_free_and_not_retried(studio, fake, reply, words):
    fake.create = [reply]
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "failed" and words in job["error"] and "không tính tiền" in job["error"]
        assert job["charged_cost_usd"] == 0 and job["cloud"]["charge"]["state"] == "none"
        time.sleep(0.2)
        assert len(fake.posts()) == 1
        assert c.app.state.studio.db.committed_usd(0, []) == 0
        # "Chạy lại" không kèm xác nhận giá thì bị từ chối.
        r = c.post(f"/api/jobs/{job['id']}/retry", json={"request_id": "again-0001"})
        assert r.status_code in (402, 423) and len(fake.posts()) == 1


def test_failed_video_is_refunded_and_new_attempt_uses_new_key(studio, fake):
    fake.result = "failed"
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "failed" and "model error" in job["error"] and job["charged_cost_usd"] == 0
        assert job["cloud"]["charge"]["state"] == "released" and job["cloud"]["charge"]["wallet_usd"] == 0
        time.sleep(0.3)
        assert len(fake.posts()) == 1  # không tự chạy lại
        fake.result = "done"
        second = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert second["status"] == "completed"
    assert len({p[2]["Idempotency-Key"] for p in fake.posts()}) == 2


def test_expired_video(studio, fake):
    fake.result = "expired"
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "failed" and "hết hạn" in job["error"]


# --- Theo dõi và tải về ------------------------------------------------------------------------------------------

def test_polling_errors_never_create_another_job(studio, fake):
    fake.poll = ["drop", (500, {"message": "x"}), (429, {"code": "rate_limit_exceeded", "message": "x"}), (401, {"code": "API_KEY_DISABLED", "message": "x"}),
                 (404, {"code": "NOT_FOUND", "message": "x"}), (200, {"status": "strange"})]
    with studio() as c:
        ready(c)
        assert settled(c, c.post("/api/jobs", json=argo()).json()["id"])["status"] == "completed"
    assert len(fake.posts()) == 1


def test_restart_during_generation_resumes(studio, fake):
    fake.pending = [{"progress": 10}] * 40
    with studio() as c:
        ready(c)
        job = c.post("/api/jobs", json=argo()).json()
        while c.get(f"/api/jobs/{job['id']}").json()["stage_key"] != "generating":
            time.sleep(0.02)
    fake.pending = []
    with studio() as c:
        assert settled(c, job["id"])["status"] == "completed"
    assert len(fake.posts()) == 1


def test_unsent_job_is_not_sent_after_restart(studio, fake):
    with studio() as c:
        ready(c)
        c.post("/api/queue/pause")
        job = c.post("/api/jobs", json=argo()).json()
    with studio() as c:
        c.post("/api/queue/resume")
        time.sleep(0.4)
        job = c.get(f"/api/jobs/{job['id']}").json()
        assert job["status"] == "cancelled" and "chưa mất tiền" in job["error"]
    assert fake.posts() == []


def test_download_is_retried_until_the_file_is_whole(studio, fake, paths):
    fake.content = ["short", "garbage", (409, {"error": {"code": "job_video_not_ready", "message": "x"}}), (503, b"")]
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "completed" and job["cloud"]["downloads"] == 5
        assert c.get(job["video_url"]).content == (FIXTURES / "with_audio.mp4").read_bytes()
    assert [f.suffix for f in paths.videos.iterdir()] == [".mp4"] and len(fake.posts()) == 1


def test_video_can_be_fetched_again_without_paying(studio, fake):
    fake.content = ["garbage"] * cloud_module.MAX_DOWNLOADS
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        assert job["status"] == "failed" and "Tải lại video" in job["error"] and job["charged_cost_usd"] == pytest.approx(COST)
        assert c.post(f"/api/jobs/{job['id']}/follow").json()["status"] == "processing"
        job = settled(c, job["id"])
        assert job["status"] == "completed" and job["charged_cost_usd"] == pytest.approx(COST)
        assert c.post(f"/api/jobs/{job['id']}/follow").status_code == 400
        assert c.post(f"/api/jobs/{'0' * 32}/follow").status_code == 404
    assert len(fake.posts()) == 1


def test_redirected_download_does_not_leak_the_key(studio, fake, monkeypatch):
    fake.redirect = True
    with studio() as c:
        ready(c)
        assert settled(c, c.post("/api/jobs", json=argo()).json()["id"])["status"] == "completed"
    client = ArgoLinkClient(fake.url)
    assert client._same_origin(fake.url + "/x") and not client._same_origin("https://cdn.example/x")
    assert not ArgoLinkClient()._is_safe("http://argolink.io/x") and not ArgoLinkClient()._is_safe("https://user@cdn.example/x")
    assert not ArgoLinkClient()._is_safe("http://127.0.0.1/x")


def test_cancel_before_and_after_sending(studio, fake):
    fake.pending = [{"progress": 5}] * 60
    with studio() as c:
        ready(c)
        c.post("/api/queue/pause")
        first = c.post("/api/jobs", json=argo()).json()
        assert c.post(f"/api/jobs/{first['id']}/cancel").json()["status"] == "cancelled"
        c.post("/api/queue/resume")
        assert fake.posts() == []
        job = c.post("/api/jobs", json=argo()).json()
        while c.get(f"/api/jobs/{job['id']}").json()["stage_key"] != "generating":
            time.sleep(0.02)
        r = c.post(f"/api/jobs/{job['id']}/cancel")
        assert r.status_code == 400 and "không có lệnh huỷ" in r.json()["detail"]
        assert c.post(f"/api/jobs/{job['id']}/cancel?abandon=true").json()["status"] == "cancelled"
        fake.pending = []
        c.post(f"/api/jobs/{job['id']}/follow")  # đổi ý, vẫn lấy lại được video đã trả tiền
        assert settled(c, job["id"])["status"] == "completed"


# --- Âm thanh và hình ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("file, wanted, state, present", [
    ("with_audio.mp4", True, "ok", True), ("no_audio.mp4", True, "missing", False), ("silent_audio.mp4", True, "silent", True), ("no_audio.mp4", False, "off", False)])
def test_audio_is_verified_from_the_file(studio, fake, file, wanted, state, present):
    fake.file = file
    with studio() as c:
        ready(c, test_mode=False)
        job = settled(c, c.post("/api/jobs", json=argo(audio=wanted)).json()["id"])
        assert job["status"] == "completed" and job["video_url"]  # thiếu tiếng vẫn giữ video
        assert job["cloud"]["audio"]["state"] == state and job["metadata"]["audio"] is present
        assert bool(job["cloud"]["warnings"]) == (state in ("missing", "silent"))
        assert json.loads(fake.posts()[0][3])["generate_audio"] is wanted


def test_without_pyav_nothing_is_claimed_as_decoded():
    missing = Path("Z:/none/python.exe")
    found = media_check.inspect(FIXTURES / "with_audio.mp4", python=missing)
    assert found["decoded"] is False and found["audio"] == {} and "chưa giải mã" in found["note"]
    assert media_check.inspect(FIXTURES / "no_audio.mp4", python=missing)["audio"] is None


def test_truncated_file_is_not_a_video(tmp_path):
    data = (FIXTURES / "with_audio.mp4").read_bytes()
    for n, bad in enumerate((data[:len(data) // 2], b"", b"\0" * 200)):
        f = tmp_path / f"{n}.mp4"
        f.write_bytes(bad)
        with pytest.raises(media_check.BadVideo):
            media_check.inspect(f)


# --- Đối chiếu tiền ----------------------------------------------------------------------------------------------------

def test_wallet_mismatch_is_reported_not_hidden(studio, fake):
    fake.billed = 3  # ArgoLink báo tính 3 giây, nhưng ví lại mất tiền 4 giây
    with studio() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=argo()).json()["id"])
        charge = job["cloud"]["charge"]
        assert charge["state"] == "unmatched" and charge["billed_usd"] == pytest.approx(3 * 0.00756) and charge["wallet_usd"] == pytest.approx(COST)


# --- Ảnh và file tham chiếu ----------------------------------------------------------------------------------------------

JPG = b"\xff\xd8\xff" + b"\0" * 64
MP3 = b"ID3" + b"\0" * 64
WAV = b"RIFF\0\0\0\0WAVE" + b"\0" * 64


def test_first_frame_is_uploaded_then_sent_as_url(studio, fake):
    with studio() as c:
        ready(c, test_mode=False)
        name = upload(c, PNG)
        job = settled(c, c.post("/api/jobs", json=argo(mode="image_to_video", images=[name], ratio="adaptive")).json()["id"])
        assert job["status"] == "completed"
    (_, _, _, ticket), = [x for x in fake.calls if x[1] == "/v1/media/uploads"]
    assert json.loads(ticket) == {"model": "muse-video-2", "type": "image", "content_type": "image/png", "size_bytes": len(PNG)}
    (kind, data, auth), = fake.uploads.values()
    assert (kind, data, auth) == ("image/png", PNG, None)  # không gửi API Key tới chỗ chứa file
    sent = json.loads(fake.posts()[0][3])
    assert list(sent["start_image"]) == ["url"] and not [k for k in sent if k.startswith("reference_")] and sent["aspect_ratio"] == "adaptive"
    assert name not in fake.posts()[0][3].decode() and "CREATEVIDEO" not in fake.posts()[0][3].decode()


def test_reference_mode_sends_all_three_kinds(studio, fake):
    with studio() as c:
        ready(c, test_mode=False)
        mp4 = (FIXTURES / "no_audio.mp4").read_bytes()
        names = [upload(c, x) for x in (PNG, JPG, mp4, MP3, WAV)]
        job = settled(c, c.post("/api/jobs", json=argo(mode="reference_to_video", images=names[:2], ref_videos=names[2:3], ref_audios=names[3:])).json()["id"])
        assert job["status"] == "completed" and job["options"]["ref_audios"] == names[3:]
        only_sound = c.post("/api/jobs", json=argo(mode="reference_to_video", ref_audios=names[3:]))
        assert only_sound.status_code == 422 and "âm thanh" in only_sound.json()["detail"]
        assert c.post("/api/jobs", json=argo(mode="image_to_video", images=names[:2])).status_code == 422
        assert c.post("/api/jobs", json=argo(mode="image_to_video", images=names[:1], ref_audios=names[3:])).status_code == 422
        assert c.post("/api/jobs", json=argo(mode="reference_to_video", images=names[:1], ref_videos=names[3:4])).status_code == 422
    sent = json.loads(fake.posts()[0][3])
    assert [len(sent[f"reference_{k}"]) for k in ("images", "videos", "audios")] == [2, 1, 2] and "start_image" not in sent
    assert [v[0] for v in fake.uploads.values()] == ["image/png", "image/jpeg", "video/mp4", "audio/mpeg", "audio/wav"]


def test_reference_upload_limits(studio, fake, paths):
    with studio() as c:
        upload(c, b"RIFF\0\0\0\0WEBP" + b"\0" * 64, 415)
        upload(c, b"<svg onload=alert(1)>", 415)
        upload(c, WAV + b"\0" * 15_000_000, 413)
        upload(c, PNG + b"\0" * (20 * 1024 * 1024), 413)
        upload(c, PNG + b"\0" * (15 * 1024 * 1024))  # lớn hơn mức 10 MB của Wan nhưng ArgoLink nhận
        assert not list(paths.uploads.glob("*.tmp"))
        ready(c, test_mode=False)
        webp = c.post("/api/uploads", content=b"RIFF\0\0\0\0WEBP" + b"\0" * 64).json()["name"]
        assert c.post("/api/jobs", json=argo(mode="image_to_video", images=[webp])).status_code == 422
        # Demo và Wan không nhận chế độ mới.
        png = upload(c, PNG)
        for pid in ("mock", "wan"):
            assert c.post("/api/jobs", json=body(provider=pid, mode="reference_to_video", images=[png])).status_code in (400, 422)


def test_failed_upload_costs_nothing(studio, fake):
    real = fake.answer
    fake.answer = lambda h, m, p, b: h.reply(500, {"message": "x"}) if p.startswith("/bucket/") else real(h, m, p, b)
    with studio() as c:
        ready(c, test_mode=False)
        job = settled(c, c.post("/api/jobs", json=argo(mode="image_to_video", images=[upload(c, PNG)])).json()["id"])
        assert job["status"] == "failed" and "chưa mất tiền" in job["error"]
    assert fake.posts() == []


# --- Mạng ------------------------------------------------------------------------------------------------------------------------

def test_only_argolink_is_reachable_and_only_through_the_client(monkeypatch):
    netguard.install()
    with pytest.raises(netguard.OutboundBlocked):
        socket.create_connection(("argolink.io", 443), 1)  # không đi qua cửa thì vẫn bị chặn
    with pytest.raises(netguard.OutboundBlocked):
        netguard.connect("api.meta.ai", 1)
    real = socket.getaddrinfo
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: real("127.0.0.1", *a, **k))
    with pytest.raises(netguard.OutboundBlocked, match="công cộng"):
        netguard.connect("storage.example", 1, issued_by_api=True)  # tên miền trỏ vào mạng nội bộ
    with pytest.raises(ValueError):
        ArgoLinkClient("https://evil.example")


def test_unreachable_server_means_not_sent():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with pytest.raises(NetworkProblem) as exc:
        ArgoLinkClient(f"http://127.0.0.1:{port}", timeout=1).create_video("k", {}, "i")
    assert exc.value.sent is False


# --- Dữ liệu cũ ---------------------------------------------------------------------------------------------------------------------

def test_phase05_database_is_upgraded_with_backup(paths):
    paths.ensure()
    db = Database(paths.db)
    db.insert_job({"id": "a" * 32, "request_id": "old-job-5", "provider": "wan", "is_demo": False, "mode": "text_to_video",
                   "prompt": "cũ", "ratio": "16:9", "duration": 5, "images": [], "options": {}, "status": "completed",
                   "progress": 100, "est_cost_usd": 0.4, "created_at": 1.0})
    con = sqlite3.connect(paths.db)
    con.executescript("ALTER TABLE jobs DROP COLUMN cloud; PRAGMA user_version=4;")
    con.close()
    job, = Database(paths.db).list_jobs()
    assert job["prompt"] == "cũ" and job["cloud"] == {}
    con = sqlite3.connect(paths.db.with_name("studio.phase05.bak.db"))
    assert con.execute("PRAGMA user_version").fetchone()[0] == 4
    con.close()

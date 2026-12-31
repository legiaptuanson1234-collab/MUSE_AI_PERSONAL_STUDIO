"""APIMax, nguồn thứ hai chỉ chủ dùng, với máy chủ giả trên 127.0.0.1. Không bài nào gọi APIMax thật hay mất tiền."""
import json
import time

import pytest
from conftest import PNG, body
from fake_apimax import KEY, FakeApiMax, error
from test_accounts import order, shop  # noqa: F401 - fixture
from test_argolink import MemoryKeys, fake, keys, settled, studio, upload  # noqa: F401 - fixture

from app.db import Database
from app.providers.apimax import ApiMaxProvider
from app.providers.apimax_client import ApiMaxClient
from app.providers.argolink import ArgoLinkProvider
from app.providers.base import ProviderError
from app.providers.mock import MockProvider
from app.providers.registry import build_providers

COST = 4 * 0.00215


@pytest.fixture
def server():
    server = FakeApiMax()
    yield server
    server.close()


@pytest.fixture
def apimax(make_client, paths, server):
    keys = MemoryKeys()

    def make():
        c = make_client(providers={**build_providers(paths), "mock": MockProvider(0.2), "argolink": ArgoLinkProvider(paths, keys),
                                   "apimax": ApiMaxProvider(paths, keys, ApiMaxClient(server.url, timeout=3, create_timeout=3))})
        c.app.state.studio.clouds["apimax"].time_scale = 0.004
        return c
    return make


def ready(c):
    assert c.put("/api/apimax/key", json={"api_key": KEY}).status_code == 200
    assert c.post("/api/apimax/refresh?force=true").json()["connection"]["state"] == "connected"
    assert c.post("/api/providers/apimax/enabled", json={"enabled": True}).status_code == 200
    return c


def paid(**over):
    return body(provider="apimax", **{"duration": 4, "confirmed_cost_usd": COST, **over})


def test_key_is_checked_then_enabled_and_never_returned(apimax, server):
    with apimax() as c:
        assert c.post("/api/providers/apimax/enabled", json={"enabled": True}).status_code == 423
        c.put("/api/apimax/key", json={"api_key": "wrong-key-for-tests-0001"})
        r = c.post("/api/apimax/refresh?force=true")
        assert r.json()["connection"]["state"] == "auth_failed" and "wrong-key" not in r.text
        ready(c)
        text = c.get("/api/apimax").text + c.get("/api/config").text + c.get("/api/settings").text
        assert KEY not in text and c.get("/api/apimax").json()["balance"]["available"] == 5.0
        c.put("/api/apimax/key", json={"api_key": KEY})
        assert not c.get("/api/apimax").json()["enabled"]  # key mới thì phải bật lại
        assert not c.delete("/api/apimax/key").json()["has_key"]
        assert server.posts() == []


def test_key_cap_and_bad_balance(apimax, server):
    with apimax() as c:
        ready(c)
        server.token["unlimited_credits"] = False
        assert c.post("/api/apimax/refresh?force=true").json()  # trong 2 giây thì dùng số cũ
        c.app.state.studio.providers["apimax"].balance = None
        assert c.post("/api/apimax/refresh?force=true").json()["balance"]["available"] == 3.0  # key có trần thấp hơn tài khoản
        server.usage = {"success": True, "data": {}}
        c.app.state.studio.providers["apimax"].balance = None
        assert c.post("/api/apimax/refresh?force=true").json()["connection"]["state"] == "config_error"


def test_one_video(apimax, server, monkeypatch):
    other = FakeApiMax()  # chỗ chứa file nằm ở máy khác
    monkeypatch.setattr(server, "files", other.url)
    with apimax() as c:
        ready(c)
        q = c.post("/api/apimax/quote?duration=4").json()
        assert q["cost_usd"] == pytest.approx(COST) and server.posts() == []
        job = settled(c, c.post("/api/jobs", json=paid()).json()["id"])
        assert job["status"] == "completed" and c.get(job["video_url"]).status_code == 200
        [(_, _, headers, sent)] = server.posts()
        assert json.loads(sent) == {"model": "muse-video-2", "prompt": "Một ngọn hải đăng lúc bình minh", "seconds": 4, "aspect_ratio": "16:9", "resolution": "720p"}
        charge = job["cloud"]["charge"]
        assert charge["state"] == "estimated" and charge["billed_usd"] == pytest.approx(COST) and charge["wallet_credits"] == pytest.approx(0.008)
        assert job["cloud"]["audio"]["state"] == "ok"
        assert all("Authorization" not in h for _, _, h, _ in other.calls) and len(other.calls) == 1  # key không đi theo khi bị chuyển hướng
        assert KEY not in json.dumps(job)
    other.close()


def test_files_go_in_one_multipart_request(apimax, server):
    with apimax() as c:
        ready(c)
        a, b = upload(c, PNG), upload(c, PNG + b"2")
        job = c.post("/api/jobs", json=paid(mode="reference_to_video", images=[a, b], prompt="Ảnh 1 là người mẫu, @Image 2 là túi")).json()
        assert settled(c, job["id"])["status"] == "completed"
        [(_, _, headers, sent)] = server.posts()
        fields, files = server.read(headers, sent)
        assert fields["prompt"] == "image 1 là người mẫu, image 2 là túi" and fields["seconds"] == "4" and "files" not in fields
        assert [(n, t, d) for n, _, t, d in files] == [("input_reference", "image/png", PNG), ("input_reference", "image/png", PNG + b"2")]
        assert c.get(f"/api/jobs/{job['id']}").json()["prompt"].startswith("Ảnh 1")


@pytest.mark.parametrize("change", [{"mode": "image_to_video"}, {"ratio": "21:9"}, {"mode": "reference_to_video"}])
def test_unsupported_is_refused_before_sending(apimax, server, change):
    with apimax() as c:
        ready(c)
        if change.get("mode") == "image_to_video":
            change = {**change, "images": [upload(c, PNG)]}
        assert c.post("/api/jobs", json=paid(**change)).status_code == 422 and server.posts() == []


def test_price_must_be_confirmed_and_one_at_a_time(apimax, server):
    with apimax() as c:
        ready(c)
        server.pending = 10 ** 6
        assert c.post("/api/jobs", json=paid(confirmed_cost_usd=None)).status_code == 402
        assert c.post("/api/jobs", json=paid(confirmed_cost_usd=0.001)).status_code == 402
        assert c.post("/api/jobs/batch", json={"jobs": [paid(), paid()]}).status_code == 400
        first = paid()
        job = c.post("/api/jobs", json=first).json()
        assert c.post("/api/jobs", json=first).json()["id"] == job["id"]  # bấm hai lần
        assert c.post("/api/jobs", json=paid()).status_code == 400
        end = time.time() + 5
        while not server.posts() and time.time() < end:
            time.sleep(0.02)
        assert len(server.posts()) == 1


def test_lost_answer_is_never_sent_again(apimax, server):
    server.create = ["drop"]
    with apimax() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=paid()).json()["id"])
        assert job["status"] == "failed" and job["cloud"]["charge"]["state"] == "unknown" and "APIMax" in job["error"]
        time.sleep(0.5)
        assert len(server.posts()) == 1
        assert c.post(f"/api/jobs/{job['id']}/retry", json={"request_id": "retry-000001"}).status_code == 402  # chạy lại vẫn phải đồng ý giá


def test_server_error_on_create_is_also_unknown(apimax, server):
    server.create = [(503, error("service_unavailable"))]
    with apimax() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=paid()).json()["id"])
        assert job["cloud"]["charge"]["state"] == "unknown" and len(server.posts()) == 1


def test_restart_while_sending_does_not_send(apimax, server, paths):
    with apimax() as c:
        ready(c)
    now = time.time()
    Database(paths.db).insert_job({"id": "a" * 32, "request_id": "cut-off-1", "provider": "apimax", "is_demo": False, "mode": "text_to_video", "prompt": "x", "ratio": "16:9",
                                   "duration": 4, "images": [], "options": {}, "status": "processing", "progress": 0, "est_cost_usd": COST, "created_at": now})
    Database(paths.db).update_job("a" * 32, submitted_at=now, cloud={"attempts": 1, "charge": {"state": "unknown"}})
    with apimax() as c:
        job = settled(c, "a" * 32)
        assert job["status"] == "failed" and server.posts() == []


def test_restart_keeps_following_a_sent_video(apimax, server):
    server.pending = 10 ** 6
    with apimax() as c:
        ready(c)
        job = c.post("/api/jobs", json=paid()).json()
        end = time.time() + 5
        while not c.get(f"/api/jobs/{job['id']}").json()["provider_job_id"] and time.time() < end:
            time.sleep(0.02)
    server.pending = 0
    with apimax() as c:
        assert settled(c, job["id"])["status"] == "completed" and len(server.posts()) == 1


def test_refused_or_failed_costs_nothing(apimax, server):
    server.create = [(403, error("insufficient_user_quota", f"quota {KEY}"))]
    with apimax() as c:
        ready(c)
        job = settled(c, c.post("/api/jobs", json=paid()).json()["id"])
        assert job["cloud"]["charge"]["state"] == "none" and "Số dư APIMax" in job["error"] and KEY not in json.dumps(job)
        server.result = "failed"
        job = settled(c, c.post("/api/jobs", json=paid()).json()["id"])
        assert job["status"] == "failed" and job["cloud"]["charge"]["state"] == "released" and job["charged_cost_usd"] == 0
        server.refund = False
        job = settled(c, c.post("/api/jobs", json=paid()).json()["id"])
        assert job["cloud"]["charge"]["state"] == "estimated" and "credit" in job["cloud"]["charge"]["note"]


def test_empty_wallet_sends_nothing(apimax, server):
    with apimax() as c:
        ready(c)
        server.credits = 0
        c.app.state.studio.providers["apimax"].balance = None
        assert c.post("/api/apimax/quote?duration=4").status_code == 400
        assert c.post("/api/jobs", json=paid()).status_code in (400, 423) and server.posts() == []


def test_customers_never_reach_it(shop):  # noqa: F811
    c = shop.customer(money=100000)
    for method, path in (("GET", ""), ("POST", "/refresh"), ("PUT", "/key"), ("DELETE", "/key"), ("POST", "/quote?duration=4")):
        assert c.request(method, f"/api/apimax{path}").status_code == 403
    pages = "".join(c.get(p).text for p in ("/app.html", "/khach.js", "/hangloat.js", "/demo.js", "/ui.js", "/lang.js", "/auth.js", "/styles.css", "/login.html", "/api/my", "/apimax.js", "/settings.js"))
    assert "apimax" not in pages.lower()
    assert shop.studio.db.get_job(c.post("/api/my/jobs", json=order()).json()["id"])["provider"] == "argolink"
    with pytest.raises(ProviderError, match="chưa mở cho khách"):
        shop.studio.clouds["apimax"].check_rules({"id": "x", "user_id": c.uid, "status": "waiting"}, 0.01)

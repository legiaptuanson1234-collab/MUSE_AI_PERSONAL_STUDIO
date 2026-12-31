"""APIMax, nguồn thứ hai chỉ chủ dùng, với máy chủ giả trên 127.0.0.1. Không bài nào gọi APIMax thật hay mất tiền."""
import json
import time

import pytest
from conftest import PNG, body
from fake_apimax import KEY, FakeApiMax, error
from test_accounts import OWNER, Shop, done, money_back, order, shop  # noqa: F401 - fixture
from test_argolink import ready as main_ready
from test_argolink import MemoryKeys, fake, keys, settled, studio, upload  # noqa: F401 - fixture

from app.db import Database
from app.providers.apimax import ApiMaxProvider
from app.providers.apimax_client import ApiMaxClient
from app.providers.argolink import ArgoLinkProvider
from app.providers.argolink_client import ArgoLinkClient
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


def test_one_picture_opens_the_video(apimax, server):
    """APIMax không có trường khung hình đầu: ảnh đi làm tham chiếu, kèm câu yêu cầu mở đầu theo ảnh."""
    with apimax() as c:
        ready(c)
        job = c.post("/api/jobs", json=paid(mode="image_to_video", images=[upload(c, PNG)], prompt="Cô gái ở ảnh 1 quay lại cười")).json()
        job = settled(c, job["id"])
        assert job["status"] == "completed" and job["mode"] == "image_to_video" and job["prompt"] == "Cô gái ở ảnh 1 quay lại cười"
        fields, files = server.read(server.posts()[0][2], server.posts()[0][3])
        assert fields["prompt"].startswith("Use image 1 as the opening frame") and fields["prompt"].endswith("Cô gái ở image 1 quay lại cười")
        assert [f[0] for f in files] == ["input_reference"]


@pytest.mark.parametrize("change", [{"mode": "image_to_video", "count": 2}, {"ratio": "21:9"}, {"mode": "reference_to_video"}])
def test_unsupported_is_refused_before_sending(apimax, server, change):
    with apimax() as c:
        ready(c)
        if count := change.get("count"):
            change = {"mode": change["mode"], "images": [upload(c, PNG + bytes([n])) for n in range(count)]}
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
    pages = "".join(c.get(p).text for p in ("/app.html", "/khach.js", "/hangloat.js", "/quytrinh.js", "/demo.js", "/ui.js", "/lang.js", "/auth.js", "/styles.css", "/login.html", "/api/my", "/apimax.js", "/settings.js"))
    assert "apimax" not in pages.lower()
    assert shop.studio.db.get_job(c.post("/api/my/jobs", json=order()).json()["id"])["provider"] == "argolink"
    with pytest.raises(ProviderError, match="chưa mở cho khách"):
        shop.studio.clouds["apimax"].check_rules({"id": "x", "user_id": c.uid, "status": "waiting"}, 0.01)


# --- Muse 2.0 Flash: khách dùng nguồn này khi chủ mở bán ------------------------------------------------------------

LITE = 4 * 200


@pytest.fixture
def both(make_client, paths, server, fake):  # noqa: F811
    """Hai nguồn cùng chạy, đã có tài khoản chủ và giá. Muse 2.0 Flash chưa mở bán."""
    keys = MemoryKeys()  # noqa: F811
    c = make_client(providers={**build_providers(paths), "argolink": ArgoLinkProvider(paths, keys, ArgoLinkClient(fake.url, timeout=3, create_timeout=3)),
                               "apimax": ApiMaxProvider(paths, keys, ApiMaxClient(server.url, timeout=3, create_timeout=3))})
    for runner in c.app.state.studio.clouds.values():
        runner.time_scale = 0.004
    with c:
        main_ready(c, test_mode=False)
        ready(c)
        assert c.post("/api/auth/setup", json=OWNER).status_code == 201
        assert c.put("/api/admin/shop", json={"price_vnd_per_second": 400}).status_code == 200
        yield Shop(c, fake)


def lite(**over):
    return order(**{"model": "lite", "confirmed_vnd": LITE, **over})


def sell(both, on=True):  # noqa: F811
    r = both.owner.put("/api/admin/shop", json={"lite_open": on})
    assert r.status_code == 200, r.text
    return r.json()


def test_closed_until_the_owner_opens_it(both, server):
    c = both.customer(money=10000)
    assert [m["name"] for m in c.get("/api/my").json()["models"]] == ["Muse 2.0 Plus"]
    assert c.post("/api/my/jobs", json=lite()).status_code == 503 and c.get("/api/my").json()["balance"] == 10000
    assert sell(both)["lite_problem"] is None
    assert [(m["name"], m["price_per_second"]) for m in c.get("/api/my").json()["models"]] == [("Muse 2.0 Plus", 400), ("Muse 2.0 Flash", 200)]
    sell(both, False)
    assert c.post("/api/my/jobs", json=lite()).status_code == 503 and server.posts() == []


def test_customer_pays_the_model_price_and_sees_only_its_shop_name(both, server):
    sell(both)
    c = both.customer(money=10000)
    assert c.post("/api/my/check", json={k: v for k, v in lite().items() if k not in ("request_id", "confirmed_vnd")}).json()["price"] == LITE
    assert c.post("/api/my/jobs", json=lite(confirmed_vnd=LITE - 1)).status_code == 409
    item = lite()
    job = c.post("/api/my/jobs", json=item).json()
    assert c.post("/api/my/jobs", json=item).json()["id"] == job["id"]
    job = done(c, job["id"])
    assert job["status"] == "completed" and (job["model"], job["model_name"], job["price_vnd"]) == ("lite", "Muse 2.0 Flash", LITE)
    assert c.get("/api/my").json()["balance"] == 10000 - LITE and len(server.posts()) == 1 and both.fake.posts() == []
    text = "".join(c.get(p).text for p in ("/api/my", "/api/my/jobs", f"/api/my/jobs/{job['id']}", "/api/my/wallet", "/api/my/tickets")).lower()
    assert not [w for w in ("apimax", "argolink", "credit", "0.00215", "usd", "task_") if w in text]


def test_flash_and_gifts_are_made_from_words_only(both, server):
    """Chủ chốt ngày 31/12/2026: ảnh người mẫu, ảnh sản phẩm chỉ dùng được với Plus."""
    sell(both)
    c = both.customer(money=10000)
    assert [m["files"] for m in c.get("/api/my").json()["models"]] == [True, False]
    name = c.post("/api/my/uploads", content=PNG).json()["name"]
    for body in (lite(mode="image_to_video", images=[name]), lite(mode="reference_to_video", images=[name]), order(free=True, confirmed_vnd=0, mode="image_to_video", images=[name])):
        r = c.post("/api/my/jobs", json=body)
        assert r.status_code == 422 and "mô tả" in r.json()["detail"]
    r = c.post("/api/my/bulk", json={"request_id": "loat-000002", "items": [{"prompt": "Mèo", "images": [name]}], "ratio": "9:16", "duration": 4, "model": "lite", "confirmed_vnd": LITE, "has_rights": True})
    assert r.status_code == 422 and c.get("/api/my").json()["balance"] == 10000 and server.posts() == []


def test_supplier_name_is_removed_from_refusals(both, server):
    sell(both)
    c = both.customer(money=10000)
    r = c.post("/api/my/jobs", json=lite(ratio="21:9"))
    assert r.status_code == 422 and "Muse 2.0 Flash" in r.text and "APIMax" not in r.text


def test_failed_video_is_refunded_and_unclear_one_waits(both, server):
    sell(both)
    c = both.customer(money=10000)
    server.result = "failed"
    job = done(c, c.post("/api/my/jobs", json=lite()).json()["id"])
    money_back(c, 10000)
    assert "model error" not in c.get(f"/api/my/jobs/{job['id']}").text
    server.create = ["drop"]
    job = done(c, c.post("/api/my/jobs", json=lite()).json()["id"])
    time.sleep(0.3)
    assert job["reason"]["code"] == "RO" and c.get("/api/my").json()["balance"] == 10000 - LITE and len(server.posts()) == 2
    assert both.owner.post(f"/api/admin/jobs/{job['id']}/refund").status_code == 200 and c.get("/api/my").json()["balance"] == 10000


def test_supplier_wallet_empty_charges_nobody(both, server):
    sell(both)
    c = both.customer(money=10000)
    server.credits = 0.005  # chưa đủ cho 4 giây
    both.studio.providers["apimax"].balance = None
    r = c.post("/api/my/jobs", json=lite())
    assert r.status_code == 503 and "APIMax" not in r.text and "credit" not in r.text and c.get("/api/my").json()["balance"] == 10000 and server.posts() == []


def test_bulk_and_parallel_videos(both, server):
    sell(both)
    assert both.owner.put("/api/admin/shop", json={"parallel_videos": 2}).status_code == 200
    c = both.customer(money=10000)
    made = c.post("/api/my/bulk", json={"request_id": "loat-000001", "items": [{"prompt": f"Mèo số {n}"} for n in range(4)], "ratio": "9:16", "duration": 4, "model": "lite", "confirmed_vnd": 4 * LITE})
    assert made.status_code == 201, made.text
    assert all(done(c, j["id"])["status"] == "completed" for j in made.json())
    assert len(server.posts()) == 4 and c.get("/api/my").json()["balance"] == 10000 - 4 * LITE


def test_price_and_margin_guards(both):
    put = lambda **k: both.owner.put("/api/admin/shop", json=k)  # noqa: E731
    assert put(lite_price_vnd=210).status_code == 422  # không ra token chẵn
    assert put(min_margin_percent=40).status_code == 200
    assert put(lite_price_vnd=50).status_code == 200  # chưa mở bán nên chưa xét
    assert put(lite_open=True).status_code == 422
    r = put(lite_price_vnd=200, lite_open=True)
    assert r.status_code == 200 and 70 < r.json()["lite_margin_percent"] < 73  # 1 - 0,00215 * 26300 / 200
    assert put(lite_price_vnd=50).status_code == 422


# --- Video tặng: chạy nguồn rẻ, khách thấy là Muse 2.0 ---------------------------------------------------------


def gifted(both):  # noqa: F811
    # Tặng dày hơn mức có lãi để thử cho nhanh, nên ghi thẳng, không qua chốt chặn lỗ của trang chủ.
    both.studio.db.save_settings({"free_every_vnd": 1600, "free_min_topup": 20000, "free_seconds": 5})
    c = both.customer()
    top = c.post("/api/my/topups", json={"amount": 20000}).json()
    assert both.owner.post(f"/api/admin/topups/{top['id']}", json={"received": 20000}).status_code == 200
    assert done(c, c.post("/api/my/jobs", json=order(confirmed_vnd=1600)).json()["id"])["model_name"] == "Muse 2.0 Plus"
    assert c.get("/api/my").json()["free"]["left"] == 1
    return c


def gift(**over):
    return order(free=True, confirmed_vnd=0, **over)


def test_gift_runs_on_the_cheap_source_and_reads_muse_2(both, server):
    c = gifted(both)  # Muse 2.0 Flash chưa mở bán
    before = len(both.fake.posts())
    job = done(c, c.post("/api/my/jobs", json=gift()).json()["id"])
    assert (job["status"], job["model"], job["model_name"], job["price_vnd"]) == ("completed", "main", "Muse 2.0", 0)
    assert len(server.posts()) == 1 and len(both.fake.posts()) == before
    assert both.studio.db.get_job(job["id"])["provider"] == "apimax"  # chủ vẫn thấy nguồn thật
    text = "".join(c.get(p).text for p in ("/api/my", "/api/my/jobs", f"/api/my/jobs/{job['id']}")).lower()
    assert "apimax" not in text and "gift" not in text
    assert c.post("/api/my/jobs", json=gift()).status_code == 409 and c.post("/api/my/jobs", json=lite()).status_code == 503


def test_failed_gift_comes_back(both, server):
    c = gifted(both)
    server.result = "failed"
    assert done(c, c.post("/api/my/jobs", json=gift()).json()["id"])["status"] == "failed"
    end = time.time() + 10
    while c.get("/api/my").json()["free"]["left"] != 1 and time.time() < end:
        time.sleep(0.03)
    assert c.get("/api/my").json()["free"]["left"] == 1


@pytest.mark.parametrize("why", ["off", "empty"])
def test_gift_never_moves_to_the_dear_source(both, server, why):
    c = gifted(both)
    before = len(both.fake.posts())
    if why == "off":
        both.owner.post("/api/providers/apimax/enabled", json={"enabled": False})
        assert c.get("/api/my").json()["free"]["ready"] is False
    else:
        server.credits = 0
        both.studio.providers["apimax"].balance = None
    r = c.post("/api/my/jobs", json=gift())
    assert r.status_code == 503 and "apimax" not in r.text.lower()
    assert c.get("/api/my").json()["free"]["left"] == 1 and server.posts() == [] and len(both.fake.posts()) == before


def test_any_length_up_to_the_limit_is_one_turn(both, server):
    c = gifted(both)
    both.studio.db.save_settings({"free_seconds": 15})
    both.owner.post("/api/providers/argolink/enabled", json={"enabled": False})  # nguồn chính tắt vẫn dùng được lượt tặng
    assert c.post("/api/my/jobs", json=gift(duration=16)).status_code == 422
    assert done(c, c.post("/api/my/jobs", json=gift(duration=15)).json()["id"])["status"] == "completed"
    assert c.get("/api/my").json()["free"]["used"] == 1 and json.loads(server.posts()[0][3])["seconds"] == 15


def test_margin_counts_gifts_at_the_cheap_price(both):
    offer = {"free_every_vnd": 25000, "free_min_topup": 100000, "free_seconds": 15}
    without = both.owner.put("/api/admin/shop", json={"free_every_vnd": 0}).json()["margin_percent"]
    s = both.owner.put("/api/admin/shop", json=offer).json()
    each = 100 * s["gift_cost_vnd"] * 15 / 25000
    assert s["gift_cost_vnd"] == s["lite_cost_vnd"] and without - s["margin_percent"] == pytest.approx(each)
    assert both.owner.put("/api/admin/shop", json={"free_seconds": 16}).status_code == 422
    both.studio.db.save_settings({"min_margin_percent": round(s["margin_percent"]) + 1})
    assert both.owner.put("/api/admin/shop", json=offer).status_code == 422

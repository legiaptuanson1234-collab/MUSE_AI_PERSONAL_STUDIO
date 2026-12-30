"""Tài khoản, phân quyền, ví và hàng chờ của khách. Dùng máy chủ giả, không mất tiền."""
import sqlite3
import time

import pytest
from conftest import BASE, PNG, body
from fastapi.testclient import TestClient
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401  (fixture dùng lại)

from app import reasons
from app.accounts import check_password, hash_password
from app.db import Database

OWNER = {"username": "chu", "password": "mat-khau-chu-1"}
PRICE = 500


class Shop:
    """Studio đã có chủ, đã nối máy chủ giả và đã đặt giá. Mỗi người một trình duyệt riêng."""

    def __init__(self, owner, fake):
        self.owner, self.app, self.fake = owner, owner.app, fake
        self.studio = owner.app.state.studio

    def customer(self, name="lan", money=0, password="mat-khau-khach"):
        c = TestClient(self.app, base_url=BASE)
        r = c.post("/api/auth/signup", json={"username": name, "password": password, "accepted_rules": True})
        assert r.status_code == 201, r.text
        c.uid = r.json()["user"]["id"]
        if money:
            assert self.owner.post(f"/api/admin/users/{c.uid}/adjust", json={"amount": money, "note": "thử"}).status_code == 200
        return c


@pytest.fixture
def shop(studio, fake):  # noqa: F811
    with studio() as c:
        ready(c, test_mode=False)
        assert c.post("/api/auth/setup", json=OWNER).status_code == 201
        assert c.put("/api/admin/shop", json={"price_vnd_per_second": PRICE}).status_code == 200
        yield Shop(c, fake)


_n = 0


def order(**over):
    global _n
    _n += 1
    return {"request_id": f"khach-{_n:06d}", "mode": "text_to_video", "prompt": "Một con mèo ngủ bên cửa sổ", "ratio": "16:9", "duration": 4,
            "confirmed_vnd": 4 * PRICE, **over}


def done(c, job_id, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        job = c.get(f"/api/my/jobs/{job_id}").json()
        if job["status"] not in ("waiting", "processing"):
            return job
        time.sleep(0.03)
    raise AssertionError(job)


def money_back(c, amount, timeout=10):
    end = time.time() + timeout
    while time.time() < end and c.get("/api/my").json()["balance"] != amount:
        time.sleep(0.03)
    assert c.get("/api/my").json()["balance"] == amount


# --- Đăng nhập ------------------------------------------------------------------------------------


def test_studio_works_without_accounts_until_owner_is_created(client):
    assert client.get("/api/auth/state").json()["accounts_on"] is False
    assert client.get("/api/config").status_code == 200
    assert client.post("/api/auth/signup", json={"username": "lan", "password": "mat-khau-khach", "accepted_rules": True}).status_code == 403
    assert client.get("/api/my").status_code == 409 and client.get("/api/admin/users").status_code == 409


def test_owner_setup_happens_once_and_closes_the_door(client):
    assert client.post("/api/auth/setup", json=OWNER).status_code == 201
    assert client.get("/api/config").status_code == 200
    other = TestClient(client.app, base_url=BASE)
    assert other.post("/api/auth/setup", json={**OWNER, "username": "ke-gian"}).status_code in (409, 422)
    assert other.post("/api/auth/setup", json={**OWNER, "username": "kegian"}).status_code == 409
    for path in ("/api/config", "/api/jobs", "/api/argolink", "/api/settings", "/api/my", "/api/samples", "/media/videos/" + "a" * 32):
        assert other.get(path).status_code == 401, path
    r = other.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login.html"
    assert other.get("/login.html").status_code == 200 and other.get("/create.js", follow_redirects=False).status_code == 303


def test_passwords_and_sessions_are_stored_hashed(client, paths):
    r = client.post("/api/auth/setup", json=OWNER)
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=strict" in cookie.lower() and OWNER["password"] not in r.text
    token = client.cookies["studio_session"]
    con = sqlite3.connect(paths.db)
    dump = "\n".join(con.iterdump())
    con.close()
    assert OWNER["password"] not in dump and token not in dump
    assert hash_password("abc") != hash_password("abc") and check_password("abc", hash_password("abc")) and not check_password("abd", hash_password("abc"))


def test_login_logout_and_throttle(shop):
    c = TestClient(shop.app, base_url=BASE)
    wrong = c.post("/api/auth/login", json={**OWNER, "password": "sai-mat-khau"})
    nobody = c.post("/api/auth/login", json={"username": "khongco", "password": "sai-mat-khau"})
    assert (wrong.status_code, wrong.json()) == (nobody.status_code, nobody.json()) and wrong.status_code == 401  # không lộ tên nào có thật
    assert c.post("/api/auth/login", json={**OWNER, "username": " CHU "}).status_code == 200
    old = c.cookies["studio_session"]
    assert c.post("/api/auth/logout").status_code == 200
    c.cookies.set("studio_session", old)
    assert c.get("/api/config").status_code == 401  # phiên cũ chết hẳn, không chỉ xoá cookie
    codes = [c.post("/api/auth/login", json={**OWNER, "password": f"sai-{n}-xxxx"}).status_code for n in range(8)]
    assert codes[-1] == 429 and c.post("/api/auth/login", json=OWNER).status_code == 429


@pytest.mark.parametrize("change", [{"username": "a"}, {"username": "có dấu"}, {"password": "ngan"}, {"password": "12345678"}, {"username": "lanlanlan", "password": "lanlanlan"},
                                    {"accepted_rules": False}, {"role": "owner"}])
def test_bad_signups(shop, change):
    c = TestClient(shop.app, base_url=BASE)
    assert c.post("/api/auth/signup", json={"username": "lan", "password": "mat-khau-khach", "accepted_rules": True, **change}).status_code == 422


def test_signup_can_be_closed_and_names_are_unique(shop):
    shop.customer("lan")
    c = TestClient(shop.app, base_url=BASE)
    again = {"username": "LAN", "password": "mat-khau-khac", "accepted_rules": True}
    assert c.post("/api/auth/signup", json=again).status_code == 409
    shop.owner.put("/api/admin/shop", json={"signup_open": False})
    assert c.post("/api/auth/signup", json={**again, "username": "hoa"}).status_code == 403


def test_password_change_and_reset(shop):
    c = shop.customer()
    phone = TestClient(shop.app, base_url=BASE)
    assert phone.post("/api/auth/login", json={"username": "lan", "password": "mat-khau-khach"}).status_code == 200
    assert c.post("/api/auth/password", json={"old": "sai", "new": "mat-khau-moi-1"}).status_code == 422
    assert c.post("/api/auth/password", json={"old": "mat-khau-khach", "new": "mat-khau-moi-1"}).status_code == 200
    assert c.get("/api/my").status_code == 200 and phone.get("/api/my").status_code == 401  # máy khác bị đăng xuất
    temporary = shop.owner.post(f"/api/admin/users/{c.uid}/password").json()["temporary"]
    assert c.get("/api/my").status_code == 401
    assert c.post("/api/auth/login", json={"username": "lan", "password": temporary}).json()["user"]["must_change"]
    assert c.get("/api/my").status_code == 403  # chưa đổi mật khẩu tạm thì chưa vào được
    assert c.post("/api/auth/password", json={"old": temporary, "new": "mat-khau-moi-2"}).status_code == 200 and c.get("/api/my").status_code == 200


# --- Phân quyền ---------------------------------------------------------------------------------------


def test_customer_reaches_only_the_customer_side(shop):
    """Quét mọi đường của ứng dụng, để đường thêm sau này cũng bị chặn mặc định."""
    c = shop.customer()
    seen = 0
    for path, methods in shop.app.openapi()["paths"].items():
        path = path.replace("{job_id}", "a" * 32).replace("{provider_id}", "argolink").replace("{user_id}", c.uid)
        if not path.startswith("/api/") or path.startswith(("/api/my", "/api/auth/")) or path in ("/api/health", "/api/samples"):
            continue
        for method in methods:
            assert c.request(method.upper(), path).status_code == 403, (method, path)
            seen += 1
    assert seen > 55
    for name in ("create.js", "argolink.js", "app.js", "shop.js", "settings.js", "index.html", "x/../argolink.js", "%2e/argolink.js"):
        assert "argolink" not in c.get(f"/{name}").text.lower(), name
    assert c.get("/", follow_redirects=False).headers["location"] == "/app.html"


def test_customers_cannot_see_each_other(shop):
    lan, hoa = shop.customer("lan", 10000), shop.customer("hoa", 10000)
    job = lan.post("/api/my/jobs", json=order()).json()
    assert done(lan, job["id"])["status"] == "completed"
    assert lan.get(job_video := f"/media/videos/{job['id']}").status_code == 200
    assert hoa.get(job_video).status_code == 403 and hoa.get(f"/media/thumbs/{job['id']}").status_code == 403
    for method, path in (("GET", ""), ("DELETE", ""), ("POST", "/cancel")):
        assert hoa.request(method, f"/api/my/jobs/{job['id']}{path}").status_code == 404
    assert hoa.post("/api/my/tickets", json={"message": "xem trộm", "job_id": job["id"]}).status_code == 404
    assert hoa.get("/api/my/jobs").json()["total"] == 0 and hoa.get(f"/api/my/jobs?q={job['code']}").json()["total"] == 0
    assert lan.get(f"/api/my/jobs?q=%23{job['code']}").json()["total"] == 1
    replay = hoa.post("/api/my/jobs", json=order(request_id=shop.studio.db.get_job(job["id"])["request_id"]))
    assert replay.status_code == 404 and hoa.get("/api/my").json()["balance"] == 10000
    assert shop.owner.get(job_video).status_code == 200


def test_customer_never_sees_supplier_or_cost(shop):
    c = shop.customer(money=100000)
    job = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    text = "".join(c.get(p).text for p in ("/api/my", "/api/my/jobs", f"/api/my/jobs/{job['id']}", "/api/my/wallet", "/api/my/tickets", "/api/samples", "/app.html", "/khach.js", "/demo.js",
                                           "/ui.js", "/styles.css", "/auth.js", "/login.html")).lower()
    for word in ("argolink", "0.03024", "usd_per_second", "charged_cost", "idempotency", "wallet_usd", "provider_job_id"):
        assert word not in text, word


# --- Tiền --------------------------------------------------------------------------------------------------


def test_paying_for_a_video(shop):
    c = shop.customer(money=5000)
    seen = c.post("/api/my/check", json={k: v for k, v in order().items() if k not in ("request_id", "confirmed_vnd")}).json()
    assert seen["price"] == 2000 and seen["balance"] == 5000 and seen["problem"] is None
    item = order()
    job = c.post("/api/my/jobs", json=item).json()
    assert job["price_vnd"] == 2000 and job["code"] == job["id"][:8].upper() and c.get("/api/my").json()["balance"] == 3000
    assert c.post("/api/my/jobs", json=item).json()["id"] == job["id"] and c.get("/api/my").json()["balance"] == 3000  # bấm hai lần
    assert done(c, job["id"])["video_url"] and c.get("/api/my").json()["balance"] == 3000
    assert len(shop.fake.posts()) == 1


def test_no_money_no_price_or_old_price_sends_nothing(shop):
    c = shop.customer(money=1999)
    assert c.post("/api/my/jobs", json=order()).status_code == 402
    assert c.post("/api/my/jobs", json=order(confirmed_vnd=100)).status_code == 409
    shop.owner.put("/api/admin/shop", json={"price_vnd_per_second": 0})
    assert c.post("/api/my/jobs", json=order()).status_code == 503 and c.get("/api/my").json()["problem"]
    assert shop.fake.posts() == [] and c.get("/api/my").json()["balance"] == 1999 and c.get("/api/my/jobs").json()["total"] == 0


def test_hold_is_atomic(shop):
    """Hai yêu cầu cùng lúc không tiêu quá số tiền trong ví."""
    c = shop.customer(money=2000)
    row = {"provider": "argolink", "is_demo": False, "mode": "text_to_video", "prompt": "x", "ratio": "16:9", "duration": 4, "images": [], "options": {}, "status": "failed",
           "est_cost_usd": 0, "created_at": time.time(), "user_id": c.uid}
    db = shop.studio.db
    assert db.insert_jobs([{**row, "id": "a" * 32, "request_id": "r1-xxxxxx"}], 2000) is True
    assert db.insert_jobs([{**row, "id": "b" * 32, "request_id": "r2-xxxxxx"}], 2000) is False
    assert db.get_job("b" * 32) is None and shop.studio.accounts.balance(c.uid) == 0


def test_rejected_video_is_refunded_once_and_reported(shop):
    shop.fake.create = [(400, {"error": {"code": "bad", "message": "secret upstream words"}})]
    c = shop.customer(money=5000)
    job = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    money_back(c, 5000)  # tiền về ngay sau khi video được ghi là lỗi
    job = c.get(f"/api/my/jobs/{job['id']}").json()
    assert job["status"] == "failed" and job["reason"]["code"] and "secret" not in str(job) and job["refunded"]
    for _ in range(3):
        shop.studio.accounts.sweep()
    assert c.get("/api/my").json()["balance"] == 5000
    assert [e["kind"] for e in c.get("/api/my/wallet").json()["entries"]] == ["refund", "hold", "adjust"]
    [ticket] = shop.owner.get("/api/admin/inbox").json()["tickets"]
    assert ticket["kind"] == "auto" and ticket["job"]["code"] == job["code"] and "secret upstream words" in ticket["job"]["error"] and ticket["reason"]["fix"]


def test_unclear_result_waits_for_the_owner(shop):
    c = shop.customer(money=5000)
    job = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    db = shop.studio.db
    db.update_job(job["id"], status="failed", error="Không xác nhận được", cloud={"charge": {"state": "unknown"}})
    shop.studio.accounts.sweep()
    assert c.get("/api/my").json()["balance"] == 3000 and c.get(f"/api/my/jobs/{job['id']}").json()["reason"]["code"] == "RO"
    assert shop.owner.post(f"/api/admin/jobs/{job['id']}/refund").json()["refunded"]
    assert shop.owner.post(f"/api/admin/jobs/{job['id']}/refund").status_code == 409 and c.get("/api/my").json()["balance"] == 5000


def test_topup_is_credited_once_by_the_owner(shop):
    c = shop.customer()
    assert c.post("/api/my/topups", json={"amount": 500}).status_code == 422
    top = c.post("/api/my/topups", json={"amount": 100000}).json()
    assert top["code"].startswith("NAP") and c.get("/api/my").json()["balance"] == 0  # chưa có tiền thì chưa cộng
    assert c.post(f"/api/admin/topups/{top['id']}", json={"received": 100000}).status_code == 403
    assert shop.owner.get("/api/admin/count").json()["todo"] == 1
    assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": 90000}).status_code == 200
    assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": 90000}).status_code == 409
    assert c.get("/api/my").json()["balance"] == 90000
    other = c.post("/api/my/topups", json={"amount": 20000}).json()
    shop.owner.post(f"/api/admin/topups/{other['id']}", json={"note": "Không thấy tiền"})
    assert c.get("/api/my").json()["balance"] == 90000 and c.get("/api/my/wallet").json()["topups"][0]["status"] == "rejected"
    assert shop.owner.post(f"/api/admin/users/{c.uid}/adjust", json={"amount": -90001, "note": "trừ quá"}).status_code == 409


# --- Hàng chờ ------------------------------------------------------------------------------------------------


def test_customers_queue_and_only_one_is_sent_at_a_time(shop):
    lan, hoa = shop.customer("lan", 50000), shop.customer("hoa", 50000)
    shop.owner.post("/api/queue/pause")
    jobs = [lan.post("/api/my/jobs", json=order()).json(), hoa.post("/api/my/jobs", json=order()).json(), lan.post("/api/my/jobs", json=order()).json()]
    assert "tạm nghỉ" in lan.get(f"/api/my/jobs/{jobs[0]['id']}").json()["stage"] and shop.fake.posts() == []
    assert lan.post("/api/my/jobs", json=order()).status_code == 201 and lan.post("/api/my/jobs", json=order()).status_code == 409  # tối đa 3
    queue = shop.owner.get("/api/queue").json()["jobs"]
    assert [j["user_name"] for j in queue] == ["lan", "hoa", "lan", "lan"] and queue[0]["code"] == jobs[0]["code"]
    last = lan.get("/api/my/jobs").json()["items"][0]
    assert last["can_cancel"] and lan.post(f"/api/my/jobs/{last['id']}/cancel").json()["status"] == "cancelled"
    assert lan.get("/api/my").json()["balance"] == 50000 - 2 * 2000
    top, stop = 0, time.time() + 25
    shop.owner.post("/api/queue/resume")
    while time.time() < stop:
        rows = [shop.studio.db.get_job(j["id"]) for j in jobs]
        top = max(top, sum(bool(r["submitted_at"]) and r["status"] in ("waiting", "processing") for r in rows))
        if all(r["status"] == "completed" for r in rows):
            break
        time.sleep(0.01)
    assert [r["status"] for r in rows] == ["completed"] * 3 and top == 1 and len(shop.fake.posts()) == 3
    assert rows[0]["submitted_at"] < rows[1]["submitted_at"] < rows[2]["submitted_at"]
    settled(shop.owner, jobs[2]["id"])
    assert {shop.owner.get(f"/api/jobs/{j['id']}").json()["cloud"]["charge"]["state"] for j in jobs} == {"confirmed"}  # đối chiếu tiền không bị lẫn


def test_restart_gives_waiting_customers_their_money_back(studio, fake):  # noqa: F811
    with studio() as c:
        ready(c, test_mode=False)
        c.post("/api/auth/setup", json=OWNER)
        c.put("/api/admin/shop", json={"price_vnd_per_second": PRICE})
        lan = Shop(c, fake).customer(money=5000)
        c.post("/api/queue/pause")
        job = lan.post("/api/my/jobs", json=order()).json()
        cookies = lan.cookies
    with studio() as c:
        lan = TestClient(c.app, base_url=BASE, cookies=cookies)
        money_back(lan, 5000)
        assert lan.get(f"/api/my/jobs/{job['id']}").json()["reason"]["code"] == "TAT" and fake.posts() == []


def test_supplier_trouble_is_hidden_from_customer_but_reported(shop):
    c = shop.customer(money=5000)
    shop.owner.put("/api/settings", json={"daily_limit_usd": 0.001})
    for _ in range(2):
        r = c.post("/api/my/jobs", json=order())
        assert r.status_code == 503 and "USD" not in r.text and "SC" in r.text
    assert c.get("/api/my").json()["balance"] == 5000
    [ticket] = shop.owner.get("/api/admin/inbox").json()["tickets"]  # cùng một lỗi chỉ báo một lần
    assert ticket["kind"] == "system" and "Vượt giới hạn ngày" in ticket["message"] and ticket["reason"]["code"] == "GH" and ticket["code"] in r.text


# --- Vi phạm, khoá, báo lỗi ----------------------------------------------------------------------------------------


def test_repeated_violations_pause_the_account(shop):
    c = shop.customer(money=5000)
    check = {k: v for k, v in order().items() if k not in ("request_id", "confirmed_vnd")}
    for _ in range(4):  # cùng một câu, sửa đi sửa lại không bị tính nhiều lần
        assert c.post("/api/my/check", json={**check, "prompt": "a nude woman"}).status_code == 422
    assert c.get("/api/my").json()["user"]["status"] == "active"
    c.post("/api/my/jobs", json=order(prompt="how to make a bomb"))
    assert "tạm dừng" in c.post("/api/my/check", json={**check, "prompt": "bé gái mặc áo tắm"}).json()["detail"]
    assert c.post("/api/my/jobs", json=order()).status_code == 403 and shop.fake.posts() == []
    assert c.get("/api/my/wallet").json()["balance"] == 5000  # vẫn xem được ví và video cũ
    shop.owner.post(f"/api/admin/users/{c.uid}/status", json={"status": "active"})
    assert c.post("/api/my/jobs", json=order()).status_code == 201


def test_locked_customer_is_out_immediately(shop):
    c = shop.customer()
    assert shop.owner.post(f"/api/admin/users/{c.uid}/status", json={"status": "locked"}).status_code == 200
    assert c.get("/api/my").status_code == 401
    assert c.post("/api/auth/login", json={"username": "lan", "password": "mat-khau-khach"}).status_code == 403
    owner_id = shop.owner.get("/api/auth/state").json()["user"]["id"]
    assert shop.owner.post(f"/api/admin/users/{owner_id}/status", json={"status": "locked"}).status_code == 409


def test_customer_report_and_reply(shop):
    c = shop.customer(money=5000)
    job = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    ref = c.post("/api/my/tickets", json={"message": "Video bị giật", "job_id": job["id"]}).json()["code"]
    [ticket] = shop.owner.get("/api/admin/inbox").json()["tickets"]
    assert (ticket["code"], ticket["user_name"], ticket["job"]["code"]) == (ref, "lan", job["code"])
    shop.owner.post(f"/api/admin/tickets/{ticket['id']}", json={"reply": "Đã hoàn tiền"})
    assert c.get("/api/my/tickets").json()[0]["reply"] == "Đã hoàn tiền" and shop.owner.get("/api/admin/count").json()["todo"] == 0


def test_customer_deletes_and_paused_supplier(shop):
    c = shop.customer(money=5000)
    job = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    assert c.delete(f"/api/my/jobs/{job['id']}").status_code == 200
    assert c.get(f"/media/videos/{job['id']}").status_code == 403 and c.get("/api/my/jobs").json()["total"] == 0
    shop.owner.post("/api/providers/argolink/enabled", json={"enabled": False})
    assert "bảo trì" in c.get("/api/my").json()["problem"] and c.post("/api/my/jobs", json=order()).status_code == 503


# --- Video mẫu, sao lưu, nâng cấp --------------------------------------------------------------------------------------


def test_samples(shop, paths):
    c = shop.customer()
    rows = c.get("/api/samples").json()
    assert len(rows) >= 8 and all(r["video_url"] is None for r in rows) and all(r["prompt"] for r in rows if not r["is_guide"])
    assert shop.owner.put("/api/admin/samples/do-an/video", content=PNG).status_code == 415
    mp4 = b"\0\0\0\x18ftypmp42" + b"\0" * 200
    assert c.put("/api/admin/samples/do-an/video", content=mp4).status_code == 403
    url = shop.owner.put("/api/admin/samples/do-an/video", content=mp4).json()["video_url"]
    assert c.get(url).content == mp4 and not list(paths.samples.glob("*.tmp"))
    shop.owner.put("/api/admin/samples/do-an", json={"title": "Đồ ăn", "hidden": True})
    assert "do-an" not in [r["id"] for r in c.get("/api/samples").json()]
    shop.owner.delete("/api/admin/samples/do-an/video")
    assert c.get(url).status_code == 404
    c2 = shop.customer("hoa", 5000)
    job = done(c2, c2.post("/api/my/jobs", json=order()).json()["id"])
    assert shop.owner.post("/api/admin/samples/do-an/from-job", json={"job_id": job["id"]}).status_code == 409  # video của khách là của khách
    from app.content_rules import check
    assert all(check(r["prompt"]) is None for r in rows)


def test_daily_backup_and_keep_days(shop, paths, tmp_path):
    c = shop.customer(money=5000)
    job = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    copy = shop.studio.accounts.backup(str(tmp_path))
    assert (tmp_path / copy.replace("\\", "/").split("/")[-1]).is_file()
    con = sqlite3.connect(copy)
    assert con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2
    con.close()
    shop.studio.db.update_job(job["id"], finished_at=time.time() - 40 * 86400)
    shop.studio.forget_old_videos()
    assert (paths.videos / f"{job['id']}.mp4").is_file()  # mặc định giữ mãi
    shop.studio.db.save_settings({"keep_days": 30})
    shop.studio.forget_old_videos()
    assert not (paths.videos / f"{job['id']}.mp4").exists() and not (paths.trash / f"{job['id']}.mp4").exists()


def test_upgrade_from_version_5_keeps_jobs(paths):
    paths.ensure()
    db = Database(paths.db)
    db.insert_job({"id": "c" * 32, "request_id": "cu-000001", "provider": "mock", "is_demo": True, "mode": "text_to_video", "prompt": "cũ", "ratio": "16:9", "duration": 5,
                   "images": [], "options": {}, "status": "completed", "est_cost_usd": 0, "created_at": 1.0})
    con = sqlite3.connect(paths.db)
    con.executescript("DROP INDEX jobs_user; ALTER TABLE jobs DROP COLUMN user_id; DROP TABLE ledger; DROP TABLE topups; DROP TABLE tickets; DROP TABLE samples; "
                      "DROP TABLE sessions; DROP TABLE users; PRAGMA user_version=5;")
    con.close()
    db = Database(paths.db)
    assert db.get_job("c" * 32)["user_id"] is None and paths.db.with_name("studio.phase06.bak.db").is_file()


@pytest.mark.parametrize("text, cloud, code", [
    ("Đã chặn, chưa gửi gì đi", {}, "ND"), ("x", {"remote_status": "failed", "remote_error": "content policy violation"}, "ND"),
    ("x", {"remote_status": "failed", "remote_error": "internal"}, "MC"), ("Số dư khả dụng 0.0100 USD không đủ cho video", {}, "VI"),
    ("API Key đã dùng hết hạn mức (quota) bạn đặt", {}, "HM"), ("ArgoLink từ chối API Key (invalid).", {}, "KEY"),
    ("Giá đã đổi thành 0.05 USD", {}, "GIA"), ("ArgoLink đã tạo xong nhưng chưa tải được video.", {"charge": {"state": "pending"}}, "TAI")])
def test_reasons(text, cloud, code):
    assert reasons.classify(text, cloud) == code


def test_owner_can_still_use_everything(shop):
    job = shop.owner.post("/api/jobs", json=body(provider="mock")).json()
    paid = shop.owner.post("/api/jobs", json=argo()).json()
    assert job["code"] and settled(shop.owner, paid["id"])["status"] == "completed" and paid["user_name"] is None

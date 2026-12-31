"""Trang Thống kê: tách khách và chủ, tính tiền, so kỳ trước, bảng tải về. Máy chủ giả, không mất tiền."""
import csv
import io
import time
from types import SimpleNamespace

import pytest
from test_accounts import OWNER, PRICE, Shop, done, order, shop  # noqa: F401 - fixture
from test_argolink import argo, fake, keys, settled, studio  # noqa: F401 - fixture

from app import stats


def look(c, **q):
    r = c.get("/api/statistics", params=q)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def busy(shop):
    """Khách: một video xong, một video lỗi. Chủ: một ở Studio, một ở trang khách."""
    lan = shop.customer("lan", 20_000)
    good = done(lan, lan.post("/api/my/jobs", json=order()).json()["id"])
    assert good["status"] == "completed"
    mine = settled(shop.owner, shop.owner.post("/api/jobs", json=argo()).json()["id"])
    assert mine["status"] == "completed"
    shop.owner.post(f"/api/admin/users/{shop.owner.get('/api/my').json()['user']['id']}/adjust", json={"amount": 20_000, "note": "thử"})
    r = shop.owner.post("/api/my/jobs", json=order())
    assert r.status_code == 201, r.text
    through_shop = done(shop.owner, r.json()["id"])
    with shop.studio.db.connect() as con:  # video lỗi đã hoàn tiền: ghi thẳng để không phụ thuộc máy chủ giả
        con.execute("INSERT INTO jobs (id, request_id, provider, is_demo, mode, prompt, ratio, duration, status, error, est_cost_usd, created_at, finished_at, user_id) "
                    "VALUES (?, 'loi-000001', 'argolink', 0, 'text_to_video', '=1+1', '16:9', 4, 'failed', 'Mất kết nối', 0, ?, ?, ?)", ("f" * 32, time.time(), time.time(), lan.uid))
        con.executemany("INSERT INTO ledger (user_id, amount, kind, job_id, created_at) VALUES (?, ?, ?, ?, ?)",
                        [(lan.uid, -2000, "hold", "f" * 32, time.time()), (lan.uid, 2000, "refund", "f" * 32, time.time())])
    shop.lan, shop.good, shop.mine, shop.through = lan, good["id"], mine["id"], through_shop["id"]
    return shop


def test_customers_and_owner_are_separate(busy):
    s = look(busy.owner)
    a, b = s["sides"]["customers"], s["sides"]["mine"]
    assert (a["total"], a["completed"], a["failed"], a["success_percent"]) == (2, 1, 1, 50.0)
    assert (b["total"], b["completed"], b["failed"]) == (2, 2, 0)  # chủ đặt ở trang khách vẫn là của chủ
    assert s["now"]["total"] == 4 and s["now"]["wait_seconds"] > 0
    assert a["revenue_vnd"] == 4 * PRICE and b["revenue_vnd"] == 0  # video lỗi đã hoàn nên không tính
    assert a["cost_vnd"] > 0 and a["profit_vnd"] == pytest.approx(a["revenue_vnd"] - a["cost_vnd"])
    assert s["now"]["profit_vnd"] == pytest.approx(a["profit_vnd"])  # tiền gốc của chủ không trừ vào lãi bán hàng
    assert [(c["name"], c["total"], c["failed"]) for c in s["by_customer"]] == [("lan", 2, 1)]
    assert [(r["code"], r["count"], r["customers"], r["mine"]) for r in s["reasons"]] == [("MANG", 1, 1, 0)]
    [day] = s["daily"]
    assert (day["total"], day["customers"], day["mine"], day["failed"]) == (4, 2, 2, 1)
    mine = look(busy.owner, who="mine")
    assert mine["now"]["total"] == 2 and mine["by_customer"] == [] and mine["reasons"] == []


def test_periods_and_previous_period(busy, monkeypatch):
    noon = stats.day_start() + 43200
    monkeypatch.setattr(stats, "time", SimpleNamespace(time=lambda: noon, strftime=time.strftime, localtime=time.localtime))
    with busy.studio.db.connect() as con:
        con.execute("UPDATE jobs SET created_at = ?, finished_at = ?", (noon - 600, noon - 300))
        con.execute("UPDATE jobs SET created_at = ? WHERE id = ?", (noon - 86400 - 3600, busy.good))   # hôm qua, trước giờ này
        con.execute("UPDATE jobs SET created_at = ? WHERE id = ?", (noon - 86400 + 3600, busy.mine))   # hôm qua, sau giờ này
    today = look(busy.owner, days=1)
    assert today["now"]["total"] == 2 and today["before"]["total"] == 1
    week = look(busy.owner, days=7)
    assert week["now"]["total"] == 4 and week["before"]["total"] == 0 and len(week["daily"]) == 2


def test_list_filters_and_table(busy):
    get = lambda **q: busy.owner.get("/api/statistics/videos", params=q).json()
    assert get()["total"] == 4 and get(who="mine")["total"] == 2 and get(status="failed")["items"][0]["reason"]["code"] == "MANG"
    page = get(limit=1, offset=1)
    assert len(page["items"]) == 1 and page["total"] == 4
    names = {i["id"]: (i["who"], i["user_name"]) for i in get()["items"]}
    assert names[busy.good] == ("customers", "lan") and names[busy.mine] == ("mine", None) and names[busy.through] == ("mine", None)
    r = busy.owner.get("/api/statistics/table.csv", params={"who": "customers"})
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert r.content.startswith(b"\xef\xbb\xbf") and "attachment" in r.headers["content-disposition"] and len(rows) == 3
    assert "'=1+1" in [row[-1] for row in rows]  # chữ khách nhập không chạy như công thức
    assert busy.owner.get("/api/statistics?days=0").status_code == 422 and busy.owner.get("/api/statistics?who=ai").status_code == 422


def test_running_video_is_not_revenue_and_unclear_cost_is_told(busy, monkeypatch):
    with busy.studio.db.connect() as con:
        con.execute("UPDATE jobs SET cloud = ? WHERE id = ?", ('{"charge": {"state": "unknown"}}', busy.good))
    s = look(busy.owner)
    assert s["now"]["unclear"] == 1
    [job] = [j for j in stats.load(busy.studio.db, 0) if j["id"] == busy.good]
    assert job["revenue_vnd"] == 4 * PRICE
    monkeypatch.setattr(stats, "ACTIVE", ("completed",))  # coi như chưa xong: tiền mới giữ, chưa phải doanh thu
    [job] = [j for j in stats.load(busy.studio.db, 0) if j["id"] == busy.good]
    assert job["revenue_vnd"] == 0 and not job["unclear"]


def test_only_owner_sees_it_and_empty_studio_works(shop, make_client):
    lan = shop.customer("lan")
    for path in ("", "/videos", "/table.csv"):
        assert lan.get(f"/api/statistics{path}").status_code == 403
    s = look(shop.owner)
    assert s["now"]["total"] == 0 and s["now"]["success_percent"] is None and s["daily"] == []


def test_works_before_owner_account(client):
    assert look(client)["now"]["total"] == 0


def test_queue_marks_owner_jobs(busy):
    job = busy.owner.get(f"/api/jobs/{busy.good}").json()
    assert job["mine"] is False and busy.owner.get(f"/api/jobs/{busy.mine}").json()["mine"] and busy.owner.get(f"/api/jobs/{busy.through}").json()["mine"]

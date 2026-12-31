"""Nhà cung cấp nhận ít video cùng lúc hơn mức Studio gửi: video dư phải nằm chờ, không được hỏng. Dùng máy chủ giả."""
import time

from app import cloud
from test_accounts import PRICE, order, shop  # noqa: F401
from test_argolink import fake, keys, studio  # noqa: F401

FULL = (429, {"error": {"code": "user_concurrency_limit", "message": "too many"}})


def limit(fake, cap):  # noqa: F811
    """Máy chủ giả chỉ nhận cap video chưa xong. Trả về sổ ghi số video chạy cùng lúc và số lần từ chối."""
    real, seen = fake.make, {"peak": 0, "refused": 0}

    def make(h, data, idem):
        running = sum(not j["settled"] for j in fake.jobs.values())
        if running >= cap:
            seen["refused"] += 1
            return h.reply(*FULL)
        real(h, data, idem)
        seen["peak"] = max(seen["peak"], running + 1)

    fake.make = make
    return seen


def run(shop, seconds=60):  # noqa: F811
    shop.studio.db.save_settings({"queue_paused": False})
    shop.studio.cloud.wake()
    end = time.time() + seconds
    while time.time() < end and shop.studio.db.active_jobs():
        time.sleep(.1)
    with shop.studio.db.connect() as con:
        return dict(con.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status").fetchall())


def crowd(shop, people, each):  # noqa: F811
    shop.fake.available = 1000
    shop.studio.db.save_settings({"daily_limit_usd": 1000, "monthly_limit_usd": 1000, "queue_paused": True})
    shop.owner.put("/api/admin/shop", json={"parallel_videos": 5, "max_active_per_user": each})
    who = [shop.customer(f"khach{i}", 50000) for i in range(people)]
    for c in who:
        for _ in range(each):
            assert c.post("/api/my/jobs", json=order()).status_code == 201
    return who


def test_videos_over_the_suppliers_limit_wait_their_turn(shop):  # noqa: F811
    who, seen = crowd(shop, 4, 3), limit(shop.fake, 2)
    assert run(shop) == {"completed": 12}
    assert seen["peak"] == 2 and seen["refused"] >= 1
    assert seen["refused"] < 12  # học được mức của họ, không gửi dồn rồi bị từ chối liên tục
    assert {c.get("/api/my").json()["balance"] for c in who} == {50000 - 3 * 4 * PRICE}


def test_a_video_refused_for_too_long_is_refunded(shop, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cloud, "BUSY_LIMIT", 60)
    [c], _ = crowd(shop, 1, 1), limit(shop.fake, 0)
    assert run(shop) == {"failed": 1}
    assert c.get("/api/my").json()["balance"] == 50000


def test_a_waiting_video_can_still_be_cancelled(shop):  # noqa: F811
    [c], seen = crowd(shop, 1, 1), limit(shop.fake, 0)
    shop.studio.db.save_settings({"queue_paused": False})
    shop.studio.cloud.wake()
    end = time.time() + 20
    while time.time() < end and not seen["refused"]:
        time.sleep(.05)
    shop.studio.db.save_settings({"queue_paused": True})  # không gửi lại nữa trong lúc đang xem
    time.sleep(.5)
    [job] = c.get("/api/my/jobs").json()["items"]
    assert job["status"] == "waiting" and job["can_cancel"] and "argolink" not in str(job).lower()
    assert c.post(f"/api/my/jobs/{job['id']}/cancel").status_code == 200
    assert c.get("/api/my").json()["balance"] == 50000

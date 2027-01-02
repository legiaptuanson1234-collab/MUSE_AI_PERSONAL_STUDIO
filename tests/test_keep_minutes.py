"""Hạn giữ tính bằng phút cho video của khách, và hạn riêng cho video làm ở trang Quy trình."""
import time

from app import service

from test_accounts import done, order, shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401


def made(c, **extra):
    return done(c, c.post("/api/my/jobs", json=order(**extra)).json()["id"])


def put(shop, **body):  # noqa: F811
    r = shop.owner.put("/api/admin/shop", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def ago(shop, job, minutes):  # noqa: F811
    shop.studio.db.update_job(job["id"], finished_at=time.time() - minutes * 60)


def on_disk(paths, job):
    return any((folder / f"{job['id']}.mp4").exists() for folder in (paths.videos, paths.trash))


def left(c, job):
    return c.get(f"/api/my/jobs/{job['id']}").json()["keep_until"] - time.time()


def old_setting(shop):  # noqa: F811
    """Như đã bật từ lâu: không còn phần giữ thêm cho video có sẵn."""
    shop.studio.db.save_settings({"keep_since": 1, "keep_grace": 0})


def test_only_one_period_counts(shop):  # noqa: F811
    for odd in (1, 4, -2, 2.5):
        assert shop.owner.put("/api/admin/shop", json={"keep_minutes": odd}).status_code == 422
    now = put(shop, keep_days=7)
    assert (now["keep_days"], now["keep_minutes"]) == (7, 0)
    now = put(shop, keep_minutes=3)
    assert (now["keep_days"], now["keep_minutes"]) == (0, 3)
    now = put(shop, keep_days=1)
    assert (now["keep_days"], now["keep_minutes"]) == (1, 0)
    now = put(shop, keep_days=0, keep_minutes=0)
    assert (now["keep_days"], now["keep_minutes"]) == (0, 0)


def test_video_goes_after_the_minutes_and_money_stays(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    put(shop, keep_minutes=2)
    fresh, old = made(c), made(c)
    assert 100 < left(c, fresh) <= 120 and c.get("/api/my").json()["keep_minutes"] == 2
    old_setting(shop)
    ago(shop, old, 2.1)
    ago(shop, fresh, 1.5)
    paid = shop.studio.accounts.balance(c.uid)
    shop.studio.forget_old_videos()
    assert [on_disk(paths, j) for j in (fresh, old)] == [True, False]
    assert c.get(f"/api/my/jobs/{old['id']}").status_code == 404 and shop.studio.accounts.balance(c.uid) == paid


def test_videos_made_before_get_a_day(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    job = made(c)
    ago(shop, job, 60 * 24 * 40)
    put(shop, keep_minutes=2)
    assert abs(left(c, job) - 86400) < 30
    put(shop, keep_minutes=5)
    put(shop, keep_minutes=3)  # rút ngắn lần nữa không lấy mất phần đã hứa
    assert abs(left(c, job) - 86400) < 30
    shop.studio.forget_old_videos()
    assert on_disk(paths, job)
    assert left(c, made(c)) <= 180  # video mới theo hạn mới


def test_workflow_scene_waits_for_the_next_one(shop, paths):  # noqa: F811
    c = shop.customer(money=40000)
    put(shop, keep_minutes=2, flow_keep_minutes=30)
    old_setting(shop)
    one, plain = made(c, flow=True), made(c)
    db = shop.studio.db
    assert db.get_job(one["id"])["options"]["flow"] is True and "flow" not in db.get_job(plain["id"])["options"]
    for job in (one, plain):
        ago(shop, job, 300)
    db.save_settings({"queue_paused": True})
    two = c.post("/api/my/jobs", json=order(flow=True)).json()
    db.update_job(two["id"], status="processing")  # cảnh sau đang chạy
    seen = c.get(f"/api/my/jobs/{one['id']}").json()
    assert seen["keep_flow"] is True and seen["keep_until"] is None
    shop.studio.forget_old_videos()
    assert on_disk(paths, one) and not on_disk(paths, plain)

    db.update_job(two["id"], status="failed", finished_at=time.time() - 29 * 60)  # cảnh sau lỗi: vẫn còn thời gian chạy lại
    assert 30 < left(c, one) <= 60 and c.get(f"/api/my/jobs/{one['id']}").json()["keep_flow"] is False
    shop.studio.forget_old_videos()
    assert on_disk(paths, one)
    db.update_job(two["id"], finished_at=time.time() - 31 * 60)
    shop.studio.forget_old_videos()
    assert not on_disk(paths, one)


def test_one_customer_does_not_hold_another(shop, paths):  # noqa: F811
    a, b = shop.customer("khach_a", money=20000), shop.customer("khach_b", money=20000)
    put(shop, keep_minutes=2, flow_keep_minutes=15)
    old_setting(shop)
    job = made(a, flow=True)
    made(b, flow=True)
    ago(shop, job, 16)
    shop.studio.forget_old_videos()
    assert not on_disk(paths, job)


def test_workflow_never_shorter_than_normal(shop):  # noqa: F811
    c = shop.customer(money=20000)
    put(shop, keep_minutes=180, flow_keep_minutes=15)
    assert left(c, made(c, flow=True)) > 170 * 60


def test_owner_videos_stay(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    job = made(c)
    with shop.studio.db.connect() as con:
        con.execute("UPDATE jobs SET user_id = ? WHERE id = ?", (shop.studio.accounts.owner_id(), job["id"]))
    put(shop, keep_minutes=2)
    old_setting(shop)
    ago(shop, job, 9999)
    shop.studio.forget_old_videos()
    assert on_disk(paths, job) and shop.owner.get("/api/my").json()["keep_minutes"] == 0


def test_cleaner_runs_by_itself(shop, paths, monkeypatch):  # noqa: F811
    monkeypatch.setattr(service, "KEEP_TICK", .05)
    shop.studio._stop.set()
    if shop.studio._keeper:
        shop.studio._keeper.join(timeout=10)
    shop.studio._stop.clear()
    import threading
    shop.studio._keeper = threading.Thread(target=shop.studio._keep_house, daemon=True)
    shop.studio._keeper.start()
    c = shop.customer(money=20000)
    put(shop, keep_minutes=2)
    old_setting(shop)
    job = made(c)
    assert on_disk(paths, job)
    ago(shop, job, 3)
    end = time.time() + 5
    while on_disk(paths, job) and time.time() < end:
        time.sleep(.05)
    assert not on_disk(paths, job)

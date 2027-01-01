"""Video của khách chỉ nằm trên máy chủ trong thời gian ngắn rồi tự xoá. Video của chủ không bị đụng tới."""
import json
import time
import uuid

from test_accounts import done, order, shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

DAY = 86400


def made(shop, c):  # noqa: F811
    return done(c, c.post("/api/my/jobs", json=order()).json()["id"])


def age(shop, job, days):  # noqa: F811
    shop.studio.db.update_job(job["id"], finished_at=time.time() - days * DAY)


def on_disk(paths, job):
    return any((folder / f"{job['id']}.mp4").exists() for folder in (paths.videos, paths.trash))


def test_one_day_is_allowed_and_odd_values_are_not(shop):  # noqa: F811
    assert shop.owner.put("/api/admin/shop", json={"keep_days": 2}).status_code == 422
    for days in (1, 3):
        assert shop.owner.put("/api/admin/shop", json={"keep_days": days}).json()["keep_days"] == days


def test_videos_made_before_turning_on_get_a_full_period(shop, paths):  # noqa: F811
    c = shop.customer(money=5000)
    job = made(shop, c)
    age(shop, job, 40)
    assert c.get("/api/my").json()["keep_days"] == 0 and c.get(f"/api/my/jobs/{job['id']}").json()["keep_until"] is None
    shop.owner.put("/api/admin/shop", json={"keep_days": 1})
    assert c.get("/api/my").json()["keep_days"] == 1
    assert abs(c.get(f"/api/my/jobs/{job['id']}").json()["keep_until"] - time.time() - DAY) < 30
    shop.studio.forget_old_videos()
    assert on_disk(paths, job)
    shop.studio.db.save_settings({"keep_since": time.time() - 1.1 * DAY})
    shop.studio.forget_old_videos()
    assert not on_disk(paths, job) and c.get(f"/api/my/jobs/{job['id']}").status_code == 404


def test_longer_period_does_not_restart_the_clock(shop):  # noqa: F811
    shop.owner.put("/api/admin/shop", json={"keep_days": 3})
    shop.studio.db.save_settings({"keep_since": 5})
    shop.owner.put("/api/admin/shop", json={"keep_days": 7})
    assert shop.studio.db.settings()["keep_since"] == 5
    shop.owner.put("/api/admin/shop", json={"keep_days": 1})
    assert time.time() - shop.studio.db.settings()["keep_since"] < 30


def test_only_old_customer_videos_go(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    old, fresh, binned, own = (made(shop, c) for _ in range(4))
    c.delete(f"/api/my/jobs/{binned['id']}")
    assert on_disk(paths, binned)
    with shop.studio.db.connect() as con:
        con.execute("UPDATE jobs SET user_id = ? WHERE id = ?", (shop.studio.accounts.owner_id(), own["id"]))
    for job in (old, binned, own):
        age(shop, job, 2)
    paid = shop.studio.accounts.balance(c.uid)
    shop.studio.db.save_settings({"keep_days": 1})
    shop.studio.forget_old_videos()
    assert [on_disk(paths, j) for j in (old, fresh, binned, own)] == [False, True, False, True]
    assert shop.studio.keep_until(shop.studio.db.get_job(own["id"])) is None
    assert shop.studio.accounts.balance(c.uid) == paid  # xoá file không đụng tới tiền


def test_uploaded_sample_video_goes_unless_still_used(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    alone, shared, saved = (f"{uuid.uuid4().hex}.mp4" for _ in range(3))
    for name in (alone, shared, saved):
        (paths.uploads / name).write_bytes(b"x")
    old, fresh = made(shop, c), made(shop, c)
    db = shop.studio.db
    db.update_job(old["id"], options={**db.get_job(old["id"])["options"], "ref_videos": [alone, shared, saved]})
    db.update_job(fresh["id"], options={**db.get_job(fresh["id"])["options"], "ref_videos": [shared]})
    folder = paths.flows / "khach" / c.uid
    folder.mkdir(parents=True)
    (folder / f"{'a' * 32}.json").write_text(json.dumps({"graph": {"nodes": [{"file": {"name": saved}}]}}), encoding="utf-8")
    age(shop, old, 2)
    db.save_settings({"keep_days": 1})
    shop.studio.forget_old_videos()
    assert [(paths.uploads / n).exists() for n in (alone, shared, saved)] == [False, True, True]

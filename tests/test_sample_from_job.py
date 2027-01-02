"""Chủ đưa video đã tạo thành mẫu: khách nhận đúng cách tạo, và chỉ nhận file khi chủ cho."""
import time

import pytest

from conftest import PNG
from test_accounts import done, order, shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

URL = "/api/admin/samples"


def film(shop, **more):  # noqa: F811
    job = shop.owner.post("/api/jobs", json=argo(**more))
    assert job.status_code == 201, job.text
    end = time.time() + 20
    while time.time() < end:
        row = shop.owner.get(f"/api/jobs/{job.json()['id']}").json()
        if row["status"] == "completed":
            return row
        assert row["status"] != "failed", row["error"]
        time.sleep(.05)
    raise AssertionError("tạo quá lâu")


def add(shop, job, **more):  # noqa: F811
    return shop.owner.post(f"{URL}/from-job", json={"job_id": job["id"], "title": "Mẫu mới", "prompt": "Người ở ảnh 1 mỉm cười", "ratio": "9:16", **more})


def seen(c, sample_id):
    return next((s for s in c.get("/api/samples").json() if s["id"] == sample_id), None)


def test_words_only_video_becomes_a_ready_sample(shop, paths):  # noqa: F811
    c, job = shop.customer(), film(shop)
    made = add(shop, job, note="Ngắn", prompt="Một con mèo ngủ")
    assert made.status_code == 201, made.text
    s = seen(c, made.json()["id"])
    assert c.get("/api/samples").json()[0] == s and (s["title"], s["note"], s["prompt"], s["ratio"], s["duration"]) == ("Mẫu mới", "Ngắn", "Một con mèo ngủ", "9:16", job["duration"])
    assert s["setup"] == {"mode": "text_to_video", "model": "main", "audio": True, "share": False, "need": {"image": 0, "video": 0, "audio": 0}, "files": []}
    assert c.get(s["video_url"]).content == (paths.videos / f"{job['id']}.mp4").read_bytes()
    assert not any(word in c.get("/api/samples").text.lower() for word in ("argolink", "apimax", job["id"]))
    shop.owner.delete(f"/api/jobs/{job['id']}")
    assert c.get(s["video_url"]).status_code == 200  # xoá video gốc thì mẫu vẫn còn


def test_files_are_given_only_when_the_owner_says_so(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    image = shop.owner.post("/api/uploads?reference=true", content=PNG).json()["name"]
    job = film(shop, mode="reference_to_video", images=[image])
    s = add(shop, job).json()
    mine = seen(c, s["id"])["setup"]
    assert (mine["mode"], mine["need"]["image"], mine["files"]) == ("reference_to_video", 1, []) and image not in c.get("/api/samples").text
    body = {"title": "Mẫu mới", "prompt": "Người ở ảnh 1 mỉm cười", "duration": job["duration"]}
    shop.owner.put(f"{URL}/{s['id']}", json={**body, "share_files": True})
    given = seen(c, s["id"])["setup"]
    assert given["files"] == [{"name": image, "type": "image"}]
    made = c.post("/api/my/jobs", json=order(mode=given["mode"], images=[image]))
    assert made.status_code == 201 and done(c, made.json()["id"])["status"] == "completed"  # khách dùng được ngay
    shop.owner.put(f"{URL}/{s['id']}", json={**body, "title": "Tên khác"})
    assert seen(c, s["id"])["setup"]["share"] is True  # sửa tên không làm mất lựa chọn
    (paths.uploads / image).unlink()
    assert seen(c, s["id"])["setup"]["files"] == []


def test_hidden_edited_and_deleted(shop, paths):  # noqa: F811
    c, job = shop.customer(), film(shop)
    s = add(shop, job, hidden=True).json()
    assert seen(c, s["id"]) is None and seen(shop.owner, s["id"])["hidden"] is True
    assert c.delete(f"{URL}/{s['id']}").status_code == 403 and shop.owner.delete(f"{URL}/{s['id']}").status_code == 200
    assert seen(shop.owner, s["id"]) is None and not (paths.samples / f"{s['id']}.mp4").exists() and (paths.videos / f"{job['id']}.mp4").exists()
    assert shop.owner.delete(f"{URL}/huong-dan").status_code == 409 and shop.owner.delete(f"{URL}/{s['id']}").status_code == 404


def test_refused(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    theirs = done(c, c.post("/api/my/jobs", json=order()).json()["id"])
    before = len(shop.owner.get("/api/samples").json())
    assert add(shop, theirs).status_code == 409  # video của khách là của khách
    job = film(shop)
    assert c.post(f"{URL}/from-job", json={"job_id": job["id"], "title": "a", "prompt": "b", "ratio": "9:16"}).status_code == 403
    assert add(shop, job, title=" ").status_code == 422 and add(shop, job, prompt="").status_code == 422
    from test_content_rules import bad
    assert add(shop, job, prompt=next(iter(bad.values()))[0]).status_code == 422
    assert len(shop.owner.get("/api/samples").json()) == before and not list(paths.samples.glob("*"))


@pytest.mark.parametrize("setting", [{"keep_minutes": 2}, {"keep_days": 1}])
def test_owner_videos_are_never_removed_by_the_timer(shop, paths, setting):  # noqa: F811
    c = shop.customer(money=20000)
    theirs, mine, flow = done(c, c.post("/api/my/jobs", json=order()).json()["id"]), film(shop), film(shop)
    old = time.time() - 400 * 86400
    assert shop.owner.put("/api/admin/shop", json=setting).status_code == 200
    shop.studio.db.save_settings({"keep_since": 1, "keep_grace": 0})
    for job in (theirs, mine, flow):
        shop.studio.db.update_job(job["id"], finished_at=old)
    shop.studio.forget_old_videos()
    assert [(paths.videos / f"{j['id']}.mp4").exists() for j in (theirs, mine, flow)] == [False, True, True]
    assert shop.owner.get(f"/api/jobs/{mine['id']}").json()["video_url"]

"""Tạo hàng loạt cho khách: giữ tiền một lần, hoàn riêng từng video, chia lượt, chạy song song. Dùng máy chủ giả."""
import time

from conftest import PNG
from test_accounts import PRICE, done, money_back, order, shop  # noqa: F401
from test_argolink import fake, keys, studio  # noqa: F401

EACH = 4 * PRICE
_n = 0


def batch(count, **over):
    global _n
    _n += 1
    return {"request_id": f"loat-{_n:06d}", "items": [{"prompt": f"Cảnh {i}: ly cà phê trên bàn"} for i in range(count)], "ratio": "9:16", "duration": 4,
            "confirmed_vnd": count * EACH, **over}


def test_bulk_runs_every_video_and_holds_the_total_once(shop):  # noqa: F811
    c, body = shop.customer(money=50000), batch(4)
    jobs = c.post("/api/my/bulk", json=body)
    assert jobs.status_code == 201, jobs.text
    assert len(jobs.json()) == 4 and c.get("/api/my").json()["balance"] == 50000 - 4 * EACH
    assert [j["id"] for j in c.post("/api/my/bulk", json=body).json()] == [j["id"] for j in jobs.json()]  # bấm hai lần
    assert [done(c, j["id"], 40)["status"] for j in jobs.json()] == ["completed"] * 4
    assert c.get("/api/my").json()["balance"] == 50000 - 4 * EACH


def test_bulk_is_all_or_nothing(shop):  # noqa: F811
    c = shop.customer(money=3 * EACH)
    assert c.post("/api/my/bulk", json=batch(4)).status_code == 402
    assert c.post("/api/my/bulk", json=batch(2, confirmed_vnd=EACH)).status_code == 409
    assert c.post("/api/my/bulk", json=batch(31)).status_code == 422
    bad = batch(2)
    bad["items"][1]["prompt"] = "cảnh khoả thân"
    r = c.post("/api/my/bulk", json=bad)
    assert r.status_code == 422 and "Video số 2" in r.json()["detail"]
    assert c.get("/api/my/jobs").json()["total"] == 0 and c.get("/api/my").json()["balance"] == 3 * EACH


def test_bulk_over_the_daily_limit_sends_nothing(shop):  # noqa: F811
    shop.studio.db.save_settings({"daily_limit_usd": 0.05})
    c = shop.customer(money=50000)
    r = c.post("/api/my/bulk", json=batch(3))
    assert r.status_code == 503 and "argolink" not in r.text.lower() and c.get("/api/my").json()["balance"] == 50000


def test_product_and_model_images_need_permission(shop):  # noqa: F811
    c = shop.customer(money=50000)
    names = [c.post("/api/my/uploads", content=PNG).json()["name"] for _ in range(2)]
    items = [{"prompt": "Người mẫu trong @Image 1 cầm sản phẩm trong @Image 2", "images": names}]
    assert c.post("/api/my/bulk", json=batch(1, items=items)).status_code == 422
    job = c.post("/api/my/bulk", json=batch(1, items=items, has_rights=True)).json()[0]
    assert job["mode"] == "reference_to_video" and job["images"] == names
    assert done(c, job["id"])["status"] == "completed"


def test_cancelling_one_returns_only_that_one(shop):  # noqa: F811
    shop.studio.db.save_settings({"queue_paused": True})
    c = shop.customer(money=50000)
    jobs = c.post("/api/my/bulk", json=batch(3)).json()
    assert c.post(f"/api/my/jobs/{jobs[1]['id']}/cancel").status_code == 200
    c.get("/api/my/wallet")
    money_back(c, 50000 - 2 * EACH)


def test_a_big_batch_does_not_block_other_customers(shop):  # noqa: F811
    shop.studio.db.save_settings({"queue_paused": True})
    a, b = shop.customer("lan", 50000), shop.customer("mai", 50000)
    first = a.post("/api/my/bulk", json=batch(5)).json()
    one = b.post("/api/my/jobs", json=order()).json()
    assert [j["id"] for j in shop.studio.cloud.queue()] == [first[0]["id"], one["id"], *[j["id"] for j in first[1:]]]


def test_parallel_never_goes_over_the_owners_number(shop):  # noqa: F811
    shop.owner.put("/api/admin/shop", json={"parallel_videos": 3})
    c, most = shop.customer(money=50000), 0
    jobs = c.post("/api/my/bulk", json=batch(6)).json()
    end = time.time() + 40
    while time.time() < end:
        running = [j for j in shop.studio.cloud.jobs() if j["submitted_at"]]
        most = max(most, len(running))
        if not shop.studio.cloud.jobs():
            break
        time.sleep(0.01)
    assert 1 < most <= 3 and [done(c, j["id"])["status"] for j in jobs] == ["completed"] * 6
    assert len({shop.studio.db.get_job(j["id"])["provider_job_id"] for j in jobs}) == 6  # không gửi trùng


def test_customer_can_open_the_bulk_page_and_never_sees_the_supplier(shop):  # noqa: F811
    c = shop.customer(money=50000)
    page = c.get("/hangloat.js")
    jobs = c.post("/api/my/bulk", json=batch(2))
    assert page.status_code == 200 and "argolink" not in (page.text + jobs.text + c.get("/api/my").text).lower()


def test_bad_supplier_answer_in_a_batch_refunds_only_that_video(shop, fake):  # noqa: F811
    c = shop.customer(money=50000)
    shop.studio.db.save_settings({"queue_paused": True})
    jobs = c.post("/api/my/bulk", json=batch(3)).json()
    shop.studio.db.update_job(jobs[1]["id"], confirmed_cost_usd=0.0001)  # giá gốc tăng trước khi tới lượt
    shop.studio.db.save_settings({"queue_paused": False})
    shop.studio.cloud.wake()
    assert [done(c, j["id"], 40)["status"] for j in jobs] == ["completed", "failed", "completed"]
    c.get("/api/my/wallet")
    money_back(c, 50000 - 2 * EACH)


def test_subtitle_requests_pass_the_content_rules_and_name_no_supplier():
    import re
    from pathlib import Path

    from app import content_rules
    text = (Path(__file__).parents[1] / "frontend" / "ui.js").read_text(encoding="utf-8")
    notes = re.findall(r'(?:SUB_SAMPLE|NO_SUBS) = "(.+?)";', text)
    assert len(notes) == 2 and not any(content_rules.check(n) for n in notes) and "argolink" not in "".join(notes).lower()

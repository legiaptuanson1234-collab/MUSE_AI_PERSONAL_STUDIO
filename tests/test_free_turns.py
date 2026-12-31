"""Lượt miễn phí: ví không bị trừ, chỉ người đã nạp mới có, dùng quá thì bị từ chối."""
import pytest
from test_accounts import PRICE, done, order  # noqa: F401
from test_apimax import both, server  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

UNIT = 4 * PRICE  # giá một video 4 giây
GIFT = {"free_every_vnd": UNIT, "free_min_topup": 20000, "free_seconds": 5}


@pytest.fixture
def shop(both):  # noqa: F811
    """Lượt tặng chỉ chạy bằng nguồn rẻ, nên phải có đủ hai nguồn."""
    assert both.owner.put("/api/admin/shop", json={"price_vnd_per_second": PRICE}).status_code == 200
    return both


def topup(shop, c, amount=20000):  # noqa: F811
    top = c.post("/api/my/topups", json={"amount": amount}).json()
    assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": amount}).status_code == 200


def left(c):
    return c.get("/api/my").json()["free"]["left"]


def free(**over):
    return order(free=True, confirmed_vnd=0, **over)


def buy(c, times):
    for _ in range(times):
        assert done(c, c.post("/api/my/jobs", json=order()).json()["id"])["status"] == "completed"


def test_only_customers_who_topped_up_enough_get_free_turns(shop):  # noqa: F811
    c = shop.customer(money=50000)  # chủ cộng tay không tính là nạp thật
    shop.owner.put("/api/admin/shop", json=GIFT)
    topup(shop, c, 10000)
    buy(c, 1)
    assert left(c) == 0 and c.get("/api/my").json()["free"]["missing"] == 10000 and c.post("/api/my/jobs", json=free()).status_code == 409
    topup(shop, c, 10000)
    assert left(c) == 1


def test_topping_up_alone_gives_nothing(shop):  # noqa: F811
    shop.owner.put("/api/admin/shop", json=GIFT)
    c = shop.customer()
    topup(shop, c)
    assert left(c) == 0


def test_free_turn_costs_nothing_and_runs_out(shop):  # noqa: F811
    shop.owner.put("/api/admin/shop", json=GIFT)
    c = shop.customer()
    topup(shop, c)
    buy(c, 1)
    assert c.post("/api/my/jobs", json=free(duration=6)).status_code == 422 and left(c) == 1
    body = free()
    first = c.post("/api/my/jobs", json=body).json()
    assert first["price_vnd"] == 0 and c.post("/api/my/jobs", json=body).json()["id"] == first["id"] and left(c) == 0
    assert done(c, first["id"])["status"] == "completed"
    assert c.post("/api/my/jobs", json=free()).status_code == 409
    assert c.get("/api/my").json()["balance"] == 20000 - UNIT
    assert shop.owner.get("/api/admin/shop").json()["free_used"] == 1


def test_cancelled_free_turn_comes_back(shop):  # noqa: F811
    shop.owner.put("/api/admin/shop", json=GIFT)
    c = shop.customer()
    topup(shop, c)
    buy(c, 1)
    shop.studio.db.save_settings({"queue_paused": True})
    job = c.post("/api/my/jobs", json=free()).json()
    assert left(c) == 0 and c.post(f"/api/my/jobs/{job['id']}/cancel").status_code == 200
    c.get("/api/my/wallet")
    assert left(c) == 1 and c.get("/api/my").json()["balance"] == 20000 - UNIT


def test_price_must_still_be_agreed_for_paid_videos(shop):  # noqa: F811
    c = shop.customer(money=50000)
    assert c.post("/api/my/jobs", json=order(confirmed_vnd=0)).status_code == 409

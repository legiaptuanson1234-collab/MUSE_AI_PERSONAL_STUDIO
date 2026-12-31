"""Khách nạp càng nhiều càng được tạo cùng lúc nhiều video hơn. Dùng máy chủ giả."""
from test_accounts import order, shop  # noqa: F401
from test_argolink import fake, keys, studio  # noqa: F401

TIERS = [{"amount": 500000, "limit": 4}, {"amount": 200000, "limit": 3}]


def paid(shop, name, amount):
    """Khách nạp thật: tạo yêu cầu, chủ xác nhận đã nhận tiền. Tiền chủ tự cộng tay thì không tính."""
    c = shop.customer(name)
    top = c.post("/api/my/topups", json={"amount": amount}).json()
    assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": amount}).status_code == 200
    return c


def test_bigger_topups_get_more_videos_at_once(shop):  # noqa: F811
    shop.studio.db.save_settings({"queue_paused": True, "daily_limit_usd": 100, "monthly_limit_usd": 100})
    assert shop.owner.put("/api/admin/shop", json={"max_active_per_user": 2, "active_tiers": TIERS}).status_code == 200
    small, big = paid(shop, "lan", 50000), paid(shop, "mai", 200000)
    assert [c.get("/api/my").json()["max_active"] for c in (small, big)] == [2, 3]
    assert [small.post("/api/my/jobs", json=order()).status_code for _ in range(3)] == [201, 201, 409]
    assert [big.post("/api/my/jobs", json=order()).status_code for _ in range(4)] == [201, 201, 201, 409]


def test_a_higher_level_may_not_give_less(shop):  # noqa: F811
    wrong = [{"amount": 200000, "limit": 8}, {"amount": 500000, "limit": 6}]
    assert shop.owner.put("/api/admin/shop", json={"active_tiers": wrong}).status_code == 422

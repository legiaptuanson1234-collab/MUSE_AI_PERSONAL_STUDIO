"""Thưởng khi nạp nhiều: đúng mức, đúng tiền thật nhận, chỉ cộng một lần."""
import pytest
from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

TIERS = [{"amount": 500000, "percent": 10}, {"amount": 200000, "percent": 5}]


def pay(shop, c, asked, received):  # noqa: F811
    top = c.post("/api/my/topups", json={"amount": asked}).json()
    before = c.get("/api/my").json()["balance"]
    r = shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": received})
    assert r.status_code == 200
    assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": received}).status_code == 409
    return c.get("/api/my").json()["balance"] - before, r.json()["bonus"]


def test_no_bonus_until_the_owner_sets_one(shop):  # noqa: F811
    assert pay(shop, shop.customer(), 500000, 500000) == (500000, 0)


@pytest.mark.parametrize("asked,received,bonus", [(199999, 199999, 0), (200000, 200000, 10000), (499999, 499999, 24999), (500000, 500000, 50000),
                                                  (500000, 100000, 0), (100000, 200000, 10000)])
def test_bonus_follows_the_money_received(shop, asked, received, bonus):  # noqa: F811
    c = shop.customer()
    assert shop.owner.put("/api/admin/shop", json={"bonus_tiers": TIERS}).status_code == 200
    assert pay(shop, c, asked, received) == (received + bonus, bonus)


def test_bonus_is_kept_apart_from_real_money(shop):  # noqa: F811
    c = shop.customer()
    shop.owner.put("/api/admin/shop", json={"bonus_tiers": TIERS})
    before = shop.owner.get("/api/admin/shop").json()
    assert [t["amount"] for t in c.get("/api/my").json()["bonus_tiers"]] == [200000, 500000]
    pay(shop, c, 200000, 200000)
    after = shop.owner.get("/api/admin/shop").json()
    assert after["bonus_vnd"] - before["bonus_vnd"] == 10000 and after["owed_vnd"] - before["owed_vnd"] == 210000
    row = next(u for u in shop.owner.get("/api/admin/users").json() if u["id"] == c.uid)
    assert (row["topped"], row["balance"]) == (200000, 210000)
    assert after["paid_vnd"] == 200000 and after["profit_vnd"] == pytest.approx(200000 - 210000 / after["price_vnd_per_second"] * after["cost_vnd_per_second"])
    kinds = [(e["kind"], e["amount"]) for e in c.get("/api/my/wallet").json()["entries"]][:2]
    assert kinds == [("adjust", 10000), ("topup", 200000)]


def test_rejected_topup_gets_nothing(shop):  # noqa: F811
    c = shop.customer()
    shop.owner.put("/api/admin/shop", json={"bonus_tiers": TIERS})
    top = c.post("/api/my/topups", json={"amount": 500000}).json()
    before = c.get("/api/my").json()["balance"]
    assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={}).json()["bonus"] == 0
    assert c.get("/api/my").json()["balance"] == before


@pytest.mark.parametrize("bad", [[{"amount": 1, "percent": 5}], [{"amount": 200000, "percent": 0}], [{"amount": 200000, "percent": 51}],
                                 [{"amount": 200000, "percent": 5}, {"amount": 200000, "percent": 10}], [{"amount": 200000, "percent": 10}, {"amount": 500000, "percent": 5}]])
def test_wrong_tiers_are_refused(shop, bad):  # noqa: F811
    assert shop.owner.put("/api/admin/shop", json={"bonus_tiers": bad}).status_code == 422
    assert shop.owner.get("/api/admin/shop").json()["bonus_tiers"] == []


def test_customer_cannot_change_tiers_and_owner_can_clear_them(shop):  # noqa: F811
    assert shop.customer().put("/api/admin/shop", json={"bonus_tiers": TIERS}).status_code == 403
    shop.owner.put("/api/admin/shop", json={"bonus_tiers": TIERS})
    assert shop.owner.put("/api/admin/shop", json={"bonus_tiers": []}).json()["bonus_tiers"] == []

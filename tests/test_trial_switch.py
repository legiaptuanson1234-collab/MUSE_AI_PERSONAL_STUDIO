"""Chủ bật tắt chế độ thử lúc nào cũng được. Tắt khi chưa có video thử thì phải xác nhận."""
from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

URL = "/api/argolink/test-mode"


def test_owner_can_switch_off_before_any_trial_and_on_again(studio, fake):  # noqa: F811
    with studio() as c:
        ready(c)
        assert c.post(URL, json={"enabled": False}).status_code == 400
        assert c.post(URL, json={"enabled": False, "confirmed": True}).json()["test"]["on"] is False
        assert c.post(URL, json={"enabled": True, "confirmed": True}).json()["test"]["on"] is True


def test_customers_follow_the_switch_but_cannot_touch_it(shop):  # noqa: F811
    c = shop.customer(money=5000)
    assert c.get("/api/my").json()["problem"] is None
    shop.owner.post(URL, json={"enabled": True})
    assert "bảo trì" in c.get("/api/my").json()["problem"]
    assert c.post(URL, json={"enabled": False, "confirmed": True}).status_code in (401, 403)
    shop.owner.post(URL, json={"enabled": False, "confirmed": True})
    assert c.get("/api/my").json()["problem"] is None

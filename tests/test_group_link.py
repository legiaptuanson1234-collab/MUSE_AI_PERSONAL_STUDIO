"""Link nhóm Zalo: chủ dán ở trang quản lý, khách thấy trong /api/my."""
import pytest

from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

LINK = "https://zalo.me/g/abcdef123456"


def test_customer_sees_the_link_the_owner_pasted(shop):  # noqa: F811
    c = shop.customer()
    assert c.get("/api/my").json()["group_url"] == ""
    for pasted in (LINK, LINK.removeprefix("https://")):
        assert shop.owner.put("/api/admin/shop", json={"group_url": pasted}).json()["group_url"] == LINK
        assert c.get("/api/my").json()["group_url"] == LINK
    assert shop.owner.put("/api/admin/shop", json={"group_url": ""}).status_code == 200 and c.get("/api/my").json()["group_url"] == ""


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "http://zalo.me/g/abc", "https://zalo.me.example.com/g/abc", "https://example.com/zalo.me/", "https://zalo.me/g/a b", "https://zalo.me/g/abc\"><b>"])
def test_only_zalo_links_are_accepted(shop, bad):  # noqa: F811
    assert shop.owner.put("/api/admin/shop", json={"group_url": bad}).status_code == 422
    assert shop.customer().get("/api/my").json()["group_url"] == ""

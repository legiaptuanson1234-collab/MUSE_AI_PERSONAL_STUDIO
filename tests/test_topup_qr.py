"""Mã QR cho từng lần nạp: đúng chuẩn, có hạn, và tiền tới muộn không bị mất."""
import sqlite3
import time

import pytest
from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

from app import vietqr
from app.db import SCHEMA_VERSION, Database

BANK = {"bank_bin": "970422", "bank_name": "MB Bank", "bank_account": "0000 123456", "bank_holder": "NGUOI THU"}


def test_payload_follows_the_napas_format():
    sample = ("00020101021238570010A00000072701270006970403011300110123456780208QRIBFTTA530370454061800005802VN62340107NPS6869"
              "0819thanh toan don hang6304")
    assert vietqr._crc(sample) == "2E2E" and vietqr._crc("123456789") == "29B1"
    text = vietqr.payload("970422", "0000 123456", 50000, "NAPABC234")
    assert "0006970422" + "0110" + "0000123456" in text and "540550000" in text and "0809NAPABC234" in text
    assert text[-4:] == vietqr._crc(text[:-4])


@pytest.mark.parametrize("bad", [("000000", "0000123456", 1, "A"), ("970422", "", 1, "A"), ("970422", "12 34<5", 1, "A"), ("970422", "0000123456", 0, "A"),
                                 ("970422", "0000123456", 1, "có dấu")])
def test_payload_refuses_incomplete_details(bad):
    with pytest.raises(ValueError):
        vietqr.payload(*bad)


def test_matrix_is_a_square_with_three_finders():
    grid = vietqr.matrix(vietqr.payload("970422", "0000123456", 50000, "NAPABC234"))
    size = len(grid)
    assert (size - 17) % 4 == 0 and all(len(r) == size for r in grid)
    for x, y in ((0, 0), (size - 7, 0), (0, size - 7)):
        assert grid[y][x:x + 7] == [1] * 7 and grid[y + 3][x:x + 7] == [1, 0, 1, 1, 1, 0, 1]


def view(c, top):
    return next(t for t in c.get("/api/my/wallet").json()["topups"] if t["id"] == top["id"])


def expire(shop, top):  # noqa: F811
    with shop.studio.db.connect() as con:
        con.execute("UPDATE topups SET expires_at = ? WHERE id = ?", (time.time() - 1, top["id"]))


def test_qr_carries_amount_and_code_and_belongs_to_one_customer(shop, monkeypatch):  # noqa: F811
    c, other = shop.customer(), shop.customer("binh")
    top = c.post("/api/my/topups", json={"amount": 70000}).json()
    assert view(c, top)["qr_url"] is None  # chưa có tài khoản nhận tiền
    saved = shop.owner.put("/api/admin/shop", json=BANK).json()
    assert saved["auto_qr"] and shop.owner.get("/api/admin/test-qr").status_code == 200
    seen, real = [], vietqr.svg
    monkeypatch.setattr(vietqr, "svg", lambda text: seen.append(text) or real(text))
    r = c.get(view(c, top)["qr_url"])
    assert r.headers["content-type"].startswith("image/svg+xml") and r.text.startswith("<svg")
    assert seen == [vietqr.payload("970422", "0000123456", 70000, top["code"])]
    assert other.get(f"/api/my/topups/{top['id']}/qr").status_code == 404 and other.post(f"/api/my/topups/{top['id']}/sent").status_code == 404
    assert c.get("/api/admin/test-qr").status_code == 403


def test_code_expires_and_can_be_shown_again(shop):  # noqa: F811
    c = shop.customer()
    shop.owner.put("/api/admin/shop", json={**BANK, "topup_minutes": 5})
    top = c.post("/api/my/topups", json={"amount": 50000}).json()
    now = view(c, top)
    assert now["phase"] == "open" and 290 < now["expires_at"] - time.time() <= 300
    expire(shop, top)
    assert view(c, top)["phase"] == "expired" and view(c, top)["qr_url"] is None and c.get(f"/api/my/topups/{top['id']}/qr").status_code == 410
    assert shop.owner.get("/api/admin/count").json()["todo"] == 0
    assert c.post(f"/api/my/topups/{top['id']}/renew").status_code == 200
    assert view(c, top)["phase"] == "open" and view(c, top)["code"] == top["code"]


def test_late_money_is_still_credited(shop):  # noqa: F811
    c = shop.customer()
    silent, told = (c.post("/api/my/topups", json={"amount": 50000}).json() for _ in range(2))
    expire(shop, silent)
    expire(shop, told)
    assert c.post(f"/api/my/topups/{told['id']}/sent").status_code == 200  # bấm báo sau khi mã đã hết hạn
    assert view(c, told)["phase"] == "sent" and shop.owner.get("/api/admin/count").json()["todo"] == 1
    phases = {t["id"]: t["phase"] for t in shop.owner.get("/api/admin/inbox").json()["topups"]}
    assert phases == {silent["id"]: "expired", told["id"]: "sent"}
    for top in (silent, told):
        assert shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": 50000}).status_code == 200
    assert c.get("/api/my").json()["balance"] == 100000
    assert c.post(f"/api/my/topups/{told['id']}/renew").status_code == 409 and c.post(f"/api/my/topups/{told['id']}/sent").status_code == 409


def test_expired_codes_do_not_fill_the_limit(shop):  # noqa: F811
    c = shop.customer()
    tops = [c.post("/api/my/topups", json={"amount": 50000}).json() for _ in range(3)]
    assert c.post("/api/my/topups", json={"amount": 50000}).status_code == 409
    expire(shop, tops[0])
    assert c.post("/api/my/topups", json={"amount": 50000}).status_code == 201
    assert c.post(f"/api/my/topups/{tops[0]['id']}/renew").status_code == 409  # hiện lại cũng tính vào giới hạn


def test_shop_rejects_a_wrong_account(shop):  # noqa: F811
    assert shop.owner.put("/api/admin/shop", json={**BANK, "bank_account": "abc"}).status_code == 422
    assert shop.owner.put("/api/admin/shop", json={**BANK, "bank_bin": "123456"}).status_code == 422
    assert shop.owner.put("/api/admin/shop", json={"topup_minutes": 7}).status_code == 422
    assert not shop.owner.get("/api/admin/shop").json()["auto_qr"]


def test_upgrade_from_version_6_keeps_topups(paths):
    paths.ensure()
    Database(paths.db)
    con = sqlite3.connect(paths.db)
    con.executescript("ALTER TABLE topups DROP COLUMN expires_at; ALTER TABLE topups DROP COLUMN sent_at; PRAGMA user_version=6;"
                      "INSERT INTO users (id, username, name, password, role, status, created_at) VALUES ('u', 'lan', 'Lan', 'x', 'customer', 'active', 1);"
                      "INSERT INTO topups (id, code, user_id, amount, status, created_at) VALUES ('t', 'NAPCU2345', 'u', 50000, 'waiting', 1);")
    con.close()
    with Database(paths.db).connect() as con:
        row = con.execute("SELECT * FROM topups").fetchone()
        assert row["amount"] == 50000 and row["expires_at"] is None and con.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert paths.db.with_name("studio.phase07.bak.db").is_file()

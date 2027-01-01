"""Nhận tiền tự động với SePay giả: đúng mã, đúng số thì cộng đúng một lần; còn lại để chủ xem."""
import sqlite3
import threading
import time

import pytest
from fake_sepay import KEY, FakeSepay
from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401
from test_topup_qr import BANK, expire, view

from app import bank as bank_module
from app.bank import SepayClient, _money_in
from app.db import Database


@pytest.fixture
def sepay():
    server = FakeSepay()
    yield server
    server.close()


@pytest.fixture
def auto(shop, sepay, monkeypatch):  # noqa: F811
    """Đã dán khoá và bật. Vòng chạy nền ngủ dài, bài thử tự gọi check() để biết chắc đã hỏi mấy lần."""
    for name in ("FAST", "SLOW", "IDLE"):
        monkeypatch.setattr(bank_module, name, 600)
    shop.bank = shop.app.state.bank
    shop.bank.client = SepayClient(sepay.url, timeout=3)
    shop.owner.put("/api/admin/shop", json=BANK)
    assert shop.owner.put("/api/admin/bank/key", json={"api_key": KEY}).json()["error"] == ""
    assert shop.owner.post("/api/admin/bank/enabled", json={"on": True}).json()["on"]
    shop.sepay = sepay
    return shop


def ask(c, amount=50000):
    return c.post("/api/my/topups", json={"amount": amount}).json()


def money(c):
    return c.get("/api/my").json()["balance"]


def bank_tickets(shop):  # noqa: F811
    return [t["message"] for t in shop.owner.get("/api/admin/inbox").json()["tickets"] if t["kind"] == "bank"]


def test_right_code_and_amount_is_credited_once(auto):
    c = auto.customer()
    top = ask(c)
    auto.sepay.pay(f"MBVCB.123456.{top['code'].lower()}.CT tu 0123 toi 0000123456", 50000)
    for _ in range(5):
        auto.bank.check()
    auto.studio.db.save_settings({"bank_cursor": 0})  # đọc lại từ đầu cũng không cộng thêm
    auto.bank.check()
    now = view(c, top)
    assert money(c) == 50000 and now["status"] == "done" and now["received"] == 50000 and not bank_tickets(auto)
    assert auto.owner.post(f"/api/admin/topups/{top['id']}", json={"received": 50000}).status_code == 409
    assert money(c) == 50000 and auto.owner.get("/api/admin/bank").json()["credited"] == {"count": 1, "amount": 50000}


def test_bonus_is_given_like_a_manual_topup(auto):
    auto.owner.put("/api/admin/shop", json={"bonus_tiers": [{"amount": 100000, "percent": 5}]})
    c = auto.customer()
    auto.sepay.pay(ask(c, 100000)["code"], 100000)
    auto.bank.check()
    assert money(c) == 105000


def test_background_loop_credits_without_anyone_pressing(auto, monkeypatch):
    monkeypatch.setattr(bank_module, "FAST", 0.05)
    c = auto.customer()
    auto.sepay.pay(ask(c)["code"], 50000)
    auto.bank.wake()
    end = time.time() + 10
    while money(c) == 0 and time.time() < end:
        time.sleep(0.1)
    assert money(c) == 50000


def test_bank_and_owner_at_the_same_moment_credit_once(auto):
    c = auto.customer()
    for i in range(5):
        top = ask(c)
        auto.sepay.pay(top["code"], 50000)
        jobs = [threading.Thread(target=auto.bank.check), threading.Thread(target=lambda: auto.owner.post(f"/api/admin/topups/{top['id']}", json={"received": 50000})),
                threading.Thread(target=auto.bank.check)]
        [j.start() for j in jobs]
        [j.join() for j in jobs]
        assert money(c) == 50000 * (i + 1)
    assert not bank_tickets(auto)  # khoản chủ vừa bấm tay không bị báo là chuyển hai lần


@pytest.mark.parametrize("paid", [49000, 51000])
def test_wrong_amount_waits_for_the_owner(auto, paid):
    c = auto.customer()
    top = ask(c)
    expire(auto, top)
    auto.sepay.pay(top["code"], paid)
    auto.bank.check()
    assert money(c) == 0 and view(c, top)["phase"] == "sent" and len(bank_tickets(auto)) == 1
    assert auto.owner.post(f"/api/admin/topups/{top['id']}", json={"received": paid}).status_code == 200 and money(c) == paid


def test_late_money_is_credited(auto):
    c = auto.customer()
    top = ask(c)
    expire(auto, top)
    auto.sepay.pay(top["code"], 50000)
    auto.bank.check()
    assert money(c) == 50000


def test_second_transfer_and_cancelled_code_go_to_the_owner(auto):
    c = auto.customer()
    top, gone = ask(c), ask(c)
    c.delete(f"/api/my/topups/{gone['id']}")
    for code in (top["code"], top["code"], gone["code"]):
        auto.sepay.pay(code, 50000)
    auto.bank.check()
    found = bank_tickets(auto)
    assert money(c) == 50000 and len(found) == 2 and any("thêm" in t for t in found) and any("huỷ" in t for t in found)


def test_no_code_or_two_codes(auto):
    a, b = auto.customer(), auto.customer("binh")
    first, second = ask(a), ask(b, 70000)
    auto.sepay.pay("chuyen tien", 50000)  # đúng số nhưng không có mã
    auto.sepay.pay(f"{first['code']} {second['code']}", 50000)
    auto.sepay.pay("tien nha thang 1", 3000000)  # việc riêng của chủ: không lưu, không báo
    auto.bank.check()
    assert money(a) == money(b) == 0 and len(bank_tickets(auto)) == 2
    with auto.studio.db.connect() as con:
        assert "tien nha" not in str([tuple(r) for r in con.execute("SELECT * FROM bank_entries")])


def test_money_going_out_never_credits(auto):
    c = auto.customer()
    top = ask(c)
    auto.sepay.pay(top["code"], 0, out=50000)
    auto.sepay.pay(top["code"], "-50000.00")
    auto.sepay.pay(top["code"], "nan")
    auto.bank.check()
    assert money(c) == 0


@pytest.mark.parametrize("text,value", [("18067000.00", 18067000), ("0.00", 0), ("-5.00", 0), ("10.50", 0), (None, 0), ("Infinity", 0), ("99999999999999", 0), (50000, 50000)])
def test_amount_is_read_strictly(text, value):
    assert _money_in({"amount_in": text}) == value


def test_outage_then_catches_up(auto):
    c = auto.customer()
    top = ask(c)
    auto.sepay.pay("khac", 1000)
    auto.bank.check()
    auto.sepay.status = 500
    with pytest.raises(Exception):
        auto.bank.check()
    assert auto.owner.get("/api/admin/bank").json()["working"] is False and c.get("/api/my/wallet").json()["auto"] is False
    for _ in range(9):
        auto.sepay.pay("khac", 1000)
    auto.sepay.pay(top["code"], 50000)
    auto.sepay.status = 200
    auto.bank.check()
    assert money(c) == 50000 and c.get("/api/my/wallet").json()["auto"] is True


def test_wrong_key_and_missing_bank_cannot_be_switched_on(shop, sepay):  # noqa: F811
    shop.app.state.bank.client = SepayClient(sepay.url, timeout=3)
    assert shop.owner.post("/api/admin/bank/enabled", json={"on": True}).status_code == 409  # chưa có tài khoản nhận tiền
    shop.owner.put("/api/admin/shop", json=BANK)
    assert shop.owner.post("/api/admin/bank/enabled", json={"on": True}).status_code == 409  # chưa có khoá
    r = shop.owner.put("/api/admin/bank/key", json={"api_key": "khoa-sai-khoa-sai-khoa"})
    assert "từ chối" in r.json()["error"] and "khoa-sai" not in r.text
    assert shop.owner.post("/api/admin/bank/enabled", json={"on": True}).status_code == 409
    assert shop.owner.get("/api/admin/bank").json()["on"] is False


def test_testing_the_key_does_not_touch_wallets(shop, sepay):  # noqa: F811
    shop.app.state.bank.client = SepayClient(sepay.url, timeout=3)
    shop.owner.put("/api/admin/shop", json=BANK)
    c = shop.customer()
    sepay.pay(ask(c)["code"], 50000)
    state = shop.owner.put("/api/admin/bank/key", json={"api_key": KEY}).json()
    shop.owner.post("/api/admin/bank/check")
    assert state["checked_at"] and not state["on"] and money(c) == 0
    sepay.account = "999999"
    shop.app.state.bank.seen.clear()
    sepay.rows.clear()
    sepay.pay("x", 1000)
    assert shop.owner.post("/api/admin/bank/check").json()["other_account"] is True


def test_only_the_owner_and_only_reading(auto):
    c = auto.customer()
    for method, path, body in (("get", "", None), ("put", "/key", {"api_key": KEY}), ("post", "/check", None), ("post", "/enabled", {"on": False}), ("delete", "/key", None)):
        assert c.request(method, f"/api/admin/bank{path}", json=body).status_code == 403
    ask(c)
    text = (c.get("/api/my").text + c.get("/api/my/wallet").text).lower()
    assert "sepay" not in text and KEY not in auto.owner.get("/api/admin/bank").text
    auto.bank.check()
    assert {(m, p) for m, p, _ in auto.sepay.asked} == {("GET", "/userapi/transactions/list")}
    assert auto.owner.delete("/api/admin/bank/key").json()["on"] is False
    with pytest.raises(Exception):
        auto.bank.check()


def test_real_address_is_fixed():
    assert SepayClient().base == "https://my.sepay.vn"
    with pytest.raises(ValueError):
        SepayClient("https://example.com")


def test_old_database_gains_the_table(paths):
    paths.ensure()
    Database(paths.db)
    con = sqlite3.connect(paths.db)
    con.execute("DROP TABLE bank_entries")
    con.commit()
    con.close()
    with Database(paths.db).connect() as con:
        assert con.execute("SELECT COUNT(*) FROM bank_entries").fetchone()[0] == 0


def test_pages_know_whether_it_is_really_working(auto):
    c = auto.customer()
    ask(c)
    assert c.get("/api/my").json()["auto_topup"] and auto.owner.get("/api/admin/inbox").json()["auto"]
    auto.sepay.status = 500
    with pytest.raises(Exception):
        auto.bank.check()
    assert not c.get("/api/my").json()["auto_topup"] and not auto.owner.get("/api/admin/inbox").json()["auto"]

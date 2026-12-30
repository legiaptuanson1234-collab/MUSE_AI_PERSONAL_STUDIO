"""Mỗi IP tự tạo được một tài khoản; chủ tạo giúp thì không bị chặn."""
import sqlite3

import pytest
from conftest import BASE
from fastapi.testclient import TestClient
from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

from app.accounts import ip_key
from app.db import Database


def signup(shop, name, ip):  # noqa: F811
    c = TestClient(shop.app, base_url=BASE, client=(ip, 50000))
    return c.post("/api/auth/signup", json={"username": name, "password": "mat-khau-khach", "accepted_rules": True})


@pytest.mark.parametrize("ip,key", [("127.0.0.1", None), ("::1", None), ("testclient", None), ("", None), ("203.0.113.7", "203.0.113.7"),
                                    ("::ffff:203.0.113.7", "203.0.113.7"), ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64")])
def test_which_ip_is_counted(ip, key):
    assert ip_key(ip) == key


def test_second_account_from_one_ip_is_refused(shop):  # noqa: F811
    assert signup(shop, "mot", "203.0.113.7").status_code == 201
    r = signup(shop, "hai", "203.0.113.7")
    assert r.status_code == 409 and "Mạng này" in r.json()["detail"]
    assert signup(shop, "khac", "203.0.113.8").status_code == 201
    made = shop.owner.post("/api/admin/users", json={"username": "giup", "password": "mat-khau-khach"})
    assert made.status_code == 201
    row = next(u for u in shop.owner.get("/api/admin/users").json() if u["username"] == "mot")
    assert row["signup_ip"] == "203.0.113.7" and row["same_ip"] == 0


def test_owner_can_turn_it_off(shop):  # noqa: F811
    signup(shop, "mot", "203.0.113.7")
    shop.owner.put("/api/admin/shop", json={"one_per_ip": False})
    assert signup(shop, "hai", "203.0.113.7").status_code == 201
    assert [u["same_ip"] for u in shop.owner.get("/api/admin/users").json() if u["username"] in ("mot", "hai")] == [1, 1]


def test_customer_never_sees_the_ip(shop):  # noqa: F811
    r = signup(shop, "mot", "203.0.113.7")
    assert "203.0.113.7" not in r.text


def test_upgrade_from_version_7_keeps_users(paths):
    paths.ensure()
    Database(paths.db)
    con = sqlite3.connect(paths.db)
    con.executescript("ALTER TABLE users DROP COLUMN signup_ip; PRAGMA user_version=7;"
                      "INSERT INTO users (id, username, name, password, role, status, created_at) VALUES ('u', 'lan', 'Lan', 'x', 'customer', 'active', 1);")
    con.close()
    for _ in range(2):
        with Database(paths.db).connect() as con:
            assert con.execute("SELECT username, signup_ip FROM users").fetchone()[:] == ("lan", None)
            assert con.execute("PRAGMA user_version").fetchone()[0] == 8
    assert paths.db.with_name("studio.phase08.bak.db").is_file()

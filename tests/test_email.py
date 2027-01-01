"""Email của khách: nhập lúc đăng ký, khách hoặc chủ bổ sung sau, chủ dùng để tìm đúng ví."""
import sqlite3

import pytest
from conftest import BASE
from fastapi.testclient import TestClient
from test_accounts import shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

from app.db import Database


def signup(shop, name, **extra):  # noqa: F811
    c = TestClient(shop.app, base_url=BASE)
    return c, c.post("/api/auth/signup", json={"username": name, "password": "mat-khau-khach", "accepted_rules": True, **extra})


def rows(shop):  # noqa: F811
    return {u["username"]: u for u in shop.owner.get("/api/admin/users").json()}


def test_email_is_saved_at_signup_and_shown_to_the_owner(shop):  # noqa: F811
    c, r = signup(shop, "hoa", email="  Hoa.Nguyen@Gmail.com ")
    assert r.status_code == 201 and r.json()["user"]["email"] == "hoa.nguyen@gmail.com"
    assert c.get("/api/my").json()["user"]["email"] == "hoa.nguyen@gmail.com"
    user = rows(shop)["hoa"]
    assert user["email"] == "hoa.nguyen@gmail.com"
    assert shop.owner.get(f"/api/admin/users/{user['id']}").json()["user"]["email"] == "hoa.nguyen@gmail.com"


@pytest.mark.parametrize("email", ["hoa", "hoa@", "@gmail.com", "hoa@gmail", "hoa nguyen@gmail.com", "a@b..com", "<b>@gmail.com", "a@gmail.com,b@gmail.com"])
def test_wrong_email_is_refused(shop, email):  # noqa: F811
    _, r = signup(shop, "hoa", email=email)
    assert r.status_code == 422 and "Email chưa đúng" in r.json()["detail"]
    assert "hoa" not in rows(shop)


def test_one_email_belongs_to_one_account(shop):  # noqa: F811
    signup(shop, "hoa", email="chung@gmail.com")
    _, r = signup(shop, "mai", email="CHUNG@gmail.com")
    assert r.status_code == 409 and "Email này" in r.json()["detail"]
    assert "mai" not in rows(shop)
    mai, r = signup(shop, "mai")  # để trống thì bao nhiêu tài khoản cũng được
    _, other = signup(shop, "cuc")
    assert r.status_code == other.status_code == 201
    r = mai.put("/api/my/email", json={"email": "chung@gmail.com"})
    assert r.status_code == 409 and rows(shop)["mai"]["email"] == ""


def test_customer_adds_an_email_later_only_for_themselves(shop):  # noqa: F811
    hoa, _ = signup(shop, "hoa")
    signup(shop, "mai", email="mai@gmail.com")
    assert hoa.put("/api/my/email", json={"email": "hoa@gmail.com"}).json()["email"] == "hoa@gmail.com"
    assert (rows(shop)["hoa"]["email"], rows(shop)["mai"]["email"]) == ("hoa@gmail.com", "mai@gmail.com")
    assert hoa.post(f"/api/admin/users/{rows(shop)['mai']['id']}/email", json={"email": "x@gmail.com"}).status_code == 403
    assert TestClient(shop.app, base_url=BASE).put("/api/my/email", json={"email": "x@gmail.com"}).status_code == 401


def test_owner_sets_email_then_credits_the_right_wallet(shop):  # noqa: F811
    assert shop.owner.post("/api/admin/users", json={"username": "giup", "password": "mat-khau-khach", "email": "giup@gmail.com"}).status_code == 201
    signup(shop, "hoa")
    user = rows(shop)["hoa"]
    assert shop.owner.post(f"/api/admin/users/{user['id']}/email", json={"email": "hoa@gmail.com"}).json()["email"] == "hoa@gmail.com"
    found = next(u for u in rows(shop).values() if u["email"] == "hoa@gmail.com")
    assert shop.owner.post(f"/api/admin/users/{found['id']}/adjust", json={"amount": 5000, "note": "Cộng tay"}).json()["balance"] == user["balance"] + 5000
    assert rows(shop)["giup"]["balance"] == 0
    assert shop.owner.post(f"/api/admin/users/{user['id']}/email", json={"email": ""}).json()["email"] == ""
    assert shop.owner.post("/api/admin/users/khong-co/email", json={"email": "a@gmail.com"}).status_code == 404


def test_old_database_gains_the_column_and_keeps_users(paths):
    paths.ensure()
    Database(paths.db)
    con = sqlite3.connect(paths.db)
    con.executescript("DROP INDEX users_email; ALTER TABLE users DROP COLUMN email;"
                      "INSERT INTO users (id, username, name, password, role, status, created_at) VALUES ('u', 'lan', 'Lan', 'x', 'customer', 'active', 1), ('v', 'mai', 'Mai', 'x', 'customer', 'active', 1);")
    con.close()
    for _ in range(2):
        with Database(paths.db).connect() as con:
            assert [tuple(r) for r in con.execute("SELECT username, email FROM users ORDER BY id")] == [("lan", ""), ("mai", "")]
    with pytest.raises(sqlite3.IntegrityError), Database(paths.db).connect() as con:
        con.execute("UPDATE users SET email = 'a@gmail.com'")

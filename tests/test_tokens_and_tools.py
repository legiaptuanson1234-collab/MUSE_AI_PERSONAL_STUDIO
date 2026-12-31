"""Nâng cấp database, chặn lỗ, token, báo video xong và ghép video. Dùng máy chủ giả, không mất tiền."""
import json
import re
import sqlite3
import subprocess
import threading

import pytest
from test_accounts import PRICE, done, order, shop  # noqa: F401
from test_argolink import fake, keys, studio  # noqa: F401

from app import config, db as database, media_check
from app.db import BASE_VERSION, Database

STEPS = [("CREATE TABLE thu (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, at REAL)", "INSERT INTO thu (name, at) VALUES ('một', 1.5)"),
         ("ALTER TABLE thu ADD COLUMN more TEXT", "UPDATE thu SET more = 'có'")]


# --- Nâng cấp database ----------------------------------------------------------------------------


def version(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("PRAGMA user_version").fetchone()[0]
    finally:
        con.close()


def test_upgrade_runs_once_and_backs_up_first(paths, monkeypatch):
    paths.ensure()
    Database(paths.db).save_settings({"studio_name": "Cũ"})
    monkeypatch.setattr(database, "MIGRATIONS", STEPS)
    for _ in range(2):  # mở lại không chạy lần hai
        db = Database(paths.db)
        with db.connect() as con:
            assert [tuple(r) for r in con.execute("SELECT name, at, more FROM thu")] == [("một", 1.5, "có")]
    if db.pg is None:
        assert version(paths.db) == BASE_VERSION + 2
    assert version(paths.db.with_name(f"studio.v{BASE_VERSION}.bak.db")) == BASE_VERSION and db.settings()["studio_name"] == "Cũ"


def test_new_database_gets_every_step(paths, monkeypatch):
    paths.ensure()
    monkeypatch.setattr(database, "MIGRATIONS", STEPS)
    with Database(paths.db).connect() as con:
        assert con.execute("SELECT more FROM thu").fetchone()[0] == "có"


def test_broken_upgrade_changes_nothing(paths, monkeypatch):
    paths.ensure()
    Database(paths.db)
    monkeypatch.setattr(database, "MIGRATIONS", [(*STEPS[0], "UPDATE khong_co SET x = 1")])
    with pytest.raises(Exception):
        Database(paths.db)
    monkeypatch.setattr(database, "MIGRATIONS", [])
    with Database(paths.db).connect() as con, pytest.raises(sqlite3.Error if Database(paths.db).pg is None else Exception):
        con.execute("SELECT * FROM thu")


def test_older_app_refuses_newer_database(paths, monkeypatch):
    paths.ensure()
    monkeypatch.setattr(database, "MIGRATIONS", STEPS)
    Database(paths.db)
    monkeypatch.setattr(database, "MIGRATIONS", [])
    with pytest.raises(RuntimeError, match="phiên bản"):
        Database(paths.db)


# --- Ví và chặn lỗ ----------------------------------------------------------------------------------


def test_twenty_orders_at_once_with_tokens_for_one(shop):  # noqa: F811
    c = shop.customer(money=4 * PRICE)
    shop.owner.put("/api/admin/shop", json={"max_active_per_user": 10})
    shop.studio.db.save_settings({"queue_paused": True})
    codes, bodies = [], [order() for _ in range(20)]
    threads = [threading.Thread(target=lambda b=b: codes.append(c.post("/api/my/jobs", json=b).status_code)) for b in bodies]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(set(codes)) == [201, 402] and codes.count(201) == 1
    assert shop.studio.accounts.balance(c.uid) == 0 and c.get("/api/my/jobs").json()["total"] == 1


def test_price_or_bonus_below_the_margin_is_not_saved(shop):  # noqa: F811
    put = lambda **j: shop.owner.put("/api/admin/shop", json=j)  # noqa: E731
    now = put(min_margin_percent=50).json()
    base = now["cost_vnd_per_second"]
    assert now["margin_percent"] == pytest.approx(100 * (1 - base / PRICE))
    assert put(price_vnd_per_second=300).status_code == 422 and put(bonus_tiers=[{"amount": 200000, "percent": 50}]).status_code == 422
    assert put(free_every_vnd=1000, free_seconds=5).status_code == 422
    after = put(bonus_tiers=[{"amount": 100000, "percent": 5}, {"amount": 500000, "percent": 10}], free_every_vnd=50000, free_seconds=5).json()
    gift = 0.00215 * shop.studio.db.settings()["usd_vnd"]  # lượt tặng chỉ chạy bằng nguồn rẻ
    assert after["price_vnd_per_second"] == PRICE and after["margin_percent"] == pytest.approx(100 * (1 - (base / PRICE + gift * 5 / 50000) * 1.1))
    assert put(price_vnd_per_second=425).status_code == 422  # không chia hết cho 50₫


def test_no_sale_when_the_supplier_costs_more_than_the_price(shop):  # noqa: F811
    c = shop.customer(money=50000)
    shop.studio.db.save_settings({"price_vnd_per_second": 150})
    assert "bảo trì" in c.get("/api/my").json()["problem"] and c.post("/api/my/jobs", json=order()).status_code == 503 and shop.fake.posts() == []


def test_packages_give_the_promised_tokens(shop):  # noqa: F811
    shop.owner.put("/api/admin/shop", json={"bonus_tiers": [{"amount": 100000, "percent": 5}, {"amount": 500000, "percent": 10}]})
    for name, paid, tokens in (("goi1", 50000, 1000), ("goi2", 100000, 2100), ("goi3", 500000, 11000)):
        c = shop.customer(name)
        top = c.post("/api/my/topups", json={"amount": paid}).json()
        shop.owner.post(f"/api/admin/topups/{top['id']}", json={"received": paid})
        home = c.get("/api/my").json()
        assert home["balance"] / home["token_vnd"] == tokens


def test_both_pages_use_the_same_token_rate():
    assert int(re.search(r"const TOKEN = (\d+);", (config.FRONTEND_DIR / "shop.js").read_text(encoding="utf-8"))[1]) == config.TOKEN_VND


# --- Báo xong, biến thể, sửa, ghép --------------------------------------------------------------------


def test_finished_videos_are_listed_for_their_owner_only(shop):  # noqa: F811
    lan, hoa = shop.customer("lan", 20000), shop.customer("hoa", 20000)
    job = done(lan, lan.post("/api/my/jobs", json=order()).json()["id"])
    [row] = lan.get("/api/my").json()["finished"]
    assert (row["code"], row["status"]) == (job["code"], "completed") and set(row) == {"id", "code", "status", "finished_at"}
    assert hoa.get("/api/my").json()["finished"] == []


def test_editing_sends_the_old_video_as_reference(shop):  # noqa: F811
    c = shop.customer(money=20000)
    name = c.post("/api/my/uploads", content=b"\0\0\0\x18ftypmp42" + b"\0" * 200).json()["name"]
    job = done(c, c.post("/api/my/jobs", json=order(mode="reference_to_video", prompt="Dựa theo @Video 1. Chỉ thay đổi: áo màu đỏ", ref_videos=[name])).json()["id"])
    sent = json.loads(shop.fake.posts()[0][3])
    assert job["status"] == "completed" and len(sent["reference_videos"]) == 1 and "@Video 1" in sent["prompt"] and job["price_vnd"] == 4 * PRICE


MAKE = """
import sys, av
from fractions import Fraction
path, width, height, sound = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "1"
with av.open(path, "w", format="mp4") as out:
    v = out.add_stream("libx264", rate=24); v.width, v.height, v.pix_fmt = width, height, "yuv420p"
    a = out.add_stream("aac", rate=44100) if sound else None
    for i in range(24):
        f = av.VideoFrame(width, height, "yuv420p")
        for n, p in enumerate(f.planes): p.update(bytes([60 + i if n == 0 else 128]) * p.buffer_size)
        f.pts = i; out.mux(v.encode(f))
    out.mux(v.encode(None))
    if a:
        for i in range(43):
            f = av.AudioFrame(format="fltp", layout="mono", samples=1024); f.sample_rate = 44100; f.pts = i * 1024
            for p in f.planes: p.update(__import__("struct").pack("f", .3) * 1024)
            out.mux(a.encode(f))
        out.mux(a.encode(None))
"""


def has_av():
    return config.WAN_PYTHON.is_file() and subprocess.run([str(config.WAN_PYTHON), "-I", "-c", "import av"], capture_output=True).returncode == 0


def clip(path, width=320, height=180, sound=True):
    subprocess.run([str(config.WAN_PYTHON), "-I", "-c", MAKE, str(path), str(width), str(height), "1" if sound else "0"], check=True)


@pytest.mark.skipif(not has_av(), reason="Máy này không có PyAV")
def test_join_keeps_order_length_and_sound(tmp_path):
    parts = [tmp_path / f"{n}.mp4" for n in range(3)]
    clip(parts[0])
    clip(parts[1], sound=False)
    clip(parts[2], 640, 360)
    media_check.join(parts, tmp_path / "out.tmp")
    found = media_check.inspect(tmp_path / "out.tmp")
    assert found["decoded"] and (found["video"]["width"], found["video"]["height"], found["video"]["frames"]) == (320, 180, 72)
    assert found["video"]["seconds"] == pytest.approx(3, abs=0.1) and found["audio"]["seconds"] == pytest.approx(3, abs=0.1)


@pytest.mark.skipif(not has_av(), reason="Máy này không có PyAV")
def test_customer_joins_only_their_own_finished_videos(shop, paths):  # noqa: F811
    lan, hoa = shop.customer("lan", 50000), shop.customer("hoa", 50000)
    ids = [done(lan, lan.post("/api/my/jobs", json=order()).json()["id"])["id"] for _ in range(2)]
    other = done(hoa, hoa.post("/api/my/jobs", json=order()).json()["id"])["id"]
    for i in ids:
        (paths.videos / f"{i}.mp4").unlink()
        clip(paths.videos / f"{i}.mp4")
    before = lan.get("/api/my").json()["balance"]
    r = lan.post("/api/my/join", json={"ids": ids})
    assert r.status_code == 200 and r.content[4:8] == b"ftyp" and lan.get("/api/my").json()["balance"] == before
    assert not list(paths.uploads.glob("*.tmp"))
    assert lan.post("/api/my/join", json={"ids": [ids[0], other]}).status_code == 404
    assert lan.post("/api/my/join", json={"ids": ids[:1]}).status_code == 422
    assert lan.post("/api/library/join", json={"ids": ids}).status_code == 403
    shop.studio.db.update_job(ids[1], ratio="9:16")
    assert lan.post("/api/my/join", json={"ids": ids}).status_code == 409

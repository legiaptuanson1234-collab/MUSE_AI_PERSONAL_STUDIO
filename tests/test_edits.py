"""Trang Dựng video: dự án, nguồn được dùng, xuất thật bằng PyAV, và khách không vào được."""
import base64
import struct
import subprocess
import threading
import time
import zlib
from pathlib import Path

import pytest

from app import config, edits
from app.main import create_app
from fastapi.testclient import TestClient

from test_accounts import done, order, shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

URL = "/api/edits"
FIXTURES = Path(__file__).parent / "fixtures"


def png(w, h, rgb=b"\x20\x90\xd0"):
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + rgb * w) * h)) + part(b"IEND", b"")


PNG = png(64, 40)
SIZE = {"name": "Bản thử", "width": 360, "height": 640, "fps": 24}


def has_av():
    return config.WAN_PYTHON.is_file() and subprocess.run([str(config.WAN_PYTHON), "-I", "-c", "import av"], capture_output=True).returncode == 0


needs_av = pytest.mark.skipif(not has_av(), reason="máy này không có PyAV")


def film(c):
    return "up:" + c.post("/api/uploads?reference=true", content=(FIXTURES / "with_audio.mp4").read_bytes()).json()["name"]


def clip(src, **more):
    return {"kind": "video", "src": src, "from": 0, "to": 1, **more}


def finished(c, export_id, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        row = next(r for r in c.get(f"{URL}/exports").json() if r["id"] == export_id)
        if row["status"] != "running":
            return row
        time.sleep(.1)
    raise AssertionError("xuất quá lâu")


def test_project_is_kept_and_never_overwritten_from_two_places(shop):  # noqa: F811
    c = shop.owner
    made = c.post(f"{URL}/projects", json={"name": " Phim 1 ", "data": {"clips": [1, 2], "ratio": "9:16"}})
    assert made.status_code == 201 and (made.json()["name"], made.json()["clips"]) == ("Phim 1", 2)
    row = made.json()
    one = f"{URL}/projects/{row['id']}"
    newer = c.put(one, json={"data": {"clips": [1]}, "base": row["updated_at"]}).json()
    assert c.put(one, json={"data": {"clips": []}, "base": row["updated_at"]}).status_code == 409
    assert c.get(one).json()["data"] == {"clips": [1]} and c.put(one, json={"name": "Tên mới", "base": newer["updated_at"]}).json()["name"] == "Tên mới"
    assert [p["name"] for p in c.get(f"{URL}/projects").json()] == ["Tên mới"]
    assert c.post(f"{URL}/projects", json={"name": "To", "data": {"x": "a" * edits.MAX_BYTES}}).status_code == 413
    assert c.delete(one).status_code == 200 and c.get(one).status_code == 404 and c.get(f"{URL}/projects").json() == []
    assert c.get(f"{URL}/projects/..%2F..%2Fstudio").status_code in (404, 422)


def test_customer_cannot_reach_the_editor(shop):  # noqa: F811
    c = shop.customer()
    for path in ("/projects", "/exports", "/projects/" + "a" * 32, "/exports/" + "a" * 32 + "/file"):
        assert c.get(URL + path).status_code == 403, path
    assert c.post(f"{URL}/projects", json={"name": "a", "data": {}}).status_code == 403
    assert c.post(f"{URL}/exports", json={**SIZE, "clips": [clip("up:" + "a" * 32 + ".mp4")]}).status_code == 403
    for name in ("dungphim.js", "dungphim-may.js"):
        assert c.get(f"/{name}").status_code in (403, 404) and shop.owner.get(f"/{name}").status_code == 200


def test_customer_videos_are_not_used_as_sources(shop, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "WAN_PYTHON", FIXTURES / "with_audio.mp4")  # chỉ cần qua bước kiểm tra có PyAV
    c = shop.customer(money=20000)
    theirs = done(c, c.post("/api/my/jobs", json=order()).json()["id"])["id"]
    r = shop.owner.post(f"{URL}/exports", json={**SIZE, "clips": [clip(f"job:{theirs}")]})
    assert r.status_code == 422 and "không phải của bạn" in r.json()["detail"]
    assert shop.owner.get(f"{URL}/exports").json() == []


@pytest.mark.parametrize("change", [
    {"clips": []}, {"width": 361}, {"fps": 23}, {"clips": [clip("up:../../studio.db")]}, {"clips": [clip("C:/Windows/win.ini")]},
    {"clips": [clip("up:" + "a" * 32 + ".mp4", to=0)]}, {"clips": [clip("up:" + "a" * 32 + ".mp4", speed=9)]}, {"clips": [clip("up:" + "a" * 32 + ".mp4", trans="khac")]},
    {"clips": [clip("up:" + "a" * 32 + ".mp4")]}, {"clips": [clip("up:" + "a" * 32 + ".mp4", to=7200)]},
])
def test_bad_orders_are_refused(shop, monkeypatch, change):  # noqa: F811
    monkeypatch.setattr(config, "WAN_PYTHON", FIXTURES / "with_audio.mp4")
    assert shop.owner.post(f"{URL}/exports", json={**SIZE, **change}).status_code == 422
    assert shop.owner.get(f"{URL}/exports").json() == []


def test_broken_pictures_are_refused(shop, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "WAN_PYTHON", FIXTURES / "with_audio.mp4")
    c = shop.owner
    layer = {"picture": 0, "x": 0, "y": 0, "start": 0, "end": 1}
    for pictures in ([], ["khong phai base64"], [base64.b64encode(b"GIF89a").decode()]):
        assert c.post(f"{URL}/exports", json={**SIZE, "clips": [clip(film(c))], "layers": [layer], "pictures": pictures}).status_code == 422


@needs_av
def test_export_makes_a_real_video_of_the_right_length(shop):  # noqa: F811
    c = shop.owner
    src = film(c)
    picture = "up:" + c.post("/api/uploads?reference=true", content=PNG).json()["name"]
    body = {**SIZE, "clips": [clip(src), clip(src, **{"from": .5, "to": 1.5}, speed=2, flip=True, color=0), {"kind": "still", "src": src, "from": .2, "hold": .5}, {"kind": "image", "src": picture, "hold": 1, "fit": "blur", "trans": "fade", "trans_s": .2}],
            "layers": [{"picture": 0, "x": 10, "y": 10, "start": .2, "end": 1.2, "anim": "rise"}], "pictures": [base64.b64encode(PNG).decode()], "sounds": [{"src": src, "from": 0, "start": .5, "length": 1, "volume": .5, "duck": True}]}
    r = c.post(f"{URL}/exports", json=body)
    assert r.status_code == 202, r.text
    row = finished(c, r.json()["id"])
    assert row["status"] == "completed", row["error"]
    want = (24 + 12 + 12 + 24 - 5) / 24
    assert row["seconds"] == pytest.approx(want, abs=.01) and row["progress"] == 100 and row["size"] > 1000
    file = c.get(f"{URL}/exports/{row['id']}/file?download=true")
    assert file.status_code == 200 and "attachment" in file.headers["content-disposition"] and len(file.content) == row["size"]
    target = shop.studio.paths.edits / "xuat" / f"{row['id']}.mp4"
    seen = subprocess.run([str(config.WAN_PYTHON), "-I", "-c", "import av,sys; f=av.open(sys.argv[1]); v=f.streams.video[0]; print(v.width, v.height, len(f.streams.audio), sum(1 for _ in f.decode(video=0)))", str(target)], capture_output=True, text=True).stdout.split()
    assert seen == ["360", "640", "1", "67"]
    assert list(target.parent.glob("*.tmp")) == []
    assert c.delete(f"{URL}/exports/{row['id']}").status_code == 200 and not target.exists()


@needs_av
def test_one_export_at_a_time_and_cancel(shop):  # noqa: F811
    c = shop.owner
    long = {**SIZE, "width": 1080, "height": 1920, "fps": 60, "clips": [{"kind": "still", "src": film(c), "from": 0, "hold": 60}]}
    first = c.post(f"{URL}/exports", json=long).json()["id"]
    assert c.post(f"{URL}/exports", json=long).status_code == 409 and c.delete(f"{URL}/exports/{first}").status_code == 409
    assert c.post(f"{URL}/exports/{first}/cancel").status_code == 200
    assert finished(c, first)["status"] == "cancelled" and c.get(f"{URL}/exports/{first}/file").status_code == 404
    assert c.post(f"{URL}/exports/{first}/cancel").status_code == 409


def test_state_is_written_even_while_someone_reads_it(tmp_path):
    path = tmp_path / "a.json"
    edits.EditDesk.write(path, {"n": 0})
    reader = open(path, "rb")  # Windows giữ file khi đang mở
    threading.Timer(.3, reader.close).start()
    edits.EditDesk.write(path, {"n": 1})
    assert edits.EditDesk.read(path) == {"n": 1} and not list(tmp_path.glob("*.tmp"))


def test_export_cut_by_a_shutdown_is_reported(paths):
    out = paths.edits / "xuat"
    out.mkdir(parents=True)
    row = {"id": "b" * 32, "name": "Dở", "status": "running", "progress": 40, "error": None, "seconds": 3, "width": 360, "height": 640, "size": 0, "created_at": 1, "finished_at": None}
    edits.EditDesk.write(out / f"{row['id']}.json", row)
    (out / f"{row['id']}.tmp").write_bytes(b"do dang")
    with TestClient(create_app(paths), base_url="http://127.0.0.1") as c:
        left = c.get(f"{URL}/exports").json()
    assert (left[0]["status"], left[0]["finished_at"] is not None) == ("failed", True) and "đã tắt" in left[0]["error"] and not list(out.glob("*.tmp"))

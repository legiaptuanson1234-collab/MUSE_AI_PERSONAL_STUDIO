"""Gói mẫu đi kèm mã nguồn: máy mới có sẵn video mẫu và mẫu quy trình, máy cũ không bị cài đè."""
import json
import re

from app import sample_pack
from app.content_rules import check
from app.db import Database
from test_accounts import done, order, shop  # noqa: F401
from test_argolink import argo, fake, keys, ready, settled, studio  # noqa: F401

FOLDER = sample_pack.FOLDER
ITEMS = json.loads((FOLDER / "mau.json").read_text(encoding="utf-8"))
FLOWS = sorted((FOLDER / "quy_trinh").glob("*.json"))


def rows(db):
    with db.connect() as con:
        return {r["id"]: dict(r) for r in con.execute("SELECT * FROM samples")}


def test_pack_is_complete():
    for item in ITEMS:
        assert (FOLDER / "video" / f"{item['id']}.mp4").is_file() == item["video"]
    assert any(i["video"] for i in ITEMS) and FLOWS
    for flow in FLOWS:
        for name in re.findall(r"[0-9a-f]{32}\.[a-z0-9]{3,4}", flow.read_text(encoding="utf-8")):
            assert (FOLDER / "tep" / name).is_file(), name


def test_new_machine_gets_everything_once(paths):
    paths.ensure()
    db = Database(paths.db)
    assert sample_pack.install(db, paths)
    have = rows(db)
    for item in ITEMS:
        row = have[item["id"]]
        assert (row["title"], row["prompt"], bool(row["hidden"]), row["position"]) == (item["title"], item["prompt"], item["hidden"], item["position"])
        assert (paths.samples / f"{item['id']}.mp4").is_file() == item["video"] == bool(row["video_at"])
    assert len(sample_pack.flows(paths)) == len(FLOWS) and not list(paths.storage.rglob("*.tmp"))
    # chủ xoá video mẫu rồi thì lần mở sau không tự hiện lại
    (paths.samples / "do-an.mp4").unlink()
    assert sample_pack.install(db, paths) == [] and not (paths.samples / "do-an.mp4").exists()


def test_owner_changes_are_kept(paths):
    paths.ensure()
    db = Database(paths.db)
    with db.connect() as con:
        con.execute("UPDATE samples SET title = 'Của tôi' WHERE id = 'do-an'")
    sample_pack.install(db, paths)
    row = rows(db)["do-an"]
    assert row["title"] == "Của tôi" and row["video_at"] is None and not (paths.samples / "do-an.mp4").exists()


def test_customer_opens_a_workflow_and_makes_a_scene(shop, paths):  # noqa: F811
    c = shop.customer(money=20000)
    assert c.get("/api/my/flow-samples").json() == []  # chưa có file thì không hiện mẫu hỏng
    sample_pack.install(shop.studio.db, paths)
    found = c.get("/api/my/flow-samples")
    assert "apimax" not in found.text.lower() and "argolink" not in found.text.lower()
    graph = found.json()[0]["graph"]
    by = {n["id"]: n for n in graph["nodes"]}
    assert all(w["from"] in by and w["to"] in by for w in graph["wires"])
    for n in graph["nodes"]:
        for name in filter(None, (n.get("sample"), (n.get("file") or {}).get("name"))):
            assert c.get(f"/media/uploads/{name}").status_code == 200
        assert not n.get("text") or check(n["text"]) is None
    scene = next(n for n in graph["nodes"] if n["type"] == "video")
    images = [by[w["from"]]["file"]["name"] for w in graph["wires"] if w["to"] == scene["id"] and by[w["from"]].get("file")]
    made = c.post("/api/my/jobs", json=order(mode="reference_to_video", prompt=f"@image1 là nhân vật. {scene['text']}", images=images, duration=scene["duration"], ratio=scene["ratio"]))
    assert made.status_code == 201, made.text
    assert done(c, made.json()["id"])["status"] == "completed"

"""Mẫu quy trình của chủ."""
from fastapi.testclient import TestClient

GRAPH = {"nodes": [{"id": "a", "type": "character", "x": 0, "y": 0, "text": "áo trắng"}, {"id": "b", "type": "video", "x": 9, "y": 0}],
         "wires": [{"from": "a", "to": "b"}], "view": {"x": 0, "y": 0, "z": 1}}


def test_save_open_rename_replace_and_delete(client, paths):
    made = client.post("/api/flows", json={"name": "  Lan, quán cà phê ", "graph": GRAPH})
    assert made.status_code == 201 and made.json()["name"] == "Lan, quán cà phê" and made.json()["scenes"] == 1
    at = f"/api/flows/{made.json()['id']}"
    assert client.get(at).json()["graph"] == GRAPH
    client.put(at, json={"name": "Lan"})
    assert client.get(at).json()["graph"] == GRAPH  # đổi tên không đụng nội dung
    client.put(at, json={"graph": {**GRAPH, "wires": []}})
    assert client.get(at).json()["name"] == "Lan" and client.get(at).json()["graph"]["wires"] == []
    (paths.flows / f"{'0' * 32}.json").write_text("hỏng", encoding="utf-8")
    assert [f["name"] for f in client.get("/api/flows").json()] == ["Lan"]  # một file hỏng không làm mất cả danh sách
    assert client.delete(at).status_code == 200 and client.get(at).status_code == 404
    assert client.get("/api/library").json()["total"] == 0  # lưu mẫu không tạo video


def test_bad_flows_are_refused(client):
    for bad in ({"name": " ", "graph": GRAPH}, {"name": "x", "graph": {**GRAPH, "nodes": []}}, {"name": "x"}):
        assert client.post("/api/flows", json=bad).status_code == 422
    big = {**GRAPH, "nodes": [{"text": "x" * 1_100_000}]}
    assert client.post("/api/flows", json={"name": "x", "graph": big}).status_code == 413
    assert client.get("/api/flows/../settings").status_code != 500 and client.get("/api/flows/abc").status_code == 422
    assert client.get("/api/flows").json() == []


def test_customers_cannot_open_flows(client):
    client.post("/api/auth/setup", json={"username": "chu", "password": "mat-khau-chu-1"})
    other = TestClient(client.app, base_url="http://127.0.0.1")
    assert other.get("/api/flows").status_code == 401
    assert other.post("/api/auth/signup", json={"username": "lan", "password": "mat-khau-khach", "accepted_rules": True}).status_code == 201
    assert other.get("/api/flows").status_code == 403
    assert other.post("/api/flows", json={"name": "x", "graph": GRAPH}).status_code == 403


def test_each_customer_has_their_own_flows(client, paths):
    client.post("/api/auth/setup", json={"username": "chu", "password": "mat-khau-chu-1"})
    lan, hoa = (TestClient(client.app, base_url="http://127.0.0.1") for _ in range(2))
    assert lan.get("/api/my/flows").status_code == 401
    for who, name in ((lan, "lan"), (hoa, "hoa")):
        who.post("/api/auth/signup", json={"username": name, "password": "mat-khau-khach", "accepted_rules": True})
    at = f"/api/my/flows/{lan.post('/api/my/flows', json={'name': 'Của Lan', 'graph': GRAPH}).json()['id']}"
    assert lan.get(at).json()["graph"] == GRAPH
    assert hoa.get("/api/my/flows").json() == [] and hoa.get(at).status_code == 404
    assert hoa.put(at, json={"name": "lấy"}).status_code == 404 and hoa.delete(at).status_code == 404
    assert client.get("/api/flows").json() == [] and lan.get("/api/flows").status_code == 403  # mẫu của khách không lẫn vào mẫu của chủ
    big = {**GRAPH, "nodes": [{"text": "x" * 310_000}]}
    assert lan.post("/api/my/flows", json={"name": "x", "graph": big}).status_code == 413
    for n in range(19):
        assert lan.post("/api/my/flows", json={"name": f"m{n}", "graph": GRAPH}).status_code == 201
    assert lan.post("/api/my/flows", json={"name": "thừa", "graph": GRAPH}).status_code == 409
    assert lan.delete(at).status_code == 200 and len(lan.get("/api/my/flows").json()) == 19


def test_shared_board_names_no_supplier(client):
    text = client.get("/quytrinh.js").text.lower()
    assert "argolink" not in text and "apimax" not in text and "usd" not in text


def test_working_boards_are_kept_apart_from_templates(client):
    made = client.post("/api/flows", json={"name": "Đang làm", "graph": GRAPH, "draft": True}).json()
    client.post("/api/flows", json={"name": "Mẫu", "graph": GRAPH})
    assert {f["name"]: f["draft"] for f in client.get("/api/flows").json()} == {"Đang làm": True, "Mẫu": False}
    at = f"/api/flows/{made['id']}"
    # Hai nơi cùng mở một bảng: nơi lưu sau không được ghi đè phần của nơi lưu trước.
    first = client.put(at, json={"graph": {**GRAPH, "wires": []}, "base": made["updated_at"]})
    assert first.status_code == 200 and first.json()["draft"] is True
    assert client.put(at, json={"graph": GRAPH, "base": made["updated_at"]}).status_code == 409
    assert client.get(at).json()["graph"]["wires"] == [] and "base" not in client.get(at).json()
    assert client.put(at, json={"graph": GRAPH, "base": first.json()["updated_at"]}).status_code == 200


def test_full_drafts_do_not_block_templates(client):
    client.post("/api/auth/setup", json={"username": "chu", "password": "mat-khau-chu-1"})
    lan = TestClient(client.app, base_url="http://127.0.0.1")
    lan.post("/api/auth/signup", json={"username": "lan", "password": "mat-khau-khach", "accepted_rules": True})
    for n in range(20):
        assert lan.post("/api/my/flows", json={"name": f"b{n}", "graph": GRAPH, "draft": True}).status_code == 201
    assert lan.post("/api/my/flows", json={"name": "thừa", "graph": GRAPH, "draft": True}).status_code == 409
    assert lan.post("/api/my/flows", json={"name": "mẫu", "graph": GRAPH}).status_code == 201

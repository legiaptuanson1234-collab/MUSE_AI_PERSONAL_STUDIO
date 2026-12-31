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

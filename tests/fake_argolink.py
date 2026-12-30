"""Máy chủ ArgoLink GIẢ, chạy trên 127.0.0.1, theo đúng tài liệu ngày 30/12/2026. Không gọi Internet, không mất tiền."""
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES = Path(__file__).with_name("fixtures")
KEY = "fake-standard-key-for-tests-0001"


class FakeArgoLink:
    def __init__(self, port=0):
        self.keys = {KEY}
        self.available, self.held = 5.0, 0.0
        self.price, self.unit, self.currency, self.listed = 0.00756, "second", "USD", True
        self.calls = []            # (method, path, headers, body)
        self.by_key, self.jobs, self.uploads = {}, {}, {}
        self.create = []           # kịch bản cho từng lần POST: "ok", "drop", "refuse", mã lỗi...
        self.pending = [{"progress": 0}, {"progress": 40, "estimated_seconds_remaining": 30}]
        self.poll = []             # kịch bản ghi đè cho từng lần hỏi trạng thái
        self.content = []          # kịch bản cho từng lần tải
        self.result = "done"
        self.file = "with_audio.mp4"
        self.billed = None
        self.balance_error = None
        self.redirect = False
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def reply(self, status, data, headers=None):
                raw = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("X-Client-Request-ID", "trace-" + uuid.uuid4().hex[:8])
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def drop(self):
                self.close_connection = True
                self.connection.close()

            def handle_any(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size) if size else b""
                path = self.path
                with fake.lock:
                    fake.calls.append((self.command, path, dict(self.headers), body))
                    fake.answer(self, self.command, path, body)
            do_GET = do_POST = do_PUT = handle_any

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def posts(self):
        return [c for c in self.calls if c[:2] == ("POST", "/v1/videos/generations")]

    def answer(self, h, method, path, body):
        if path.startswith("/api/catalog/v1/models"):
            page = int(path.split("page=")[1].split("&")[0])
            tier = [{"label": "720p", "price": self.price}]
            pricing = {"effective": {"currency": self.currency, "billing_mode": "video", "unit": self.unit, "generation_per_unit": self.price, "tiers": tier}}
            items = [{"id": "other-model"}] if page == 1 else [{"id": "muse-video-2", "pricing": pricing}] if self.listed else [{"id": "x"}]
            return h.reply(200, {"revision": "rev-1", "items": items, "page": page, "page_size": 1, "total": 2})
        if method == "PUT" and path.startswith("/bucket/"):
            self.uploads[path] = (h.headers["Content-Type"], body, h.headers.get("Authorization"))
            return h.reply(200, b"")
        if path.startswith("/files/"):
            return h.reply(200, (FIXTURES / self.file).read_bytes())
        key = (h.headers.get("Authorization") or "").removeprefix("Bearer ")
        if key not in self.keys:
            return h.reply(401, {"code": "INVALID_API_KEY", "message": f"Invalid API key {key}"})
        if path == "/v1/account/balance":
            if self.balance_error:
                return h.reply(*self.balance_error)
            return h.reply(200, {"object": "account.balance", "currency": "USD", "available": round(self.available, 8), "held": round(self.held, 8),
                                 "total": round(self.available + self.held, 8), "observed_at": "2026-12-30T08:00:00Z"})
        if path == "/v1/media/uploads":
            name = uuid.uuid4().hex
            return h.reply(200, {"upload_url": f"{self.url}/bucket/{name}", "media_url": f"{self.url}/media/{name}"})
        if (method, path) == ("POST", "/v1/videos/generations"):
            return self.make(h, json.loads(body), h.headers.get("Idempotency-Key"))
        job = self.jobs.get(path.split("/")[3])
        if job is None:
            return h.reply(404, {"code": "NOT_FOUND", "message": "Video task not found"})
        return self.give(h, job) if path.endswith("/content") else self.status(h, job)

    def make(self, h, data, idem):
        how = self.create.pop(0) if self.create else "ok"
        if isinstance(how, tuple):
            return h.reply(*how)
        if how == "lost":  # rớt mạng trước khi ArgoLink kịp ghi nhận
            return h.drop()
        if idem in self.by_key:
            old, request_id = self.by_key[idem]
            if old != data:
                return h.reply(409, {"error": {"type": "invalid_request_error", "code": "idempotency_conflict", "message": "different request"}})
        else:
            cost = data["duration"] * self.price
            if cost > self.available:
                return h.reply(402, {"error": {"code": "insufficient_balance", "message": "hold exceeds balance"}})
            request_id = str(uuid.uuid4())
            self.by_key[idem] = (data, request_id)
            self.available -= cost
            self.held += cost
            self.jobs[request_id] = {"id": request_id, "cost": cost, "seconds": data["duration"], "polls": 0, "settled": False}
        if how == "drop":  # đã tạo và giữ tiền, nhưng câu trả lời bị mất
            return h.drop()
        h.reply(200, {"request_id": request_id})

    def status(self, h, job):
        if self.poll:
            how = self.poll.pop(0)
            return h.drop() if how == "drop" else h.reply(*how)
        base = {"request_id": job["id"], "model": "muse-video-2"}
        if job["polls"] < len(self.pending):
            job["polls"] += 1
            return h.reply(200, {**base, "status": "pending", **self.pending[job["polls"] - 1]})
        if not job["settled"]:
            job["settled"] = True
            self.held -= job["cost"]
            self.available += 0 if self.result == "done" else job["cost"]
        if self.result != "done":
            return h.reply(200, {**base, "status": self.result, "error": {"code": "generation_failed", "message": "model error"}})
        seconds = job["seconds"] if self.billed is None else self.billed
        h.reply(200, {**base, "status": "done", "progress": 100, "video": {"duration": job["seconds"], "url": f"{self.url}/files/x"},
                      "usage": {"output_seconds": seconds, "reference_video_seconds": 0, "billed_seconds": seconds}})

    def give(self, h, job):
        how = self.content.pop(0) if self.content else "ok"
        data = (FIXTURES / self.file).read_bytes()
        if isinstance(how, tuple):
            return h.reply(*how)
        if how == "short":
            h.send_response(200)
            h.send_header("Content-Length", str(len(data)))
            h.end_headers()
            h.wfile.write(data[:1000])
            return h.drop()
        if how == "garbage":
            return h.reply(200, b"<html>not a video</html>")
        if self.redirect:
            return h.reply(302, b"", {"Location": f"{self.url}/files/x"})
        h.reply(200, data, {"Content-Type": "video/mp4"})


if __name__ == "__main__":  # chạy riêng để thử giao diện bằng tay
    import sys
    fake = FakeArgoLink(int(sys.argv[1]))
    print("FAKE ArgoLink", fake.url, flush=True)
    while True:
        time.sleep(60)

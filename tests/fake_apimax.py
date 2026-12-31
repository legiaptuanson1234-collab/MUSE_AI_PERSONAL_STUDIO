"""Máy chủ APIMax GIẢ, chạy trên 127.0.0.1, theo tài liệu công khai đọc ngày 31/12/2026. Không gọi Internet, không mất tiền."""
import json
import threading
import uuid
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES = Path(__file__).with_name("fixtures")
KEY = "fake-apimax-key-for-tests-0001"


def error(code, message="no"):
    return {"error": {"code": code, "message": message, "type": "invalid_request_error"}}


class FakeApiMax:
    def __init__(self, port=0):
        self.credits, self.token = 5.0, {"remaining_credits": 3.0, "used_credits": 0.0, "unlimited_credits": True}
        self.price = 0.002
        self.calls, self.jobs = [], {}
        self.create, self.pending, self.result, self.refund = [], 2, "completed", True
        self.usage = None
        self.file = "with_audio.mp4"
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
                with fake.lock:
                    fake.calls.append((self.command, self.path, dict(self.headers), body))
                    fake.answer(self, self.command, self.path, body)
            do_GET = do_POST = handle_any

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.files = self.url
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def posts(self):
        return [c for c in self.calls if c[:2] == ("POST", "/v1/videos")]

    @staticmethod
    def read(headers, body):
        """(các trường, danh sách file) của một yêu cầu tạo, dù là JSON hay multipart."""
        kind = headers["Content-Type"]
        if kind == "application/json":
            return json.loads(body), []
        fields, files = {}, []
        for part in message_from_bytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + body).get_payload():
            name, filename, data = part.get_param("name", header="content-disposition"), part.get_filename(), part.get_payload(decode=True)
            if filename:
                files.append((name, filename, part.get_content_type(), data))
            else:
                fields[name] = data.decode()
        return fields, files

    def answer(self, h, method, path, body):
        if path.startswith("/files/"):
            return h.reply(200, (FIXTURES / self.file).read_bytes())
        if h.headers.get("Authorization") != f"Bearer {KEY}":
            return h.reply(401, error("invalid_api_key", f"bad key {h.headers.get('Authorization')}"))
        if path == "/v1/usage":
            return h.reply(200, self.usage or {"success": True, "message": "", "data": {"token": self.token, "user": {"remaining_credits": round(self.credits, 8), "used_credits": 1.0}}})
        if (method, path) == ("POST", "/v1/videos"):
            how = self.create.pop(0) if self.create else "ok"
            if isinstance(how, tuple):
                return h.reply(*how)
            fields, _ = self.read(h.headers, body)
            cost = int(fields["seconds"]) * self.price
            self.credits -= cost
            task = "task_" + uuid.uuid4().hex
            self.jobs[task] = {"id": task, "seconds": int(fields["seconds"]), "cost": cost, "polls": 0, "done": False}
            if how == "drop":
                return h.drop()
            return h.reply(200, {"id": task, "object": "video", "model": fields["model"], "status": "queued", "progress": 0, "created_at": 1, "resolution": "720p"})
        job = self.jobs.get(path.split("/")[3])
        if job is None:
            return h.reply(400, error("task_not_exist"))
        if path.endswith("/content"):
            return h.reply(302, b"", {"Location": f"{self.files}/files/x"})
        base = {"id": job["id"], "object": "video", "model": "muse-video-2"}
        if job["polls"] < self.pending:
            job["polls"] += 1
            return h.reply(200, {**base, "status": "in_progress" if job["polls"] > 1 else "queued", "progress": 40 * (job["polls"] - 1)})
        if self.result == "failed":
            if not job["done"] and self.refund:
                self.credits += job["cost"]
            job["done"] = True
            return h.reply(200, {**base, "status": "failed", "error": {"code": "generation_failed", "message": "model error"}})
        h.reply(200, {**base, "status": "completed", "progress": 100, "seconds": str(job["seconds"]), "size": "1280x720", "url": f"{self.files}/files/x"})

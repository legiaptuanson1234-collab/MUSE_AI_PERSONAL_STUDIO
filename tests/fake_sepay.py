"""SePay giả chạy trên máy này, trả lời theo mẫu trong docs.sepay.vn/api-giao-dich.html."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

KEY = "fake-sepay-key-for-tests-0001"


class FakeSepay:
    def __init__(self):
        self.rows, self.asked, self.status, self.next_id, self.account = [], [], 200, 1000, "0000123456"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parts = urlsplit(self.path)
                ask = {k: v[0] for k, v in parse_qs(parts.query).items()}
                outer.asked.append((self.command, parts.path, ask))
                status = 401 if self.headers.get("Authorization") != f"Bearer {KEY}" else outer.status
                body = {"status": status, "error": None if status == 200 else "loi", "messages": {"success": status == 200}}
                if status == 200:
                    since = int(ask.get("since_id", 0))
                    body["transactions"] = sorted((r for r in outer.rows if int(r["id"]) >= since), key=lambda r: -int(r["id"]))[:int(ask["limit"])]
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def pay(self, content, amount, out=0, code=None):
        self.next_id += 1
        self.rows.append({"id": str(self.next_id), "bank_brand_name": "MBBank", "account_number": self.account, "transaction_date": "2027-01-01 08:00:00",
                          "amount_out": f"{out}.00", "amount_in": amount if isinstance(amount, str) else f"{amount}.00", "accumulated": "0.00",
                          "transaction_content": content, "reference_number": "FT1", "code": code, "sub_account": None, "bank_account_id": "1"})
        return str(self.next_id)

    def close(self):
        self.server.shutdown()
        self.server.server_close()

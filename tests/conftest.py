import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Paths  # noqa: E402
from app.main import create_app  # noqa: E402
from app.providers.mock import MockProvider  # noqa: E402
from app.providers.registry import build_providers  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
BASE = "http://127.0.0.1"


@pytest.fixture
def paths(tmp_path):
    return Paths(tmp_path / "storage")


@pytest.fixture
def make_client(paths):
    """Mở Studio trên cùng thư mục lưu trữ. Gọi lại nhiều lần để giả lập tắt và mở lại."""
    def make(seconds=0.3, providers=None):
        providers = providers or {**build_providers(paths), "mock": MockProvider(seconds)}
        return TestClient(create_app(paths, providers), base_url=BASE)
    return make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


_n = 0


def body(**over):
    global _n
    _n += 1
    return {"request_id": f"request-{_n:06d}", "mode": "text_to_video", "prompt": "Một ngọn hải đăng lúc bình minh",
            "ratio": "16:9", "duration": 5, **over}


def wait_done(client, job_id, timeout=10):
    seen = []
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/api/jobs/{job_id}").json()
        if not seen or seen[-1] != (job["status"], job["progress"]):
            seen.append((job["status"], job["progress"]))
        if job["status"] in ("completed", "failed"):
            return job, seen
        time.sleep(0.03)
    raise AssertionError(f"Tác vụ không kết thúc: {seen}")

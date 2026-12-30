"""Tạo video từ nhiều ảnh: trang gửi từ hai ảnh trở lên làm ảnh mẫu. Dùng máy chủ giả, không mất tiền."""
import json
import unicodedata

import pytest
from conftest import PNG
from test_accounts import PRICE, done, order, shop  # noqa: F401  (fixture dùng lại)
from test_argolink import argo, fake, keys, ready, settled, studio, upload  # noqa: F401

from app.providers.argolink import name_images


def test_owner_sends_up_to_twenty_images(studio, fake):  # noqa: F811
    with studio() as c:
        ready(c, test_mode=False)
        [cloud] = [p for p in c.get("/api/config").json()["providers"] if p["id"] == "argolink"]
        assert cloud["max_images"] == 20  # con số trang Tạo video dùng để giới hạn
        names = [upload(c, PNG) for _ in range(21)]
        assert c.post("/api/jobs", json=argo(mode="reference_to_video", images=names)).status_code == 422
        job = settled(c, c.post("/api/jobs", json=argo(mode="reference_to_video", images=names[:20], ratio="adaptive")).json()["id"])
        assert job["status"] == "completed" and job["images"] == names[:20]
    [post] = fake.posts()
    sent = json.loads(post[3])
    assert len(sent["reference_images"]) == 20 and "start_image" not in sent


def test_customer_pays_the_same_for_many_images(shop):  # noqa: F811
    c = shop.customer(money=5000)
    names = [c.post("/api/my/uploads", content=PNG).json()["name"] for _ in range(3)]
    job = done(c, c.post("/api/my/jobs", json=order(mode="reference_to_video", images=names)).json()["id"])
    assert job["status"] == "completed" and job["images"] == names and job["price_vnd"] == 4 * PRICE
    assert c.get("/api/my").json()["balance"] == 5000 - 4 * PRICE
    [post] = shop.fake.posts()
    assert len(json.loads(post[3])["reference_images"]) == 3


@pytest.mark.parametrize("written, sent", [
    ("ảnh 1 là người mẫu, ảnh 2 là sản phẩm", "@Image 1 là người mẫu, @Image 2 là sản phẩm"),
    ("Ảnh số 1 cầm ẢNH 2. Image 3 là nền", "@Image 1 cầm @Image 2. @Image 3 là nền"),
    ("ảnh 1 người mẫu cầm ảnh 2.", "@Image 1 người mẫu cầm @Image 2."),
    (unicodedata.normalize("NFD", "ảnh 1 là mèo"), "@Image 1 là mèo"),
    ("@Image 1 cạnh @Image 2", "@Image 1 cạnh @Image 2"),
    ("ảnh 4 không có", "ảnh 4 không có"),
    ("ảnh 2 người, ảnh 3 chiều, ảnh 3D, ảnh 2:3, ảnh 12", "ảnh 2 người, ảnh 3 chiều, ảnh 3D, ảnh 2:3, ảnh 12"),
])
def test_image_numbers_become_model_names(written, sent):
    assert name_images(written, 3) == sent


def test_only_the_request_is_translated(shop):  # noqa: F811
    """Người dùng vẫn thấy lại đúng lời mình viết."""
    c = shop.customer(money=5000)
    names = [c.post("/api/my/uploads", content=PNG).json()["name"] for _ in range(2)]
    text = "Ảnh 1 là người mẫu, ảnh 2 là sản phẩm"
    job = done(c, c.post("/api/my/jobs", json=order(mode="reference_to_video", prompt=text, images=names)).json()["id"])
    assert job["prompt"] == text
    assert json.loads(shop.fake.posts()[0][3])["prompt"] == "@Image 1 là người mẫu, @Image 2 là sản phẩm"

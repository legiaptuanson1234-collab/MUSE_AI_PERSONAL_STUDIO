"""Giọng nói trong trang Quy trình: câu dặn phải qua được luật nội dung, và file giọng của khách phải tới máy chủ tạo video."""
import json

from test_accounts import done, order, shop  # noqa: F401
from test_argolink import JPG, WAV, argo, fake, keys, ready, settled, studio  # noqa: F401
from test_languages import WORDS

from app import content_rules

VOICE = [k for k in WORDS if k.startswith(("@Audio {0}", "nhân vật nói bằng đúng giọng này", "Không lấy giọng nói trong video mẫu"))]


def test_voice_instructions_pass_the_content_rules():
    assert len(VOICE) == 4
    for key in VOICE:
        for text in (key, *WORDS[key]):
            assert content_rules.check(text) is None, text


def test_customer_voice_reaches_the_supplier(shop):  # noqa: F811
    c = shop.customer(money=100_000)
    image, voice = (c.post("/api/my/uploads", content=x).json()["name"] for x in (JPG, WAV))
    r = c.post("/api/my/jobs", json=order(mode="reference_to_video", images=[image], ref_audios=[voice]))
    assert r.status_code == 201, r.text
    job = done(c, r.json()["id"])
    assert job["status"] == "completed" and job["ref_audios"] == [voice]
    sent = json.loads(shop.fake.posts()[-1][3])
    assert len(sent["reference_audios"]) == 1 and len(sent["reference_images"]) == 1

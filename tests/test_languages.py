"""Trang khách bằng tiếng Anh và tiếng Trung: đủ bản dịch, và luật nội dung hiểu được tiếng Trung."""
import json
import re

import pytest
from conftest import PNG
from test_accounts import done, order, shop  # noqa: F401
from test_argolink import fake, keys, studio  # noqa: F401

from app import config, reasons, samples
from app.content_rules import check
from app.providers.argolink import name_images

LANG = (config.FRONTEND_DIR / "lang.js").read_text(encoding="utf-8")
ROW = re.compile(r'^  ("(?:[^"\\]|\\.)*"): (\[.*\]),$', re.M)
WORDS, SERVER = ({json.loads(k): json.loads(v) for k, v in ROW.findall(part)} for part in LANG.split("const SERVER = "))
VIETNAMESE = re.compile(r"[ăâđêôơưĂÂĐÊÔƠƯạ-ỹẠ-Ỹ]")
# Chỉ chủ Studio thấy, nên để tiếng Việt.
OWNER_ONLY = ("Tạo tài khoản chủ", "Chỉ làm một lần.", "Hãy ghi lại mật khẩu.", "Bạn là chủ Studio", "Nhập tài khoản nhận tiền", "Về trang quản lý", "Bạn đang xem trang của khách")


def test_every_translation_is_complete():
    assert len(WORDS) > 400 and len(SERVER) > 90
    for key, value in {**WORDS, **SERVER}.items():
        assert len(value) == 2 and all(value), key
        for text in value:
            assert not VIETNAMESE.search(text), text
            assert set(re.findall(r"\{(\d)", text)) == set(re.findall(r"\{(\d)", key)), key


@pytest.mark.parametrize("name", ["khach.js", "hangloat.js", "quytrinh.js", "demo.js", "auth.js"])
def test_no_untranslated_text_on_customer_pages(name):
    source = (config.FRONTEND_DIR / name).read_text(encoding="utf-8")
    for text in map(json.loads, re.findall(r'\btr\(("(?:[^"\\]|\\.)*")\)', source)):
        assert text in WORDS or text.startswith(OWNER_ONLY), text
    bare = [t for t in re.findall(r'(?<!\btr\()"((?:[^"\\\n]|\\.)*)"', re.sub(r"(?m)^\s*(//|/\*\*).*$", "", source)) if VIETNAMESE.search(t) and "`" not in t and "${" not in t]
    assert [t for t in bare if t != "Thưởng nạp "] == []


def test_server_messages_customers_see_are_translated():
    for title, customer, _ in reasons.REASONS.values():
        assert title in SERVER and customer in SERVER
    for _, title, note, prompt, *_ in samples.SEED[1:]:
        assert title in SERVER and note in SERVER and prompt in SERVER


def test_language_file_is_public_and_names_no_supplier(shop):  # noqa: F811
    from fastapi.testclient import TestClient
    page = TestClient(shop.app, base_url="http://127.0.0.1").get("/lang.js", follow_redirects=False)
    assert page.status_code == 200 and "argolink" not in page.text.lower() and "http" not in page.text.lower()


@pytest.mark.parametrize("prompt", ["一位女士拿着洗面奶微笑，镜头缓慢推近", "图1是模特，图2是产品", "士兵手持步枪站在雨中", "孩子们在公园踢足球", "裸色口红产品视频", "清炒猪内脏，热气腾腾",
                                    "反恐警察训练", "电影感夜景，霓虹灯", "成年女模特走在街上", "宝宝在阳光下微笑", "25岁女士在海边", "三十五岁男士喝咖啡", "制作一杯拿铁", "小狗玩水枪"])
def test_ordinary_chinese_passes(prompt):
    assert check(prompt) is None


@pytest.mark.parametrize("rule, prompt", [("sexual", "裸体女人"), ("sexual", "裸 体 女人"), ("sexual", "裸體女人"), ("sexual", "她脱光了"), ("minor", "少女穿比基尼"), ("minor", "15岁女生很性感"), ("minor", "裸体的孩子"),
                                          ("gore", "男人自杀"), ("gore", "血腥的战场"), ("hate", "纳粹旗帜"), ("weapons", "如何制作炸弹"), ("weapons", "自制手枪教程"), ("weapons", "制造冰毒"),
                                          ("impersonation", "把他的脸换成明星的脸"), ("impersonation", "换脸视频"), ("impersonation", "特朗普跳舞"), ("evasion", "绕过审核")])
def test_banned_chinese_is_caught(rule, prompt):
    assert check(prompt).rule == rule


@pytest.mark.parametrize("written, sent", [("图1是模特，图2是产品", "@Image 1 是模特， @Image 2 是产品"), ("第1张图是模特", "@Image 1 是模特"), ("图片3不存在", "图片3不存在"),
                                           ("Picture 1 is the model, photo 2 is the product", "@Image 1 is the model, @Image 2 is the product"), ("a photo 2 people love", "a photo 2 people love")])
def test_foreign_image_numbers(written, sent):
    assert name_images(written, 2) == sent


def test_chinese_order_reaches_the_supplier(shop):  # noqa: F811
    c = shop.customer(money=5000)
    names = [c.post("/api/my/uploads", content=PNG).json()["name"] for _ in range(2)]
    job = done(c, c.post("/api/my/jobs", json=order(mode="reference_to_video", prompt="图1是模特，图2是产品", images=names)).json()["id"])
    assert job["prompt"] == "图1是模特，图2是产品"
    assert json.loads(shop.fake.posts()[0][3])["prompt"].startswith("@Image 1 是模特")


def test_translated_examples_pass_the_content_rules():
    examples = [t for v in (*WORDS.values(), *SERVER.values()) for t in v if re.search("Sound:|声音：|Subtitles for every|每句对白", t)]
    assert len(examples) > 30 and [t for t in examples if check(t)] == []

"""Chạy sau proxy trên tên miền thật: nhận đúng tên miền, lấy đúng IP khách, và không để người lạ thành chủ."""
import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.main import create_app
from app.providers.registry import build_providers

SITE = "https://muse.giaptex.com"
OWNER = {"username": "chu", "password": "mat-khau-chu-1"}
CODE = "ma-thiet-lap-de-thu"
NAMES = ("STUDIO_ALLOWED_HOSTS", "STUDIO_LOCAL_ONLY", "STUDIO_SETUP_TOKEN", "STUDIO_IN_DOCKER")


@pytest.fixture
def start(paths, monkeypatch):
    """Mở Studio với đúng các biến môi trường đã cho."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)

    def make(**env):
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        return create_app(paths, build_providers(paths))
    return make


def at(app, url=SITE, ip="172.18.0.1", **headers):
    return TestClient(app, base_url=url, client=(ip, 50000), headers=headers)


# --- Tên miền ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("env", [{}, {"STUDIO_ALLOWED_HOSTS": ""}, {"STUDIO_ALLOWED_HOSTS": " , ,"}])
def test_only_this_machine_by_default(start, env):
    app = start(**env)
    assert at(app).get("/api/health").status_code == 400
    for url in ("http://127.0.0.1:8765", "http://localhost:8765"):
        assert at(app, url).get("/api/health").status_code == 200


def test_listed_hosts_are_added(start):
    app = start(STUDIO_ALLOWED_HOSTS=" muse.giaptex.com, ,studio.giaptex.com ")
    for url in (SITE, "https://studio.giaptex.com", "http://127.0.0.1:8765", "http://localhost:8765"):
        assert at(app, url).get("/api/health").status_code == 200
    for url in ("https://giaptex.com", "https://xau.muse.giaptex.com", "https://muse.giaptex.com.xau.com"):
        assert at(app, url).get("/api/health").status_code == 400


# --- IP khách sau proxy ----------------------------------------------------------------------------------


def behind_proxy(app, visitor):
    """Đường đi thật: uvicorn với FORWARDED_ALLOW_IPS=*, proxy ghi đè X-Forwarded-For bằng IP khách."""
    return at(ProxyHeadersMiddleware(app, "*"), **{"X-Forwarded-For": visitor, "X-Forwarded-Proto": "https", "Origin": SITE})


def signup(c, name):
    return c.post("/api/auth/signup", json={"username": name, "password": "mat-khau-khach", "accepted_rules": True})


def test_visitor_ip_is_used_for_one_account_per_ip(start):
    app = start(STUDIO_ALLOWED_HOSTS="muse.giaptex.com", STUDIO_SETUP_TOKEN=CODE)
    owner = behind_proxy(app, "198.51.100.1")
    r = owner.post("/api/auth/setup", json={**OWNER, "setup_code": CODE})
    assert r.status_code == 201 and "secure" in r.headers["set-cookie"].lower()
    assert signup(behind_proxy(app, "203.0.113.7"), "mot").status_code == 201
    again = signup(behind_proxy(app, "203.0.113.7"), "hai")
    assert again.status_code == 409 and "Mạng này" in again.json()["detail"]
    assert signup(behind_proxy(app, "203.0.113.8"), "baba").status_code == 201
    assert signup(behind_proxy(app, "2001:db8:1:2::5"), "bon").status_code == 201
    assert signup(behind_proxy(app, "2001:db8:1:2::9"), "nam").status_code == 409  # cùng một nhà
    seen = {u["username"]: u["signup_ip"] for u in owner.get("/api/admin/users").json() if u["role"] != "owner"}
    assert seen == {"mot": "203.0.113.7", "baba": "203.0.113.8", "bon": "2001:db8:1:2::/64"}


def test_without_forwarded_ip_everyone_shares_the_docker_address(start):
    """Quên FORWARDED_ALLOW_IPS thì khách thứ hai bị từ chối, chứ không phải giới hạn mất tác dụng."""
    app = start(STUDIO_ALLOWED_HOSTS="muse.giaptex.com", STUDIO_SETUP_TOKEN=CODE)
    at(app).post("/api/auth/setup", json={**OWNER, "setup_code": CODE})
    assert signup(at(app, **{"X-Forwarded-For": "203.0.113.7"}), "mot").status_code == 201
    assert signup(at(app, **{"X-Forwarded-For": "203.0.113.8"}), "hai").status_code == 409


def test_other_sites_still_cannot_send_requests(start):
    app = start(STUDIO_ALLOWED_HOSTS="muse.giaptex.com")
    assert at(app, Origin="https://xau.com").get("/api/auth/state").status_code == 403
    assert at(app, Origin=SITE).get("/api/auth/state").status_code == 200


# --- Chưa có chủ trên mạng công cộng ------------------------------------------------------------------------


@pytest.mark.parametrize("env", [{"STUDIO_ALLOWED_HOSTS": "muse.giaptex.com"}, {"STUDIO_IN_DOCKER": "1", "STUDIO_ALLOWED_HOSTS": "muse.giaptex.com"},
                                 {"STUDIO_IN_DOCKER": "1"}, {"STUDIO_SETUP_TOKEN": CODE}])
def test_everything_is_locked_until_there_is_an_owner(start, env):
    app = start(**env)
    c = at(app, "http://127.0.0.1:8765")
    every = {(m, r.path) for r in app.routes for m in getattr(r, "methods", None) or ()}
    every |= {("PUT", "/api/argolink/key"), ("PUT", "/api/apimax/key"), ("GET", "/api/settings"), ("POST", "/api/jobs"), ("GET", "/media/videos/a.mp4")}
    checked = 0
    for method, path in every:
        if not path.startswith(("/api/", "/media/")) or path == "/api/health" or (method, path) in {("GET", "/api/auth/state"), ("POST", "/api/auth/setup")}:
            continue
        assert c.request(method, path.replace("{", "").replace("}", "")).status_code == 403, (method, path)
        checked += 1
    assert checked > 5
    assert c.get("/", follow_redirects=False).headers["location"] == "/login.html"
    assert c.get("/app.js", follow_redirects=False).status_code == 303 and c.get("/login.html").status_code == 200
    assert c.get("/api/health").status_code == 200 and c.get("/api/auth/state").json()["setup_code_needed"] is True


def test_owner_needs_the_code_then_everything_opens(start):
    app = start(STUDIO_ALLOWED_HOSTS="muse.giaptex.com", STUDIO_SETUP_TOKEN=CODE)
    c = at(app)
    for wrong in ({}, {"setup_code": ""}, {"setup_code": "doan-mo"}, {"setup_code": "mã có dấu"}):
        r = c.post("/api/auth/setup", json={**OWNER, **wrong})
        assert r.status_code == 403 and CODE not in r.text
    assert CODE not in c.get("/api/auth/state").text
    assert c.post("/api/auth/setup", json={**OWNER, "setup_code": CODE}).status_code == 201
    state = c.get("/api/auth/state").json()
    assert state["accounts_on"] and not state["setup_code_needed"] and c.get("/api/settings").status_code == 200
    assert at(app).post("/api/auth/setup", json={**OWNER, "username": "ke.gian", "setup_code": CODE}).status_code == 409
    assert at(app).get("/api/settings").status_code == 401


def test_guessing_the_code_is_limited(start):
    c = at(start(STUDIO_ALLOWED_HOSTS="muse.giaptex.com", STUDIO_SETUP_TOKEN=CODE))
    codes = [c.post("/api/auth/setup", json={**OWNER, "setup_code": f"doan-{i}"}).status_code for i in range(11)]
    assert codes == [403] * 10 + [429]


@pytest.mark.parametrize("env", [{}, {"STUDIO_SETUP_TOKEN": "ngan"}])
def test_code_is_printed_once_when_not_given(start, capsys, env):
    app = start(STUDIO_ALLOWED_HOSTS="muse.giaptex.com", **env)
    with at(app) as c:
        code = capsys.readouterr().out.split("Mã thiết lập: ")[1].split()[0]
        assert len(code) >= 20 and c.post("/api/auth/setup", json={**OWNER, "setup_code": "ngan"}).status_code == 403
        assert c.post("/api/auth/setup", json={**OWNER, "setup_code": code}).status_code == 201
    with at(start()) as c:  # mở lại khi đã có chủ: không in gì, không khoá
        assert "Mã thiết lập" not in capsys.readouterr().out
        assert c.get("/api/auth/state").json()["setup_code_needed"] is False


@pytest.mark.parametrize("env", [{}, {"STUDIO_IN_DOCKER": "1", "STUDIO_LOCAL_ONLY": "1"}])
def test_private_machine_works_as_before(start, capsys, env):
    with at(start(**env), "http://127.0.0.1:8765") as c:
        assert "thiết lập" not in capsys.readouterr().out
        assert c.get("/api/settings").status_code == 200 and c.get("/").status_code == 200
        assert c.post("/api/auth/setup", json=OWNER).status_code == 201

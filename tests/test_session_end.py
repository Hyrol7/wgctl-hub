"""A session ends by itself: when its time is over (without any request) and when the WireGuard tunnel is lost or made
again. The open page asks /api/session, which does not prolong the session."""
import json
import time

import pytest

from conftest import PASSWORD, Client
from test_panel import logged_in
from test_passkeys import va as _va

va = _va                                                      # the module-scoped fixture
KEY, ROUTER, LAPTOP = "10.77.0.10", "10.77.0.2", "192.168.1.20"


@pytest.fixture
def hub(va, monkeypatch):
    """The panel module with wgctl's answers under the test's control."""
    g = va["watch_sessions"].__globals__
    t = int(time.time())
    data = {"list": [{"name": "phone", "ip": KEY, "status": "active", "endpoint": "203.0.113.5:4000", "last_seen": t}],
            "location": [{"name": "home", "ip": ROUTER, "endpoint": "198.51.100.9:13231", "handshake": t, "devices": [{"ip": LAPTOP}]}]}
    monkeypatch.setitem(g, "wgj", lambda *a: data[a[0]])
    g["SESSIONS"].clear()
    g["ENDED"].clear()
    yield g, data
    g["SESSIONS"].clear()


def test_time_is_over_without_a_request(hub):
    g, _ = hub
    a, b, c = (g["new_session"](KEY, "ua", 1) for _ in range(3))
    g["SESSIONS"][a]["seen"] -= g["IDLE_SEC"] + 1
    g["SESSIONS"][b]["created"] -= g["MAX_SEC"] + 1
    g["watch_sessions"]()
    assert list(g["SESSIONS"]) == [c] and g["ENDED"][a][0] == g["ENDED"][b][0] == "time"


def test_tunnel_made_again(hub):
    g, data = hub
    k, r, d = (g["new_session"](ip, "ua", 1) for ip in (KEY, ROUTER, LAPTOP))
    g["watch_sessions"]()
    g["watch_sessions"]()
    assert len(g["SESSIONS"]) == 3, "nothing changed"
    data["list"][0]["endpoint"] = "(none)"
    g["watch_sessions"]()
    assert k in g["SESSIONS"], "wg0 was restarted on the hub: not known yet"
    data["list"][0]["endpoint"] = "203.0.113.5:4001"
    g["watch_sessions"]()
    assert k not in g["SESSIONS"] and g["ENDED"][k][0] == "tunnel" and {r, d} == set(g["SESSIONS"])
    data["location"][0]["endpoint"] = "198.51.100.77:13231"
    g["watch_sessions"]()
    assert not g["SESSIONS"], "the router's tunnel carries everybody behind it"


def test_tunnel_is_down(hub):
    g, data = hub
    k = g["new_session"](KEY, "ua", 1)
    data["list"][0]["last_seen"] -= g["TUNNEL_SEC"] + 5
    g["watch_sessions"]()
    assert k in g["SESSIONS"], "just signed in"
    g["SESSIONS"][k]["created"] -= g["TUNNEL_SEC"] + 5
    g["watch_sessions"]()
    assert g["ENDED"][k][0] == "tunnel"


def test_tunnel_from_the_agents_live_line(hub, monkeypatch):
    """The agent tells endpoints and handshakes; wgctl is asked again only after the settings changed."""
    g, data = hub
    t, calls = int(time.time()), []
    monkeypatch.setitem(g, "wgj", lambda *a: calls.append(a[0]) or data[a[0]])
    line = {"v": "1-1-1", "wg": True, "p": {"c/phone": [t, 1, 1], "l/home": [t, 1, 1]},
            "e": {"c/phone": "203.0.113.5:4000", "l/home": "198.51.100.9:13231"}}
    monkeypatch.setitem(g, "live_once", lambda: line)
    g["_known"].update(v=None, ips={})
    k, d = g["new_session"](KEY, "ua", 1), g["new_session"](LAPTOP, "ua", 1)
    g["watch_sessions"]()
    line["v"] = "1-2-3"
    g["watch_sessions"]()
    assert calls == ["list", "location"] and len(g["SESSIONS"]) == 2
    line["e"]["c/phone"] = "203.0.113.5:4001"
    g["watch_sessions"]()
    assert list(g["SESSIONS"]) == [d] and g["ENDED"][k][0] == "tunnel"
    line["v"] = "2-2-3"
    g["watch_sessions"]()
    assert len(calls) == 4, "settings changed"
    g["_known"].update(v=None, ips={})


def test_page_asks_and_the_sign_in_page_explains(panel):
    panel.hub.set_online("phone", "203.0.113.5:4000")
    c, tok = logged_in(panel)
    ask = lambda how="idle": c.req("GET", "/api/session", headers={"X-Refresh": how})
    first = json.loads(ask()[2])
    time.sleep(2.1)
    later = json.loads(ask()[2])
    assert later["idle"] <= first["idle"] - 2, "asking does not prolong the session"
    assert json.loads(ask("active")[2])["idle"] > later["idle"], "work does"
    time.sleep(11)                                             # the watcher has seen the tunnel once
    panel.hub.set_online("phone", "203.0.113.5:4999")
    for _ in range(25):
        st, _, t, _ = ask()
        if st == 401:
            break
        time.sleep(1)
    assert st == 401 and json.loads(t)["why"] == "tunnel"
    assert "tunnel was lost or connected again" in c.req("GET", "/login")[2]
    assert "tunnel was lost" not in Client(panel).req("GET", "/login")[2]


def test_page_that_lost_the_hub_signs_out(panel):
    c, tok = logged_in(panel)
    assert c.req("POST", "/logout", {"csrf": "x", "why": "tunnel"})[0] == 403
    c.req("POST", "/logout", {"csrf": tok, "why": "tunnel"})
    assert c.req("GET", "/")[1] == "/login" and "tunnel was lost" in c.req("GET", "/login")[2]


@pytest.mark.parametrize("to, ok", [
    ("/keys?f=online", True), ("/settings#vps", True), ("/c/phone", True), ("/access?tab=keys&q=%D0%B0", True), ("/walls", True),
    ("//evil.example", False), ("/\\evil.example", False), ("https://evil.example", False), ("javascript:alert(1)", False),
    ("/x\r\nSet-Cookie: a=b", False), ("/login?next=/keys", False), ("/logout", False), ("/api/search", False), ('/"><script>', False),
    ("/" + "a" * 600, False), ("", False), (None, False)])
def test_return_address_stays_in_the_panel(va, to, ok):
    assert va["safe_next"](to) == (to if ok else "/")


def test_back_to_the_same_page(panel):
    c = Client(panel)
    assert c.req("GET", "/")[1] == "/login"
    loc = c.req("GET", "/keys?f=online")[1]
    assert loc == "/login?next=/keys%3Ff%3Donline"
    t = c.req("GET", loc)[2]
    assert 'name="next" value="/keys?f=online"' in t
    d = {"user": "admin", "password": PASSWORD, "next": "/keys?f=online"}
    st, _, t, _ = c.req("POST", "/login", {**d, "code": "000000"})
    assert st == 401 and 'name="next" value="/keys?f=online"' in t, "a mistake does not lose the page"
    assert c.req("POST", "/login", {**d, "code": panel.code()})[1] == "/keys?f=online"
    assert c.req("GET", loc)[1] == "/keys?f=online", "already signed in"
    assert c.req("GET", "/login?next=//evil.example")[1] == "/"
    x = Client(panel)
    assert x.req("POST", "/login", {**d, "next": "https://evil.example/", "code": panel.code()})[1] == "/"

"""The frame of the panel: grouped menu with counters, notifications and their log, one style sheet."""
import socket
import time
import json
import re

from conftest import Client


def test_menu_groups_and_counters(panel, hub_en):
    c = Client(panel)
    c.login()
    st, _, t, _ = c.req("GET", "/")
    nav = t.split('<ul class="nav">', 1)[1].split("</ul>", 1)[0]
    assert re.findall(r'<li class="nav-g">(.*?)</li>', nav) == ["Network", "Access", "System"]
    assert 'href="/keys"' in nav and '<span class="n ">' in nav
    assert 'class="tabbar"' in t and t.count("data-burger") == 1, "the phone's bar has one menu button"
    st, _, t, _ = c.req("GET", "/access")
    assert 'class="net s-' in t, "the state of the network is on every page"


def test_notifications_log(panel, hub_en):
    c = Client(panel)
    assert c.req("GET", "/api/notes")[0] in (302, 303), "only for a signed-in admin"
    c.login()
    csrf = c.csrf(c.req("GET", "/sites")[2])
    for _ in range(2):
        c.req("POST", "/sites", {"csrf": csrf, "act": "add", "name": "wiki", "backend": "http://8.8.8.8:80"})
    st, _, t, _ = c.req("GET", "/api/notes")
    notes = json.loads(t)
    assert st == 200 and len(notes) == 2 and notes[0]["k"] == "bad" and "8.8.8.8" in notes[0]["x"]


def test_no_inline_style_or_foreign_source(panel):
    c = Client(panel)
    c.login()
    for path in ("/", "/sites", "/access", "/settings?full=1"):
        t = c.req("GET", path)[2]
        assert ' style="' not in t and "<style" not in t, path
    css = c.req("GET", "/static/app.css")[2]
    assert "url(http" not in css and "@import" not in css


def test_closed_page_frees_its_live_place(panel):
    """24 pages may listen at once; a closed one must not keep its place until the next line of data (15 seconds)."""
    c = Client(panel)
    c.login()
    req = f"GET /api/live HTTP/1.1\r\nHost: x\r\nX-Forwarded-For: {c.ip}\r\nCookie: {c.cookie}\r\n\r\n".encode()

    def listen():
        s = socket.create_connection(("127.0.0.1", panel.port), 10)
        s.sendall(req)
        return s, s.recv(12)
    pages = [listen() for _ in range(24)]
    assert {x for _, x in pages} == {b"HTTP/1.0 200"} or {x for _, x in pages} == {b"HTTP/1.1 200"}
    extra, line = listen()
    extra.close()
    assert line.endswith(b"503")
    for s, _ in pages:
        s.close()
    end = time.time() + 8
    while time.time() < end:
        s, line = listen()
        s.close()
        if line.endswith(b"200"):
            break
        time.sleep(.3)
    assert line.endswith(b"200")

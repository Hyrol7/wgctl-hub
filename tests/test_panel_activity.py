"""Panel pages of 1.24: who opens what, waking a PC, the update."""
import json
import re
import sqlite3
import time

import pytest

from conftest import Client


class Page:
    def __init__(self, r):
        self.status, self.to, self.text, _ = r


class Browser(Client):
    def get(self, path):
        return Page(self.req("GET", path))

    def post(self, path, **form):
        return Page(self.req("POST", path, {"csrf": self.csrf(self.get("/keys").text), **form}))


@pytest.fixture
def client(panel):
    c = Browser(panel)
    c.login()
    return c


def fresh(panel):
    time.sleep(panel.mod["CACHE_SEC"] + .1)


def visits(hub, rows):
    """rows: (key's address, host, status)."""
    log = hub.root / "var/log/caddy/wgctl-access.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as f:
        for ip, host, status in rows:
            f.write(json.dumps({"ts": time.time() - 5, "status": status, "size": 1000, "duration": .01,
                                "request": {"client_ip": ip, "remote_ip": ip, "host": host, "method": "GET", "uri": "/secret/page"}}) + "\n")


def test_activity_page(panel, client):
    hub = panel.hub
    assert client.get("/activity").status == 200, "an empty hub"
    hub.run("site", "add", "wiki", "http://127.0.0.1:3000")
    hub.run("set", "phone", "--sites", "nas,wiki")
    ip = hub.state()["clients"]["phone"]["ip"]
    visits(hub, [(ip, "wiki.example.org", 200)] * 3 + [(ip, "wiki.example.org", 403)])
    hub.run("monitor")
    fresh(panel)
    for r in ("24h", "7d", "30d", "90d", "1y"):
        t = client.get(f"/activity?r={r}").text
        assert 'class="actm"' in t and "who=phone" in t and "secret" not in t, r
    db = sqlite3.connect(hub.root / "var/lib/wgctl/history.db")
    day = db.execute("SELECT MAX(day) FROM act").fetchone()[0]
    db.execute("INSERT INTO act VALUES (?, 'wiki', 'phone', 'olena', 5, 0, 0, 1, 1)", (day,))
    db.commit()
    db.close()
    fresh(panel)
    t = client.get("/activity").text
    keys, users = t.split('class="actm"')[1:]
    assert "u%3Aolena" not in keys.split("</table>")[0] and 'data-k="phone"' in keys, "accounts are not among the keys"
    assert 'data-k="u:olena"' in users and 'data-k="phone"' not in users, "keys are not among the accounts"
    assert "<h1>wiki</h1>" in client.get("/activity?site=wiki").text, "the page of a site is named after it"
    t = client.get("/activity?who=phone").text
    assert 'class="day"' in t and 'class="actm"' not in t
    assert not re.search(r'<[^>]+ style="', t), "CSP forbids inline styles"
    for bad in ("who=<script>alert(1)</script>", "who=--json", "site=--json", "place=../x", "r=5y", "who=u:nobody", "site=nosite", "place=nowhere"):
        r = client.get("/activity?" + bad.replace("<", "%3C").replace(">", "%3E"))
        assert r.status == 200 and "<script>alert" not in r.text, bad


@pytest.fixture
def pc(panel, client):
    hub = panel.hub
    hub.run("location", "device-add", "home", "pc", "--ip", "192.168.1.20", "--pinned")
    fresh(panel)
    return client


def test_wake_from_the_location_page(panel, pc):
    hub = panel.hub
    url = "/l/home/pc"
    pc.post(url, act="wake_set", mac="zz", wake_ip="192.168.1.254")
    assert not hub.state()["locations"]["home"]["devices"]["pc"].get("mac"), "a wrong MAC is refused"
    pc.post(url, act="wake_set", mac="AA-BB-CC-DD-EE-01", wake_ip="192.168.1.254")
    assert hub.state()["locations"]["home"]["devices"]["pc"]["mac"].lower() == "aa:bb:cc:dd:ee:01"
    t = pc.get(url).text
    assert "FF:FF:FF:FF:FF:FF" in t and 'value="wake"' in t
    assert 'value="wake"' in pc.get("/l/home").text
    pc.post(url, act="wake", back="1")
    t = pc.get("/l/home").text
    assert "data-poll" in t and 'value="wake"' not in t, "waiting for the PC"
    (hub.root / "fake-awake.json").write_text('["192.168.1.20"]')
    fresh(panel)
    t = pc.get("/l/home").text
    assert "data-poll" not in t and 'class="pill ok"' in t, "it answered"
    pc.post(url, act="wake_off")
    assert not hub.state()["locations"]["home"]["devices"]["pc"].get("mac")


def test_update_needs_a_code_and_an_offered_version(panel, client):
    hub = panel.hub
    (hub.root / "fake-releases.json").write_text(json.dumps([{"tag_name": "v99.0.0", "published_at": "2027-01-03T10:00:00Z"}]))
    (hub.root / "fake-changelog.json").write_text(json.dumps("## 99.0.0\n\n- <img src=x onerror=alert(1)> **new**\n"))
    client.post("/update", act="check_new")
    t = client.get("/update").text
    assert "99.0.0" in t and "<b>new</b>" in t and "<img src=x" not in t
    cmd = hub.root / "update-cmd.json"
    client.post("/update", act="start", version="99.0.0")
    client.post("/update", act="start", version="99.0.0", code="000000")
    assert not cmd.exists(), "without a right code nothing starts"
    client.post("/update", act="start", version="98.0.0", code=panel.code())
    assert not cmd.exists(), "only the offered version"
    client.post("/update", act="start", version="99.0.0")         # confirmed a moment ago
    assert "v99.0.0" in json.loads(cmd.read_text())
    t = client.get("/update").text
    assert "data-poll" in t and 'value="start"' not in t

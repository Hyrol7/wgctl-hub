"""Sign-ins to Authelia: sessions of one person can be ended, a blocked person let in again, a new admin has a second factor."""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import socket
import sqlite3
import tempfile
import threading
import time

import pytest
from conftest import REPO, Client
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SECRET = b"s" * 40


class FakeRedis:
    """The commands wgctl uses, over a unix socket."""
    def __init__(self, path):
        self.data = {}
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(path)
        self.srv.listen(4)
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            with c, c.makefile("rb") as f:
                while head := f.readline():
                    args = []
                    for _ in range(int(head[1:])):
                        n = int(f.readline()[1:])
                        args.append(f.read(n + 2)[:-2])
                    c.sendall(self.do(args))

    def do(self, a):
        bulk = lambda x: b"$-1\r\n" if x is None else b"$%d\r\n%s\r\n" % (len(x), x)
        if a[0] == b"PING":
            return b"+PONG\r\n"
        if a[0] == b"DBSIZE":
            return b":%d\r\n" % len(self.data)
        if a[0] == b"FLUSHDB":
            self.data.clear()
            return b"+OK\r\n"
        if a[0] == b"GET":
            return bulk(self.data.get(a[1]))
        if a[0] == b"DEL":
            return b":%d\r\n" % (self.data.pop(a[1], None) is not None)
        if a[0] == b"SCAN":                     # in two parts, like a real one with many keys
            if a[1] == b"0":
                keys = sorted(k for k in self.data if k.startswith(a[3].rstrip(b"*")))
                part, cur, self.rest = keys[:3], b"7", keys[3:]
            else:
                part, cur = self.rest, b"0"
            return b"*2\r\n" + bulk(cur) + b"*%d\r\n" % len(part) + b"".join(map(bulk, part))
        return b"-ERR unknown\r\n"


@pytest.fixture
def wg(tmp_path, monkeypatch):
    monkeypatch.setenv("WGCTL_ROOT", str(tmp_path))
    loader = importlib.machinery.SourceFileLoader("wgctl_sessions", str(REPO / "src/wgctl"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("wgctl_sessions", loader))
    loader.exec_module(mod)
    return mod


@pytest.fixture
def redis(wg, monkeypatch):
    with tempfile.TemporaryDirectory() as d:                       # a short path: a socket has at most 107 characters
        monkeypatch.setattr(wg, "SESS_SOCK", d + "/r.sock")
        r = FakeRedis(d + "/r.sock")
        os.makedirs(os.path.dirname(wg.SSO_STORAGE_KEY))
        with open(wg.authelia_env()["AUTHELIA_SESSION_SECRET_FILE"], "wb") as f:
            f.write(SECRET + b"\n")
        for key, user, secret in (("a1", "anna", SECRET), ("a2", "anna", SECRET), ("b", "bob", SECRET), ("ann", "ann", SECRET),
                                  ("visitor", "", SECRET), ("foreign", "bob", b"x" * 40)):
            text = b"\x81\xa1u" + json.dumps({"Username": user, "Groups": ["anna"]}, separators=(",", ":")).encode()
            r.data[b"authelia-session:" + key.encode()] = b"n" * 12 + AESGCM(hashlib.sha256(secret).digest()).encrypt(b"n" * 12, text, None)
        r.data[b"other:key"] = b"1"
        yield r
        r.srv.close()


def left(r):
    return {k.decode().split(":")[1] for k in r.data}


def test_sessions_of_one_person_end(wg, redis):
    assert wg.sessions_end("anna") == 3                            # two of anna and the one nobody can read
    assert left(redis) == {"b", "ann", "visitor", "key"}


def test_without_the_secret_every_session_ends(wg, redis):
    os.remove(wg.authelia_env()["AUTHELIA_SESSION_SECRET_FILE"])
    wg.sessions_end("anna")
    assert not redis.data


def test_a_dead_redis_is_said_aloud(wg, monkeypatch, capsys):
    monkeypatch.setattr(wg, "sessions_on", lambda st: True)
    monkeypatch.setattr(wg, "DRY", False)
    monkeypatch.setattr(wg, "SESS_SOCK", "/nonexistent/r.sock")
    monkeypatch.setattr(wg, "run", lambda *a, **k: pytest.fail("no restart: it would not end these sessions"))
    with pytest.raises(SystemExit) as e:
        wg.authelia_sign_out({}, "anna")
    assert "wgctl-sessions" in f"{e.value}{capsys.readouterr().err}"


def test_on_and_off(hub_en):
    hub_en.run("sso", "user", "add", "anna", "--password-stdin", input="long-enough-password\n")
    base, unit = hub_en.root / "etc/authelia/wgctl.yml", hub_en.root / "etc/systemd/system/wgctl-sessions.service"
    drop = hub_en.root / "etc/systemd/system/authelia.service.d/wgctl-oidc.conf"
    hub_en.run("sso", "sessions", "on")
    assert "redis.sock" in base.read_text() and "--port 0 " in unit.read_text() and "Wants=wgctl-sessions.service" in drop.read_text()
    assert json.loads(hub_en.run("sso", "--json").stdout)["sessions"] is True
    unit.unlink()                                                  # a backup restored on a VPS without Redis
    hub_en.run("sso", "user", "set", "anna", "--display", "Anna")
    assert json.loads(hub_en.run("sso", "--json").stdout)["sessions"] is False
    hub_en.run("sso", "sessions", "on")
    hub_en.run("sso", "sessions", "off")
    assert "redis" not in base.read_text() and not unit.exists() and "wgctl-sessions" not in drop.read_text()


def test_own_redis_of_the_owner_is_left_alone(hub_en):
    hub_en.run("sso", "user", "add", "anna", "--password-stdin", input="long-enough-password\n")
    p = hub_en.root / "etc/authelia/configuration.yml"
    p.write_text("session:\n  redis:\n    host: 127.0.0.1\n")
    assert "redis" in hub_en.run("sso", "sessions", "on", ok=False).stderr
    assert not (hub_en.root / "etc/systemd/system/wgctl-sessions.service").exists()


def test_panel(panel):
    h, c = panel.hub, Client(panel)
    c.login()
    tok = c.csrf(c.req("GET", "/users")[2])
    c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "anna", "password": "long-enough-password"})
    t = c.req("GET", "/users/anna")[2]
    assert "Sign out everywhere" in t and "All SSO users sign in again" in t
    c.req("POST", "/users/anna", {"csrf": tok, "act": "signout"})
    assert "all SSO users sign in again" in c.req("GET", "/users/anna")[2]
    assert "wgctl sso sessions on" in c.req("GET", "/settings?part=sso")[2]
    h.run("sso", "sessions", "on")
    time.sleep(3.2)
    assert "Their open sessions will end" in c.req("GET", "/users/anna")[2]


BANNED = """CREATE TABLE banned_user (id INTEGER PRIMARY KEY, time TIMESTAMP, expires TIMESTAMP NULL, expired TIMESTAMP NULL,
            revoked BOOLEAN NOT NULL DEFAULT FALSE, username VARCHAR(100) NOT NULL, source VARCHAR(10), reason VARCHAR(100))"""


def ban(hub, rows):
    p = hub.root / "var/lib/authelia/db.sqlite3"
    p.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(p)
    db.execute("DROP TABLE IF EXISTS banned_user")
    db.execute(BANNED)
    for user, left_s, revoked in rows:
        till = None if left_s is None else time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + left_s)) + ".187090194+00:00"
        db.execute("INSERT INTO banned_user (username, expires, revoked) VALUES (?, ?, ?)", (user, till, revoked))
    db.commit()
    db.close()


def test_blocked_people(panel):
    h, c = panel.hub, Client(panel)
    c.login()
    for n in ("anna", "bob", "carl", "dave"):
        h.run("sso", "user", "add", n, "--password-stdin", input="long-enough-password\n")
    who = lambda: {u["name"]: u["blocked"] for u in json.loads(h.run("sso", "user", "list", "--json").stdout) if u["blocked"]}
    assert who() == {}                                             # no database yet
    ban(h, [("anna", 600, 0), ("bob", -5, 0), ("carl", 600, 1), ("dave", None, 0), ("nobody", 600, 0)])
    got = who()
    assert set(got) == {"anna", "dave"} and abs(got["anna"]["until"] - time.time() - 600) < 5 and got["dave"]["until"] == 0
    time.sleep(3.2)                                                # the panel keeps what it has read for three seconds
    t = c.req("GET", "/users/anna")[2]
    assert "Sign-in blocked" in t and 'value="unblock"' in t
    assert 'value="unblock"' not in c.req("GET", "/users/bob")[2]
    assert "Blocked" in c.req("GET", "/users")[2]
    c.req("POST", "/users/anna", {"csrf": c.csrf(t), "act": "unblock"})
    assert "unblocked" in c.req("GET", "/users/anna")[2]
    assert "not blocked" in h.run("sso", "user", "unblock", "bob").stdout


def test_a_new_admin_has_a_second_factor(hub_en):
    add = lambda n, *x: hub_en.run("sso", "user", "add", n, "--password-stdin", *x, input="long-enough-password\n")
    mfa = lambda: {u["name"]: u["mfa"] for u in json.loads(hub_en.run("sso", "user", "list", "--json").stdout)}
    add("anna", "--role", "admin")
    add("old", "--role", "admin")
    p = hub_en.root / "etc/authelia/configuration.yml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("access_control:\n  default_policy: one_factor\n  rules:\n    - domain: '*.example.org'\n      subject: 'group:admin'\n      policy: two_factor\n")
    hub_en.run("sso", "user", "set", "old", "--2fa", "off")          # from here on it is chosen per user
    add("bob", "--role", "admin")
    add("carl")
    assert mfa() == {"anna": True, "old": False, "bob": True, "carl": False}
    hub_en.run("sso", "user", "set", "carl", "--role", "admin")
    hub_en.run("sso", "user", "set", "old", "--role", "admin", "--display", "Old")    # the same role: the choice of the owner stays
    assert mfa()["carl"] is True and mfa()["old"] is False
    add("dave")
    hub_en.run("sso", "user", "set", "dave", "--role", "admin", "--2fa", "off")
    assert mfa()["dave"] is False


def keep(r, user, n, **f):
    """A session as Authelia 4.39 writes it: msgpack around the JSON."""
    now = int(time.time())
    body = json.dumps({"CookieDomain": "example.org", "Username": user, "KeepMeLoggedIn": False, "LastActivity": now, "FirstFactorAuthnTimestamp": now - 600,
                       "SecondFactorAuthnTimestamp": 0, "Elevations": {"User": None}, **f}, separators=(",", ":")).encode()
    nonce = os.urandom(12)
    key = hashlib.sha256(SECRET).digest()
    r.data[b"authelia-session:cookie-%d" % n] = nonce + AESGCM(key).encrypt(nonce, b"\x81\xa2KV\x81\xabUserSession\xc5\x02_" + body + b"\xb4__store:expiration__\xd3", None)


def test_who_is_signed_in(wg, redis):
    now = int(time.time())
    keep(redis, "anna", 1)
    keep(redis, "anna", 2, KeepMeLoggedIn=True, LastActivity=now - 86400 * 9, SecondFactorAuthnTimestamp=now - 86400 * 9)
    keep(redis, "bob", 3, LastActivity=now - 3 * 3600)                   # Authelia ends it at the next request
    keep(redis, "", 4)
    redis.data[b"authelia-session:cookie-5"] = os.urandom(200)
    os.makedirs(os.path.dirname(wg.SSO_CONFIG), exist_ok=True)
    with open(wg.SSO_CONFIG, "w") as f:
        f.write("session:\n  expiration: 12h\n  inactivity: 2h\n")
    live = wg.sessions_live()
    assert set(live) == {"anna"} and [(x["kept"], x["second"]) for x in live["anna"]] == [(False, False), (True, True)]
    assert live["anna"][1]["last"] == 0 and live["anna"][0]["last"] >= now
    assert "cookie" not in json.dumps(live)
    for word, sec in (("5m", 300), ("'1 hour'", 3600), ('"90"', 90), ("2 days", 172800)):
        with open(wg.SSO_CONFIG, "w") as f:
            f.write(f"session:\n  inactivity: {word}\n")
        assert wg.session_idle() == sec, word
    redis.srv.close()


def test_sites_open_now(wg):
    import datetime as dt
    t = wg.now()
    day = lambda x: dt.datetime.fromtimestamp(x, wg.TZ).date().isoformat()
    db = wg.hist_db()
    with db:
        for site, who, usr, n, denied, last in (("nas", "laptop", "anna", 9, 0, t - 20), ("wiki", "web:UA", "anna", 3, 0, t - 60), ("cams", "laptop", "anna", 2, 2, t - 10),
                                                ("nas", "phone", "bob", 5, 0, t - 900), ("blog", "phone", "", 5, 0, t - 5)):
            db.execute("INSERT INTO act VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)", (day(last), site, who, usr, n, denied, last, last))
    db.close()
    assert {u: [x["site"] for x in v] for u, v in wg.sites_now().items()} == {"anna": ["nas", "wiki"]}, "neither refusals nor old visits"


def test_page_without_redis(panel):
    panel.hub.run("sso", "user", "add", "anna", "--password-stdin", input="long-enough-password\n")
    c = Client(panel)
    c.login()
    st, _, t, _ = c.req("GET", "/users/anna")
    assert st == 200 and "sudo wgctl sso sessions on" in t and 'id="now"' in t
    assert "signed in now" in c.req("GET", "/users")[2]
    out = json.loads(panel.hub.run("sso", "online", "--json").stdout)
    assert out == {"visible": False, "redis": False, "users": {}}


def test_reading_never_clears_the_cache(panel):
    """What the panel reads with wgj() must count as a read: anything else empties the page cache at every visit."""
    src = (REPO / "src/vpnadmin").read_text()
    calls = {tuple(re.findall(r'"([^"]*)"', m[1])) for m in re.finditer(r'\bwgj\(((?:\s*"[^"]*"\s*,?)+)', src)}
    assert ("sso", "online") in calls and len(calls) > 15
    assert [c for c in sorted(calls) if not panel.mod["_is_read"]([*c, "--json"])] == []


def test_looking_leaves_no_trace_in_the_journal(panel):
    """Opening pages only reads: nothing of it may look like a change made by the admin."""
    panel.hub.run("sso", "user", "add", "anna", "--password-stdin", input="long-enough-password\n")
    c = Client(panel)
    c.login()
    c.req("GET", "/")
    count = lambda: json.loads(panel.hub.run("log", "--json", "--page", "1").stdout)["total"]
    was = count()
    for u in ("/users", "/users/anna", "/apps", "/access", "/requests", "/sites", "/s/nas", "/keys", "/c/phone", "/locations", "/l/home", "/services", "/activity", "/settings", "/texts", "/update"):
        assert c.req("GET", u)[0] == 200
    assert count() == was

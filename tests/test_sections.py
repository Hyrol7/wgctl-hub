"""Sites, services and SSO users in the panel: lists by place, one list of groups, an address checked before it is saved."""
import http.server
import json
import re
import sqlite3
import threading
import time
import urllib.parse

from conftest import Client


def signed_in(panel):
    c = Client(panel)
    c.login()
    return c, c.csrf(c.req("GET", "/sites")[2])


class Moved(http.server.BaseHTTPRequestHandler):
    asked = []

    def do_HEAD(self):
        self.asked.append(self.path)
        self.send_response(302)
        self.send_header("Location", "/next")
        self.end_headers()

    def log_message(self, *a):
        pass


def target():
    srv = http.server.HTTPServer(("127.0.0.1", 0), Moved)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Moved.asked.clear()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def test_site_check_saves_nothing(hub_en):
    h = hub_en
    srv, url = target()
    before, total = h.state(), json.loads(h.run("log", "--json", "--page", "1").stdout)["total"]
    r = json.loads(h.run("site", "check", url, "--json").stdout)
    assert r["ok"] and r["code"] == 302 and Moved.asked == ["/"], "a redirect is an answer; it is not followed"
    srv.shutdown()
    srv.server_close()
    assert json.loads(h.run("site", "check", url, "--json").stdout)["ok"] is False
    for bad in ("http://8.8.8.8", "http://127.0.0.1:22", "file:///etc/passwd", "nonsense"):
        assert h.run("site", "check", bad, ok=False).returncode, f"{bad}: the rules of a new site apply"
    assert h.run("site", "check", "http://example.org", "--external", ok=False).returncode, "an external one is https only"
    assert h.state() == before
    assert json.loads(h.run("log", "--json", "--page", "1").stdout)["total"] == total, "a check is not an action"


def test_address_check_in_the_panel(panel):
    srv, url = target()
    q = "/api/try?" + urllib.parse.urlencode({"b": url})
    assert Client(panel).req("GET", q)[0] in (302, 303) and not Moved.asked, "only for a signed-in admin"
    c, _ = signed_in(panel)
    st, _, t, _ = c.req("GET", q)
    assert st == 200 and json.loads(t)["ok"] is True
    for bad in ("", "--external", "http://8.8.8.8:80", "x" * 5000, "http://127.0.0.1:22", "\x00", "http://[::1"):
        st, _, t, _ = c.req("GET", "/api/try?" + urllib.parse.urlencode({"b": bad}))
        assert st == 200 and json.loads(t)["err"], bad
    srv.shutdown()
    srv.server_close()


def test_sites_stand_by_place(panel):
    h = panel.hub
    h.run("site", "add", "wiki", "http://192.168.1.12")
    h.run("site", "add", "local", "http://127.0.0.1:5000")
    c, tok = signed_in(panel)
    t = c.req("GET", "/sites")[2]
    assert t.count('<table class="table locs ss"') == len(re.findall(r'class="kg-h', t)) >= 2, "a table for every place"
    head = re.search(r"<thead>.*?</thead>", t[t.index("locs ss"):], re.S)[0]
    assert "Runs at" not in head and "192.168.1.12" in t, "the place is the heading, the address stays under the name"
    st, _, t, _ = c.req("POST", "/sites", {"csrf": tok, "act": "add", "name": "far", "backend": "http://8.8.8.8:81", "note": "My <note>"})
    assert st == 200 and 'value="far"' in t and 'value="http://8.8.8.8:81"' in t and "My &lt;note&gt;" in t, "what was typed is not lost"
    assert "far" not in h.state()["sites"]


def test_users_have_groups_not_a_role(panel):
    h = panel.hub
    h.run("sso", "user", "add", "anna", "--role", "admin")
    h.run("sso", "user", "add", "bob", "--role", "user", "--groups", "team")
    h.run("site", "add", "wiki", "http://192.168.1.12")
    h.run("site", "set", "wiki", "--sso", "on")
    h.run("site", "set", "wiki", "--sso-groups", "editors")
    h.run("site", "grant", "wiki", "bob", "--role", "viewer", "--groups", "editors")
    c, tok = signed_in(panel)
    t = c.req("GET", "/users")[2]
    rows = t[t.index("<tbody"):t.index("</tbody>")]
    assert "anna" in rows and "admin" not in rows and "no sign-in yet" in rows
    t = c.req("GET", "/users/bob")[2]
    assert "<span class=pill>viewer</span><span class=pill>editors</span>" in t, "one list: what this site receives"
    st, _, t, _ = c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "Bad Name!", "display": "Olha", "password": "secret-secret"})
    assert st == 200 and 'value="Olha"' in t and "secret-secret" not in t, "the form comes back without the password"


def test_last_sign_in(hub_en):
    h = hub_en
    h.run("sso", "user", "add", "bob")
    assert json.loads(h.run("sso", "user", "list", "--json").stdout)[0]["last"] is None
    db = sqlite3.connect(h.root / "var/lib/wgctl/journal.db")
    now = int(time.time())
    for ago, lvl, ip in ((500, 2, "10.77.0.7"), (300, 2, "10.77.0.8"), (100, 1, "10.77.0.9")):
        db.execute("INSERT INTO j (ts,cat,lvl,src,who,ip,text,low,cmd) VALUES (?,'security',?,'sso','bob',?,'x','x','')", (now - ago, lvl, ip))
    db.commit()
    # a journal of 1.21 has no index for this: it is added by itself
    db.execute("DROP INDEX j_sso")
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()
    assert json.loads(h.run("sso", "user", "list", "--json").stdout)[0]["last"] == {"ts": now - 300, "ip": "10.77.0.8"}, "a refused one does not count"
    db = sqlite3.connect(h.root / "var/lib/wgctl/journal.db")
    assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert db.execute("SELECT 1 FROM sqlite_master WHERE name = 'j_sso'").fetchone()

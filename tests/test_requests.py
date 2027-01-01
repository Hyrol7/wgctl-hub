"""Requests from the home page: wgctl-ask (behind a public page), the spool, the answers, access for a time, the panel page."""
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import date, datetime, timedelta

import pytest

from conftest import REPO, WGCTL
from test_panel import logged_in
from test_portal import page, setup, wgctl_cf

ASK = REPO / "src" / "wgctl-ask"
DAY = 86400


def spool_dir(hub):
    d = hub.root / "var/lib/private/wgctl-ask"
    d.mkdir(parents=True, exist_ok=True)
    return d


def put(hub, *items):
    """Leave requests as wgctl-ask does, and let wgctl take them."""
    for i, (user, kind, name, *more) in enumerate(items):
        q = {"user": user, "kind": kind, "name": name, "days": 0, "note": "", **(more[0] if more else {})}
        (spool_dir(hub) / f"{time.time_ns()}-{i}.json").write_text(json.dumps(q))
    r = hub.run("request", "take")
    assert not os.listdir(spool_dir(hub)), "the spool is emptied"
    return int(re.search(r"\d+", r.stdout).group())


def reqs(hub):
    return {r["id"]: r for r in json.loads(hub.run("request", "list", "--json").stdout)}


def at(hub, ts):
    hub.env["WGCTL_NOW"] = str(int(ts))


def noon(d):
    return datetime.fromisoformat(f"{d}T12:00:00+02:00").timestamp()


@pytest.fixture
def ready(hub_en):
    """taras has one key (family-tablet, shared with ira) that opens nas and cams; cams needs a grant he does not have."""
    at(hub_en, noon("2026-02-02"))
    setup(hub_en)
    return hub_en


# ---- wgctl: what is accepted --------------------------------------------------------------------------------------

def test_request_for_a_site_opens_nothing_by_itself(ready):
    before = ready.read("/etc/caddy/wgctl.caddy")
    assert put(ready, ("taras", "site", "cams", {"note": "for  the\nreport \x07"})) == 1
    r = reqs(ready)[1]
    assert (r["user"], r["kind"], r["name"], r["state"], r["note"]) == ("taras", "site", "cams", "open", "for the report")
    assert r["need"] == ["sso"] and r["groups"] == ["admin", "user", "viewer"]
    assert ready.read("/etc/caddy/wgctl.caddy") == before
    assert "Access to cams.example.org" in page(ready, "taras") and "waiting for an answer" in page(ready, "taras")
    assert "Access to cams" not in page(ready, "ira"), "only the person who asked sees it"
    assert [x["name"] for x in json.loads(ready.run("status", "--json").stdout)["requests"]] == ["cams"]


@pytest.mark.parametrize("q", [
    ("nobody", "site", "cams"), ("taras", "root", "cams"), ("taras", "site", "nosuch"), ("taras", "site", "auth"), ("taras", "site", "blog"),
    ("taras", "extend", "olena-mac"), ("taras", "lost", "olena-mac"), ("taras", "lost", "nosuch"), ("taras", "extend", "family-tablet"),
    ("taras", "site", ["cams"]), (["taras"], "site", "cams"), ("taras", {}, "cams"), ("taras", "site", "cams", {"note": 5}),
    ("taras", "site", "../../etc/passwd"), ("--admin", "site", "cams"), (None, None, None)])
def test_what_is_not_accepted(ready, q):
    assert put(ready, q) == 0
    assert reqs(ready) == {}


def test_limits(ready):
    for n in range(7):
        ready.run("site", "add", f"x{n}", f"http://127.0.0.1:{8900 + n}")
    assert put(ready, ("taras", "site", "cams"), ("taras", "site", "cams")) == 1, "one open request about one thing"
    assert "already waiting" in page(ready, "taras")
    assert put(ready, *[("taras", "site", f"x{n}") for n in range(7)]) == 4, "five a day"
    assert "already sent 5 requests today" in page(ready, "taras")
    assert put(ready, ("taras", "lost", "family-tablet")) == 1, "a lost device is always accepted"
    ready.run("request", "refuse", "1", "--text", "Not now <b>")
    assert "Not now &lt;b&gt;" in page(ready, "taras")
    at(ready, noon("2026-02-03") - 60)
    assert put(ready, ("taras", "site", "cams")) == 0, "refused less than a day ago"
    at(ready, noon("2026-02-03") + 60)
    assert put(ready, ("taras", "site", "cams")) == 1


def test_disabled_user_cannot_ask(ready):
    ready.run("sso", "user", "set", "taras", "--disabled", "on")
    assert put(ready, ("taras", "site", "cams")) == 0


def test_spool_of_a_taken_over_helper(ready, tmp_path):
    """Its files are not trusted: links, directories, pipes, big and broken files are not read, nothing outside is touched."""
    d, secret = spool_dir(ready), tmp_path / "secret.json"
    secret.write_text(json.dumps({"user": "taras", "kind": "site", "name": "cams", "days": 0, "note": "from a link"}))
    (d / "1.json").symlink_to(secret)
    os.link(secret, d / "2.json")
    os.mkfifo(d / "3.json")
    (d / "4.json").mkdir()
    (d / "5.json").write_text("[" * 5000)
    (d / "6.json").write_text(json.dumps({"note": "x" * 9000}))
    (d / "7.json").write_bytes(b"\xff\xfe\x00")
    (d / "8.json").write_text("[1]")
    assert put(ready) == 0 and reqs(ready) == {} and secret.exists()
    d.rmdir()
    d.symlink_to(tmp_path)
    ready.run("request", "take")
    assert secret.exists() and reqs(ready) == {}, "a link in place of the spool is not followed"


# ---- wgctl: the answers -------------------------------------------------------------------------------------------

def test_access_for_a_time_closes_by_itself(ready):
    put(ready, ("taras", "site", "cams"))
    out = ready.run("request", "approve", "1", "--days", "7", "--groups", "viewer").stdout
    assert "9 February" in out
    g = ready.state()["sites"]["cams"]["sso_grants"]
    assert g["taras"]["role"] == "viewer" and g["taras"]["until"] and "until" not in g["olena"]
    assert "cams.example.org" in page(ready, "taras") and "until 9 February" in page(ready, "taras")
    assert ready.run("request", "approve", "1", ok=False).returncode != 0, "answered once"
    at(ready, noon("2026-02-09"))
    ready.run("monitor")
    assert "taras" in ready.state()["sites"]["cams"]["sso_grants"], "the whole last day counts"
    at(ready, noon("2026-02-10"))
    ready.run("monitor")
    assert set(ready.state()["sites"]["cams"]["sso_grants"]) == {"olena"}
    assert "time is over" in page(ready, "taras") and "Temporary access is over: taras, cams.example.org" in ready.run("log", "-n", "20").stdout
    at(ready, noon("2026-04-01"))
    ready.run("monitor")
    assert reqs(ready) == {}, "answers are kept for 30 days"


def test_grant_given_by_hand_stays(ready):
    put(ready, ("taras", "site", "cams"))
    ready.run("request", "approve", "1", "--days", "1", "--groups", "viewer")
    ready.run("site", "grant", "cams", "taras", "--role", "user")
    at(ready, noon("2026-03-01"))
    ready.run("monitor")
    assert ready.state()["sites"]["cams"]["sso_grants"]["taras"]["role"] == "user"


def test_vpn_site_needs_a_key_of_that_person(ready):
    ready.run("site", "add", "archive", "http://127.0.0.1:8890")
    put(ready, ("taras", "site", "archive"))
    assert reqs(ready)[1]["need"] == ["key"]
    assert "over VPN" in ready.run("request", "approve", "1", "--days", "7", ok=False).stderr
    assert ready.run("request", "approve", "1", "--keys", "olena-mac", ok=False).returncode != 0, "not his key"
    assert reqs(ready)[1]["state"] == "open"
    ready.run("request", "approve", "1", "--days", "7", "--keys", "family-tablet")
    c = ready.state()["clients"]["family-tablet"]
    assert c["sites"] == ["archive", "cams", "nas"] and list(c["until"]) == ["archive"]
    at(ready, noon("2026-02-10"))
    ready.run("monitor")
    c = ready.state()["clients"]["family-tablet"]
    assert c["sites"] == ["cams", "nas"] and not c["until"]
    # the same again, then given by hand on the Access page: stays
    put(ready, ("taras", "site", "archive"))
    ready.run("request", "approve", "2", "--days", "1", "--keys", "family-tablet")
    ready.run("access", "apply", input=json.dumps({"keys": {"family-tablet": {"grant": ["archive"]}}}))
    at(ready, noon("2026-03-01"))
    ready.run("monitor")
    assert "archive" in ready.state()["clients"]["family-tablet"]["sites"]


def test_groups_the_site_does_not_know(ready):
    put(ready, ("taras", "site", "cams"))
    before = ready.state()["sites"]
    assert ready.run("request", "approve", "1", "--groups", "wheel", ok=False).returncode != 0
    assert ready.state()["sites"] == before and reqs(ready)[1]["state"] == "open"


def test_extend_a_key_also_after_it_ended(ready):
    ready.run("set", "family-tablet", "--expires", "2026-02-05")
    ready.run("monitor")
    assert "works until 5 February, days left: 3" in page(ready, "taras") and 'value="extend"' in page(ready, "taras")
    put(ready, ("taras", "extend", "family-tablet", {"days": 30, "note": "still working"}))
    assert "request sent" in page(ready, "taras")
    ready.run("request", "approve", "1", "--days", "30")
    assert ready.state()["clients"]["family-tablet"]["expires"] == "2026-03-07", "counted from the old date"
    at(ready, noon("2026-03-10"))
    ready.run("monitor")
    assert ready.state()["clients"]["family-tablet"]["status"] == "disabled" and "has expired" in page(ready, "taras")
    put(ready, ("taras", "extend", "family-tablet", {"days": 90}))
    ready.run("request", "approve", "2", "--days", "90")
    c = ready.state()["clients"]["family-tablet"]
    assert c["status"] == "active" and c["expires"] == "2026-06-08"


def test_extending_does_not_enable_what_an_admin_disabled(ready):
    ready.run("set", "family-tablet", "--expires", "2026-02-05")
    put(ready, ("taras", "extend", "family-tablet"))
    ready.run("disable", "family-tablet", "--reason", "suspicious")
    assert ready.run("request", "approve", "1", "--days", "30", ok=False).returncode != 0
    assert ready.state()["clients"]["family-tablet"]["status"] == "disabled"
    assert put(ready, ("taras", "extend", "family-tablet")) == 0


def test_lost_device_is_disabled_by_the_admin_only(ready):
    put(ready, ("taras", "lost", "family-tablet", {"note": "in a taxi"}))
    assert ready.state()["clients"]["family-tablet"]["status"] == "active"
    assert "is lost or stolen" in ready.run("log", "-n", "5").stdout
    ready.run("request", "approve", "1")
    assert ready.state()["clients"]["family-tablet"]["status"] == "disabled"
    assert "key disabled" in page(ready, "taras")


def test_what_was_done_elsewhere_counts_as_answered(ready):
    ready.run("set", "family-tablet", "--expires", "2026-02-05")
    put(ready, ("taras", "site", "cams"), ("taras", "extend", "family-tablet"), ("taras", "lost", "family-tablet"), ("ira", "site", "cams"))
    ready.run("rename", "family-tablet", "tablet")
    ready.run("site", "grant", "cams", "taras", "--role", "user")
    ready.run("set", "tablet", "--expires", "2026-05-05")
    ready.run("monitor")
    assert {i: r["state"] for i, r in reqs(ready).items()} == {1: "yes", 2: "yes", 3: "open", 4: "open"}
    assert reqs(ready)[3]["name"] == "tablet"
    ready.run("sso", "user", "rm", "ira")
    ready.run("revoke", "tablet", "-y")
    ready.run("monitor")
    assert {r["state"] for r in reqs(ready).values()} == {"yes"}


def test_messages_go_to_the_group_and_the_answer_to_the_person(ready, tmp_path):
    ready.run("set", "family-tablet", "--phone", "+15551234567")
    st = ready.state()
    st["notify"] = {**(st.get("notify") or {}), "group": "g==", "sender": "+15550000000"}
    (ready.root / "etc/wgctl/state.json").write_text(json.dumps(st))
    put(ready, ("taras", "site", "cams", {"note": "please {link}"}), ("taras", "lost", "family-tablet"))
    q = json.loads(ready.read("/var/lib/wgctl/outbox.json"))["queue"]
    assert [(x["to"], x["level"]) for x in q] == [("g==", "warning"), ("g==", "critical")]
    assert "«please {link}»" in q[0]["text"], "words of a person are never filled in"
    ready.run("request", "approve", "1", "--days", "7", "--groups", "viewer")
    ready.run("request", "refuse", "2", "--text", "found")
    q = json.loads(ready.read("/var/lib/wgctl/outbox.json"))["queue"][2:]
    assert {x["to"] for x in q} == {"+15551234567"}
    assert "you now have access to cams.example.org, until 9 February" in q[0]["text"] and "«found»" in q[1]["text"]


def test_answer_goes_to_the_number_in_the_sso_profile(ready):
    """Once, and not to the key they share with somebody."""
    ready.run("set", "family-tablet", "--phone", "+15551234567")
    ready.run("sso", "user", "set", "taras", "--phone", "+15557654321")
    st = ready.state()
    st["notify"] = {**(st.get("notify") or {}), "group": "g==", "sender": "+15550000000"}
    (ready.root / "etc/wgctl/state.json").write_text(json.dumps(st))
    put(ready, ("taras", "site", "cams"))
    ready.run("request", "approve", "1", "--days", "7", "--groups", "viewer")
    q = json.loads(ready.read("/var/lib/wgctl/outbox.json"))["queue"]
    assert [x["to"] for x in q if x["to"] != "g=="] == ["+15557654321"]


# ---- pages and Caddy ------------------------------------------------------------------------------------------------

def test_no_access_page_asks_for_its_own_site(ready):
    caddy = ready.read("/etc/caddy/wgctl.caddy")
    assert "rewrite * /noaccess-cams.html" in caddy and "rewrite * /ssodeny-cams.html" in caddy
    assert "reverse_proxy unix//run/wgctl-ask.sock" in caddy
    block = caddy[caddy.index("\nexample.org {"):]
    assert block.index("forward_auth") < block.index("handle @ask"), "only after the sign-in"
    p = ready.read("/var/lib/wgctl/stub/noaccess-cams.html")
    assert 'href="https://example.org/ask?site=cams"' in p
    assert not (ready.root / "var/lib/wgctl/stub/noaccess-auth.html").exists()
    ready.run("site", "rm", "cams")
    assert not (ready.root / "var/lib/wgctl/stub/noaccess-cams.html").exists()
    wgctl_cf(ready, "sso", "portal", "off")
    assert "noaccess-nas" not in ready.read("/etc/caddy/wgctl.caddy") and not list((ready.root / "var/lib/wgctl/stub").glob("noaccess-*"))
    assert "/ask" not in ready.read("/etc/caddy/wgctl.caddy")
    assert put(ready, ("taras", "site", "nas")) == 0


# ---- wgctl-ask --------------------------------------------------------------------------------------------------------

class Unix(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(10)
        self.sock.connect(self.path)


@pytest.fixture
def ask(tmp_path):
    spool, tpl = tmp_path / "spool", tmp_path / "ask.html"
    spool.mkdir()
    tpl.write_text("<h1>Access to %SITE%</h1>")
    sock = str(tmp_path / "ask.sock")
    p = subprocess.Popen([sys.executable, "-I", str(ASK)], env={"WGCTL_ASK_SOCKET": sock, "WGCTL_ASK_SPOOL": str(spool), "WGCTL_ASK_PAGE": str(tpl), "WGCTL_ASK_WAIT": "0.2"})
    for _ in range(100):
        if os.path.exists(sock):
            break
        time.sleep(.05)
    assert os.stat(sock).st_mode & 0o777 == 0o600

    def call(method, path="/ask", body=None, headers=None, user="anna", origin="https://example.org"):
        c = Unix(sock)
        h = {"Host": "example.org", **({"Remote-User": user} if user else {}), **({"Origin": origin} if origin else {}), **(headers or {})}
        c.request(method, path, body, h)
        r = c.getresponse()
        out = r.status, r.read().decode(), r.getheader("Location")
        c.close()
        return out
    call.spool, call.sock = spool, sock
    yield call
    p.terminate()
    p.wait(5)


def test_ask_form(ask):
    assert ask("GET", "/ask?site=wiki")[:2] == (200, "<h1>Access to wiki</h1>")
    for bad in ("/ask", "/ask?site=%3Cscript%3E", "/ask?site=" + "a" * 40, "/ask?site=wiki%0a", "/ask?site=../x"):
        assert ask("GET", bad)[0] == 303, bad
    assert ask("GET", "/ask?site=wiki", user="")[0] == 303 and ask("GET", "/ask?site=wiki", user="a b")[0] == 303
    assert ask("GET", "/ask?" + "&".join("a=1" for _ in range(50)))[0] == 400


def test_ask_leaves_a_file(ask):
    code, _, to = ask("POST", body="kind=site&name=wiki&days=7&note=%D0%B4%D0%BB%D1%8F%0A%00+%3Cb%3E&user=root")
    assert (code, to) == (303, "/#requests")
    [f] = os.listdir(ask.spool)
    assert re.fullmatch(r"\d+-[0-9a-f]{8}\.json", f) and os.stat(ask.spool / f).st_mode & 0o777 == 0o600
    assert json.loads((ask.spool / f).read_text()) == {"user": "anna", "kind": "site", "name": "wiki", "days": 7, "note": "для <b>"}


@pytest.mark.parametrize("kw,code", [
    (dict(user=""), 403), (dict(user="../x"), 403), (dict(origin="https://evil.example"), 403), (dict(origin=""), 403), (dict(origin="null"), 403),
    (dict(body="kind=root&name=wiki"), 400), (dict(body="kind=site&name=..%2Fx"), 400), (dict(body="kind=site&name=wiki&days=-1"), 400),
    (dict(body="kind=site&name=wiki&days=99999"), 400), (dict(body=b"\xff\xfe"), 400), (dict(body="kind=site&name=wiki&note=" + "x" * 7000), 413),
    (dict(body="&".join(f"a{i}=1" for i in range(20))), 400), (dict(headers={"Content-Length": "x"}), 413)])
def test_ask_refuses(ask, kw, code):
    assert ask("POST", **{"body": "kind=site&name=wiki", **kw})[0] == code
    assert os.listdir(ask.spool) == []


def test_ask_two_identities_and_a_full_spool(ask):
    s = socket.socket(socket.AF_UNIX)
    s.connect(ask.sock)
    s.sendall(b"POST /ask HTTP/1.1\r\nHost: example.org\r\nOrigin: https://example.org\r\nRemote-User: anna\r\nRemote-User: root\r\nContent-Length: 19\r\n\r\nkind=site&name=wiki")
    assert b" 403 " in s.recv(200)
    s.close()
    for i in range(100):
        (ask.spool / f"{i}.json").write_text("{}")
    assert ask("POST", body="kind=site&name=wiki")[0] == 503 and len(os.listdir(ask.spool)) == 100


# ---- the panel ----------------------------------------------------------------------------------------------------------

def field(html, n, act):
    """The hidden fields and what is chosen in the form of a request."""
    form = next(x for x in re.findall(r"<form method=\"post\".*?</form>", html, re.S) if f'name="id" value="{n}"' in x and f'value="{act}"' in x)
    return form


def test_panel_page(panel):
    hub = panel.hub
    hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub.run("site", "add", "cams", "http://127.0.0.1:8804")
    for u in ("olena", "taras", "ira"):
        hub.run("sso", "user", "add", u, "--password-stdin", input="Correct-horse-77\n")
    hub.run("site", "set", "cams", "--sso", "on")
    hub.run("site", "revoke", "cams", "*")
    hub.run("site", "grant", "cams", "olena", "--role", "admin")
    hub.run("add", "family-tablet", "--sites", "nas,cams")
    hub.run("set", "family-tablet", "--owners", "taras,ira")
    hub.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    wgctl_cf(hub, "sso", "portal", "on")
    c, tok = logged_in(panel)
    empty = c.req("GET", "/requests")[2]
    assert "No requests" in empty
    soon = (date.today() + timedelta(days=2)).isoformat()
    hub.run("set", "family-tablet", "--expires", soon)
    put(hub, ("taras", "site", "cams", {"note": "<img src=x>"}), ("taras", "extend", "family-tablet", {"days": 90}), ("ira", "lost", "family-tablet"))
    time.sleep(3.2)
    html = c.req("GET", "/requests")[2]
    assert "&lt;img src=x&gt;" in html and "<img src=x>" not in html and "Waiting: 3" in html
    assert 'value="90" checked' in field(html, 2, "approve")
    assert "Requests waiting for an answer: 2" in c.req("GET", "/")[2] and "is lost or stolen" in c.req("GET", "/")[2]
    # group admin only with a code
    c.req("POST", "/requests", {"csrf": tok, "act": "approve", "id": "1", "days": "7", "g": "admin"})
    assert "taras" not in hub.state()["sites"]["cams"]["sso_grants"]
    hub.run("sso", "user", "set", "taras", "--role", "admin", "--display", "<b>Taras</b>")
    time.sleep(3.2)
    for g in ({}, {"g": "profile"}, {"g": ["viewer", "profile"]}):
        c.req("POST", "/requests", {"csrf": tok, "act": "approve", "id": "1", "days": "7", **g})
    assert "taras" not in hub.state()["sites"]["cams"]["sso_grants"], "as in the profile is admin too"
    assert all("<b>Taras</b>" not in c.req("GET", u)[2] for u in ("/", "/requests"))
    c.req("POST", "/requests", {"csrf": tok, "act": "approve", "id": "1", "days": "7", "g": "viewer"})
    assert hub.state()["sites"]["cams"]["sso_grants"]["taras"]["role"] == "viewer"
    c.req("POST", "/requests", {"csrf": tok, "act": "refuse", "id": "2", "text": "--no"})
    assert re.search(r'href="/requests".*?<span class="n bad">1</span>', c.req("GET", "/requests")[2]), "the menu counts what is left"
    assert reqs(hub)[2]["state"] == "no" and reqs(hub)[2]["answer"] == "--no"
    c.req("POST", "/requests", {"csrf": tok, "act": "approve", "id": "3"})
    assert hub.state()["clients"]["family-tablet"]["status"] == "disabled"
    for bad in ({"id": "x"}, {"id": "1", "act": "take"}, {"id": "", "act": "approve"}):
        assert c.req("POST", "/requests", {"csrf": tok, **bad})[0] == 400
    c.req("POST", "/requests", {"act": "refuse", "id": "1"})
    assert reqs(hub)[1]["state"] == "yes"


def test_panel_page_when_the_site_the_key_or_the_user_is_gone(panel):
    hub = panel.hub
    hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub.run("site", "add", "cams", "http://127.0.0.1:8804")
    hub.run("site", "add", "wiki", "http://127.0.0.1:8805")
    for u in ("taras", "ira"):
        hub.run("sso", "user", "add", u, "--password-stdin", input="Correct-horse-77\n")
    hub.run("add", "tablet", "--sites", "nas")
    hub.run("set", "tablet", "--owners", "taras")
    hub.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    wgctl_cf(hub, "sso", "portal", "on")
    c, _ = logged_in(panel)
    put(hub, ("taras", "site", "cams"), ("taras", "lost", "tablet"), ("ira", "site", "wiki"))
    for gone in (("site", "rm", "cams"), ("revoke", "tablet", "-y"), ("sso", "user", "rm", "ira")):
        hub.run(*gone)
        time.sleep(3.2)
        assert [c.req("GET", u)[0] for u in ("/requests", "/")] == [200, 200], gone
    assert not [r for r in reqs(hub).values() if r["state"] == "open"]


def test_the_panel_cannot_take_from_the_spool():
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "request", "take"], env=dict(os.environ, WGCTL_CALLER="panel"), capture_output=True, text=True)
    assert r.returncode != 0

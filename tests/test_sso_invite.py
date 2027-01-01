"""A password that only its owner knows: the one-time link, the recovery, the change on the home page."""
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse

import pytest

from conftest import REPO
from test_notify import apply, sent, setup_notify
from test_portal import page, setup
from test_requests import Unix
from test_sso_code import everything

OLD, NEW = "Long-enough-pass7", "Moia-nova-Kava-27"


def user(hub, name):
    return next(u for u in json.loads(hub.run("sso", "user", "list", "--json").stdout) if u["name"] == name)


def link(out):
    return re.search(r"https://example\.org(/join/[A-Za-z0-9_-]{43})(?!\S)", out).group(1)


def right(hub, name, pw):
    _, _, rounds, salt, want = hub.state()["sso"]["users"][name]["hash"].split("$")
    import base64
    raw = lambda s: base64.b64decode(s.replace(".", "+") + "=" * (-len(s) % 4))
    return hashlib.pbkdf2_hmac("sha512", pw.encode(), raw(salt), int(rounds)) == raw(want)


@pytest.fixture
def web(hub_en, tmp_path):
    """The home page with wgctl-ask in front of a real wgctl, which takes what is left for it as its .path unit does."""
    setup(hub_en)
    r, sock = hub_en.root, str(tmp_path / "ask.sock")
    dirs = {"SPOOL": r / "var/lib/private/wgctl-ask", "PASS_SPOOL": r / "run/wgctl-ask", "ANSWERS": r / "run/wgctl-answers"}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    env = {f"WGCTL_ASK_{k}": str(v) for k, v in dirs.items()}
    p = subprocess.Popen([sys.executable, "-I", str(REPO / "src/wgctl-ask")], env={
        **env, "WGCTL_ASK_SOCKET": sock, "WGCTL_ASK_PAGE": str(r / "var/lib/wgctl/stub/ask.html"), "WGCTL_ASK_JOIN": str(r / "var/lib/wgctl/join"), "WGCTL_ASK_PASS_WAIT": "15"})
    stop = threading.Event()

    def taker():
        while not stop.wait(.05):
            if any(not f.startswith(".") for f in os.listdir(dirs["PASS_SPOOL"])):
                hub_en.run("request", "take")
    t = threading.Thread(target=taker)
    t.start()
    while not os.path.exists(sock):
        time.sleep(.05)

    def call(path, body=None, login=None, origin="https://example.org"):
        c = Unix(sock)
        h = {"Host": "example.org", **({"Remote-User": login} if login else {}), **({"Origin": origin} if origin else {})}
        try:
            c.request("GET" if body is None else "POST", path, body and urllib.parse.urlencode(body), h)
        except BrokenPipeError:                      # refused by its address, before the body was read
            c._HTTPConnection__state = http.client._CS_REQ_SENT
        a = c.getresponse()
        out = a.status, a.read().decode(), a.getheader("Location")
        c.close()
        return out
    call.hub, call.dirs = hub_en, dirs
    yield call
    stop.set()
    t.join()
    p.terminate()
    p.wait(5)


def twice(pw, again=None, **more):
    return {**more, "new": pw, "again": pw if again is None else again}


def test_invitation_sets_the_password_once(web):
    hub = web.hub
    out = hub.run("sso", "user", "add", "vira", "--display", "Vira <b>", "--invite").stdout
    path = link(out)
    assert "Password (shown once)" not in out
    u = user(hub, "vira")
    assert u["pending"] and not u["invite"]["sent"] and 86000 < u["invite"]["until"] - time.time() <= 86400
    assert path[6:].encode() not in everything(hub), "only a hash of the token is kept"
    code, html, _ = web(path)
    assert code == 200 and "Vira &lt;b&gt;" in html and 'value="vira"' in html and "<h1>Welcome, Vira &lt;b&gt;</h1>" in html, html[:900]
    for bad, why in ((twice("Short-1"), "short"), (twice("Xx1" * 86), "short"), (twice(NEW, "Another-pass-7"), "differ"), ({"new": NEW}, "differ"), (twice("only-small-7"), "kinds"),
                     (twice("With space 77"), "signs"), (twice("Password123!"), "common"), (twice("Vira-2027-11"), "common")):
        assert web(path, bad)[::2] == (303, path + "#" + why), bad
        assert f'id="{why}"' in html
    assert web(path, twice(NEW), origin="https://evil.example")[0] == 403 and web(path, twice(NEW), origin=None)[0] == 403
    assert user(hub, "vira")["pending"]
    code, html, _ = web(path, twice(NEW))
    assert code == 200 and "Password saved" in html
    u = user(hub, "vira")
    assert right(hub, "vira", NEW) and not u["pending"] and u["invite"] is None
    assert web(path)[0] == 410 and web(path, twice("somebody else's one"))[0] == 410 and right(hub, "vira", NEW), "once"
    assert NEW.encode() not in everything(hub)
    assert hub.state()["sso"]["users"]["vira"]["hash"] in (hub.root / "etc/authelia/users.yml").read_text()


def test_recovery_and_dead_links(web):
    hub = web.hub
    was = hub.state()["sso"]["users"]["taras"]["hash"]
    first, second = (link(hub.run("sso", "user", "invite", "taras").stdout) for _ in range(2))
    assert web(first)[0] == 410 and web(second)[0] == 200, "a new link cancels the one before"
    assert hub.state()["sso"]["users"]["taras"]["hash"] == was, "the present password works until then"
    for bad in ("/join", "/join/", "/join/" + "a" * 43, second + "/", second[:-1], "/join/../ask", "/join/%2e%2e/" + "a" * 43):
        assert web(bad)[0] == 410 and web(bad, twice(NEW))[0] == 410, bad
    hub.run("sso", "user", "set", "taras", "--disabled", "on")
    assert web(second)[0] == 410 and web(second, twice(NEW))[0] == 410
    assert "disabled" in hub.run("sso", "user", "invite", "taras", ok=False).stderr
    hub.run("sso", "user", "set", "taras", "--disabled", "off")
    third = link(hub.run("sso", "user", "invite", "taras").stdout)
    hub.run("sso", "user", "set", "taras", "--password-stdin", input=OLD + "\n")
    assert web(third)[0] == 410, "a password set by the admin cancels the link"
    fourth = link(hub.run("sso", "user", "invite", "taras").stdout)
    hub.run("sso", "user", "rm", "taras")
    assert web(fourth)[0] == 410


def test_link_ends_after_a_day(web):
    hub = web.hub
    path = link(hub.run("sso", "user", "invite", "taras").stdout)
    f, = (hub.root / "var/lib/wgctl/join").iterdir()
    assert f.name == hashlib.sha256(path[6:].encode()).hexdigest() + ".html" and f.parent.stat().st_mode & 0o777 == 0o711
    assert abs(f.stat().st_mtime - time.time() - 86400) < 60
    hub.env["WGCTL_NOW"] = str(int(time.time()) + 86401)        # wgctl itself refuses, whatever wgctl-ask thinks
    assert web(path, twice(NEW))[0] == 410 and not right(hub, "taras", NEW)
    os.utime(f, (1, 1))
    assert web(path)[0] == 410


def test_change_on_the_home_page(web):
    hub = web.hub
    hub.run("sso", "user", "set", "taras", "--password-stdin", input=OLD + "\n")
    assert 'id="password"' in page(hub, "taras")
    form = lambda old, new=NEW: twice(new, kind="password", old=old)
    assert web("/ask", form(OLD))[0] == 403, "only a person the portal has named"
    assert web("/ask", form(OLD), "taras", "https://evil.example")[0] == 403
    assert web("/ask", form(OLD, "short"), "taras")[2] == "/#pass-short" and web("/ask", form(OLD, "Taras-123456"), "taras")[2] == "/#pass-common"
    assert web("/ask", form("not this one"), "taras")[2] == "/#pass-wrong" and web("/ask", form(""), "taras")[2] == "/#pass-wrong"
    assert web("/ask", form(OLD), "olena")[2] == "/#pass-wrong", "somebody else's password does not fit"
    assert right(hub, "taras", OLD)
    code, html, _ = web("/ask", form(OLD), "taras")
    assert code == 200 and "Password saved" in html and right(hub, "taras", NEW)
    for _ in range(3):
        assert web("/ask", form("guess"), "taras")[2] == "/#pass-wrong"
    assert web("/ask", form(NEW, "One-more-pass-7"), "taras")[2] == "/#pass-later" and right(hub, "taras", NEW), "five tries in 15 minutes"
    assert "current password is wrong" in hub.run("log", "-n", "30").stdout
    text = everything(hub)
    assert NEW.encode() not in text and b"not this one" not in text and OLD.encode() not in text


def test_what_a_taken_over_helper_can_do(web):
    """It may write anything to the spool: nothing changes without a live token or the present password."""
    hub, d = web.hub, web.dirs["PASS_SPOOL"]
    was = hub.state()["sso"]["users"]
    good = "$pbkdf2-sha512$310000$" + "a" * 22 + "$" + "b" * 86
    mark = "0" * 64
    for i, q in enumerate(({"kind": "join", "token": "x", "hash": good}, {"kind": "join", "token": mark, "hash": good}, {"kind": "join", "hash": good},
                           {"kind": "password", "user": "taras", "old": "nope", "hash": good}, {"kind": "password", "user": "nobody", "old": "x", "hash": good},
                           {"kind": "password", "user": ["taras"], "old": "x", "hash": good}, {"kind": "other", "hash": good},
                           {"kind": "password", "user": "taras", "old": "x", "hash": good + "\n  groups: [admin]"},
                           {"kind": "join", "token": "x", "hash": "$plaintext$x"}, [1], None)):
        if isinstance(q, dict):
            q["id"] = "../../../etc/x" if i % 2 else "f" * 32
        (d / f"{i}.json").write_text(json.dumps(q))
    for _ in range(100):
        if not os.listdir(d):
            break
        time.sleep(.1)
    hub.run("request", "take")
    now = hub.state()["sso"]["users"]
    assert {n: u["hash"] for n, u in now.items()} == {n: u["hash"] for n, u in was.items()}
    assert os.listdir(web.dirs["ANSWERS"]) == ["f" * 32]


def test_link_goes_to_its_owner_in_signal(hub_en):
    setup(hub_en)
    setup_notify(hub_en)
    apply(hub_en, rules={"sso": {"group": True}})
    out = hub_en.run("sso", "user", "add", "vira", "--phone", "+380671112233", "--invite").stdout
    assert "was sent to vira in Signal" in out and "/join/" not in out
    mine = [m for m in sent(hub_en) if "/join/" in str(m)]
    assert len(mine) == 1 and mine[0][0] == "+380671112233" and "your login is vira" in str(mine[0])
    assert [m for m in sent(hub_en) if m[0] == "group" and "one-time link" in str(m)]
    assert user(hub_en, "vira")["invite"]["sent"]
    assert link(str(mine[0]).replace("\\n", " "))[6:].encode() not in everything(hub_en)


def test_needs_the_home_page(hub_en):
    r = hub_en.run("sso", "user", "add", "vira", "--invite", ok=False)
    assert r.returncode and "sso portal on" in r.stderr and "vira" not in (hub_en.state().get("sso") or {}).get("users", {})


def test_caddy_opens_only_the_link(hub_en):
    setup(hub_en)
    text = (hub_en.root / "etc/caddy/wgctl.caddy").read_text()
    block = text[text.index("@join path /join/*"):]
    join, rest = block.split("\troute {", 1)
    assert "log_skip @join" in join and "forward_auth" in rest
    for h in ("Remote-User", "Remote-Groups", "Remote-Name", "Remote-Email"):
        assert f"request_header -{h}" in join
    assert text.count("log_skip @join") == 1


def test_systemd_watches_the_directory_that_wgctl_empties():
    """The RuntimeDirectory of a dynamic user is in /run itself; only its state directory is under private/."""
    unit = open(f"{REPO}/systemd/wgctl-ask.path", encoding="utf-8").read()
    assert "DirectoryNotEmpty=/run/wgctl-ask\n" in unit and "DirectoryNotEmpty=/var/lib/private/wgctl-ask\n" in unit
    assert 'PASS_DIR = P("/run/wgctl-ask")' in open(f"{REPO}/src/wgctl", encoding="utf-8").read()


def test_password_of_an_imported_user_is_checked_by_authelia(web):
    """Another kind of hash (argon2) is not computed by wgctl: Authelia at its own address says whether the password is right."""
    import http.server
    asked = []

    class Authelia(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            asked.append((self.path, q["username"], self.headers["X-Forwarded-Host"]))
            ok = q["password"] == OLD
            body = b'{"status":"OK"}' if ok else b'{"status":"KO"}'
            self.send_response(200 if ok else 401)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Authelia)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    path = web.hub.root / "etc/wgctl/state.json"
    st = json.loads(path.read_text())
    st["sso"]["backend"] = f"127.0.0.1:{srv.server_port}"
    st["sso"]["users"]["taras"]["hash"] = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHRzYWx0$aGFzaGhhc2hoYXNoaGFzaA"
    path.write_text(json.dumps(st))
    assert web("/ask", twice(NEW, kind="password", old="not the one at all"), "taras")[2].endswith("#pass-wrong")
    assert web("/ask", twice(NEW, kind="password", old=OLD), "taras")[0] == 200 and right(web.hub, "taras", NEW)
    assert asked[0] == ("/api/firstfactor", "taras", "auth.example.org")
    srv.shutdown()


def test_link_does_not_come_back_with_the_account(web):
    path = link(web.hub.run("sso", "user", "invite", "taras").stdout)
    web.hub.run("sso", "user", "set", "taras", "--disabled", "on")
    web.hub.run("sso", "user", "set", "taras", "--disabled", "off")
    assert web(path)[0] == 410 and web(path, twice(NEW))[0] == 410


def block(name):
    src = (REPO / "src" / name).read_text()
    return src[src.index("# ---- rules for a password"):src.index("# ---- end of the rules")]


def test_rules_are_the_same_everywhere():
    assert block("wgctl") == block("wgctl-ask")
    signs = re.search(r"^PASS_SIGNS = .*?'(?=\s)", (REPO / "src/vpnadmin").read_text(), re.M).group(0)
    assert signs in block("wgctl")


@pytest.mark.parametrize("pw, why", [
    ("Kavun-7-zelenyi", ""), ('Aa1!"№#$;%:?*()-_=+&^~\\|]}[{/><', ""), ("MyPassword-of-the-year-7", ""), ("Abcdefghi1j2k", ""), ("aB3" * 4 + "xYz", ""),
    ("Aa1bcdefg", "short"), ("Aa1" * 86, "short"), ("", "short"),
    ("kavun-7-zelenyi", "kinds"), ("KAVUN-7-ZELENYI", "kinds"), ("Kavun-zelenyi", "kinds"), ("Kavun-zelenyi-٧", "signs"),
    ("Кавун7зелений", "latin"), ("Kavun-7-zelenуi", "latin"), ("Kavun-7-zélenyi", "latin"), ("Kavun 7 zelenyi", "signs"), ("Kavun@7zelenyi", "signs"), ("Kavun.7zelenyi", "signs"), ("Kavun7\x00zelenyi", "signs"), ("Kavun7🙂zelenyi", "signs"), ("Kavun7'zelenyi", "signs"),
    ("Password123", "common"), ("Pa$$w0rd2027", "common"), ("Qwerty12345", "common"), ("1234567890Qq", "common"), ("Qwertyuiop1", "common"), ("Йцукен12345", "latin"), ("Пароль2027!", "latin"),
    ("Admin123456", "common"), ("Aa11111111", "common"), ("Welcome-2027", "common"), ("Olena-123456", "common"), ("123Olena456", "common")])
def test_what_a_password_must_be(pw, why):
    for name in ("wgctl", "wgctl-ask"):
        mod = {}
        exec(block(name), mod)
        assert mod["pass_flaw"](pw, "olena") == why


def test_terminal_and_generated_passwords(hub_en):
    r = hub_en.run("sso", "user", "add", "anna", "--password-stdin", input="Qwerty12345\n", ok=False)
    assert r.returncode and "common" in r.stderr and "anna" not in (hub_en.state().get("sso", {}).get("users") or {})
    for _ in range(3):
        out = hub_en.run("sso", "user", "add" if not _ else "set", "anna", *(["--new-password"] if _ else [])).stdout
        assert "shown once" in out

"""Where one signs in from decides how: an admin key or a pinned admin device with a passkey alone, any other address
with login, password and a second factor. Lockouts, sessions bound to an address, notifications."""
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import PASSWORD, VPNADMIN, Client
from softkey import SoftKey
from test_devices import visit
from test_panel import logged_in, wait_log
from test_passkeys import add_key, auth_json, passkey_login

KEY, ROUTER, DEVICE = "10.77.0.10", "10.77.0.2", "192.168.1.20"


@pytest.fixture
def key(panel):
    """A passkey registered in the panel; home is let in as a whole, laptop is its pinned admin device."""
    c, tok = logged_in(panel)
    k = add_key(panel, c, tok)
    h = panel.hub
    h.run("location", "set", "home", "--panel", "on")
    h.run("location", "device-add", "home", "laptop", "--ip", DEVICE, "--pinned")
    visit(h)
    h.run("location", "device-check", "home", "laptop")
    h.run("location", "device-set", "home", "laptop", "--admin", "on")
    time.sleep(3.2)                                             # the panel caches reads for 3 s
    return k


def page(panel, ip, path="/login"):
    return Client(panel, ip).req("GET", path)[2]


def test_admin_key_and_admin_device_need_only_a_passkey(panel, key):
    for ip in (KEY, DEVICE):
        t = page(panel, ip)
        assert "data-wa-login" in t and 'name="password"' not in t and 'name="code"' not in t
        c, st, r = passkey_login(panel, key, ip)
        assert st == 200 and c.req("GET", "/")[0] == 200
    # the spare way: always there, and reported as unusual
    t = page(panel, KEY, "/login?pw=1")
    assert all(f'name="{n}"' in t for n in ("user", "password", "code"))
    c = Client(panel, KEY)
    assert c.login()[0] == 303 and c.cookie
    wait_log(panel, "without a sign-in key")


def test_a_code_alone_never_signs_in(panel, key):
    for ip in (KEY, DEVICE, ROUTER):
        c = Client(panel, ip)
        assert c.req("POST", "/login", {"user": "admin", "code": panel.code()})[0] == 401 and not c.cookie


def test_shared_address_needs_password_and_second_factor(panel, key):
    t = page(panel, ROUTER)
    assert 'name="user"' in t and 'name="password"' in t and 'data-wa-login="full"' in t
    assert passkey_login(panel, key, ROUTER)[1] == 401, "a passkey alone is not enough here"
    assert passkey_login(panel, key, ROUTER, user="admin", password="wrong")[1] == 401
    assert passkey_login(panel, key, ROUTER, user="root", password=PASSWORD)[1] == 401
    c, st, _ = passkey_login(panel, key, ROUTER, user="admin", password=PASSWORD)
    assert st == 200 and c.req("GET", "/")[0] == 200
    bad = SoftKey(-7, "127.0.0.1", panel.origin)
    assert passkey_login(panel, bad, ROUTER, user="admin", password=PASSWORD)[1] == 401, "password without the second factor"
    c = Client(panel, ROUTER)
    assert c.login()[0] == 303, "login, password and code"


def test_a_device_that_is_not_an_admin_is_shared(panel, key):
    panel.hub.run("location", "device-set", "home", "laptop", "--admin", "off")
    time.sleep(3.2)
    assert passkey_login(panel, key, DEVICE)[1] == 401


def test_login_name_is_checked(panel):
    c = Client(panel)
    assert c.req("POST", "/login", {"user": "root", "password": PASSWORD, "code": panel.code()})[0] == 401
    assert c.req("POST", "/login", {"password": PASSWORD, "code": panel.code()})[0] == 401
    assert c.req("POST", "/login", {"user": " Admin ", "password": PASSWORD, "code": panel.code()})[0] == 303


def test_login_can_be_changed(panel):
    c, tok = logged_in(panel)
    other, _ = logged_in(panel)

    def change(name, pw=PASSWORD, code=None):
        c.req("POST", "/settings", {"act": "login", "csrf": tok, "login": name, "old": pw, "code": code or panel.code()})
        return auth_json(panel)["user"]
    assert change("oleh", pw="wrong") == "admin"
    assert change("oleh", code="000000") == "admin"
    assert change("a b") == "admin"
    assert change("Oleh.K") == "oleh.k"
    assert c.req("GET", "/")[0] == 200 and other.req("GET", "/")[1] == "/login"
    wait_log(panel, "login was changed")
    n = Client(panel)
    assert n.req("POST", "/login", {"user": "admin", "password": PASSWORD, "code": panel.code()})[0] == 401
    assert n.req("POST", "/login", {"user": "oleh.k", "password": PASSWORD, "code": panel.code()})[0] == 303


def test_session_works_only_from_its_address(panel):
    c, _ = logged_in(panel)
    c.ip = "10.77.0.11"
    assert c.req("GET", "/")[1] == "/login"
    wait_log(panel, "from another address")
    c.ip = KEY
    assert c.req("GET", "/")[0] == 200, "the owner's session goes on"


def test_first_sign_in_from_a_place_is_reported(panel):
    logged_in(panel)
    wait_log(panel, "first sign-in from here")
    known = auth_json(panel)["known"]
    assert list(known) == [f"phone|{KEY}"]


def test_old_trusted_device_is_forgotten(panel):
    f = panel.hub.root / "etc/vpnadmin/auth.json"
    a = json.loads(f.read_text())
    a.update(trusted=[{"id": "x", "ip": KEY, "until": time.time() + 9999}], device_key="00" * 32)
    f.write_text(json.dumps(a))
    c = Client(panel)
    c.dev = "vpnadmin-dev=old.cookie"
    assert c.req("POST", "/login", {"code": panel.code()})[0] == 401
    assert c.login()[0] == 303 and not c.dev
    assert not {"trusted", "device_key"} & set(auth_json(panel))
    t = c.req("GET", "/settings?full=1")[2]
    assert "Where you can sign in from" in t and "(you are here)" in t and re.search(r'href="/c/phone"', t)


def test_login_over_ssh(panel):
    c, _ = logged_in(panel)

    def cli(name):
        return subprocess.run([sys.executable, "-I", str(VPNADMIN), "login", name], env=panel.env,
                              capture_output=True, text=True, timeout=60)
    assert cli("a b").returncode == 1 and auth_json(panel)["user"] == "admin"
    r = cli("Oleh")
    assert r.returncode == 0, r.stderr
    assert auth_json(panel)["user"] == "oleh" and c.req("GET", "/")[1] == "/login", "all sessions end"


# ---- attacks found in the audit of 1.17.0 ----
def js(client, path, data):
    return client.req("POST", path, raw=json.dumps(data), headers={"Content-Type": "application/json"})


def test_right_password_is_not_revealed(panel):
    """Digits of another script passed the TOTP pattern and broke the comparison: 500 only when the password was right."""
    c = Client(panel, "10.77.0.60")
    assert c.req("POST", "/login", {"user": "admin", "password": PASSWORD, "code": "١٢٣٤٥٦"})[0] == 401
    assert "the password was right" in wait_log(panel, "the password was right"), "but the admins know"


def test_challenge_flood_does_not_block_others(panel, key):
    opts = json.loads(js(Client(panel, KEY), "/login/wa/options", {})[2])
    for _ in range(70):
        assert js(Client(panel, ROUTER), "/login/wa/options", {})[0] == 200
    c = Client(panel, KEY)
    assert js(c, "/login/wa", {**key.get(opts["challenge"]), "cid": opts["cid"]})[0] == 200


def test_key_only_session_ends_with_the_admin_right(panel, key):
    c, st, _ = passkey_login(panel, key, DEVICE)
    assert st == 200 and c.req("GET", "/")[0] == 200
    panel.hub.run("location", "device-set", "home", "laptop", "--admin", "off")
    for _ in range(25):
        if c.req("GET", "/")[1] == "/login":
            break
        time.sleep(1)
    assert c.req("GET", "/")[1] == "/login"


def test_parallel_code_guesses_obey_the_limit(panel):
    c, tok = logged_in(panel)

    def guess(i):
        x = Client(panel, KEY)
        x.cookie = c.cookie
        return js(x, "/wa/options", {"csrf": tok, "kind": "reg", "code": f"{i:06d}"})[0]
    with ThreadPoolExecutor(30) as ex:
        assert list(ex.map(guess, range(60))).count(403) <= 5
    assert c.req("GET", "/")[1] == "/login"


def test_removing_a_key_ends_other_sessions(panel, key):
    c, tok = logged_in(panel)
    thief, st, _ = passkey_login(panel, key, KEY)
    assert st == 200
    c.req("POST", "/settings", {"act": "wa_rm", "csrf": tok, "id": key.id, "code": panel.code()})
    assert thief.req("GET", "/")[1] == "/login" and c.req("GET", "/")[0] == 200


def test_guessing_the_current_password_ends_the_session(panel):
    c, tok = logged_in(panel)
    d = {"act": "passwd", "csrf": tok, "new": "another password 1", "new2": "another password 1"}
    c.req("POST", "/settings", {**d, "old": "guess", "code": panel.code()})
    for i in range(4):
        r = c.req("POST", "/settings", {**d, "old": f"guess {i}"})
    assert r[1] == "/login" and c.req("GET", "/")[1] == "/login"

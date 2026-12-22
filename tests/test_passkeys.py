"""Passkeys (WebAuthn), trusted devices and session length in vpnadmin."""
import json
import os
import re
import runpy
import subprocess
import sys

import pytest

from conftest import VPNADMIN, REPO, Client
from softkey import SoftKey, b64u, cbor
from test_panel import logged_in, wait_log

ORIGIN = "https://vpnadmin.example.org"
RP = "vpnadmin.example.org"


@pytest.fixture(scope="module")
def va(tmp_path_factory):
    """The vpnadmin module itself, for unit tests of its WebAuthn and cookie helpers."""
    tmp = tmp_path_factory.mktemp("va")
    env = {"WGCTL_SHARE": str(REPO / "share"), "WGCTL_CONFIG": str(tmp / "none.toml"),
           "VPNADMIN_DIR": str(tmp), "VPNADMIN_ORIGIN": ORIGIN}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return runpy.run_path(str(VPNADMIN))
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ---- CBOR -------------------------------------------------------------------
def test_cbor_decodes_webauthn_shapes(va):
    loads = va["cbor_loads"]
    v = {1: 2, 3: -7, -1: 1, -2: b"\x01" * 32, "fmt": "none", "list": [0, 23, 24, 255, 256, 65536, 2 ** 32],
         "t": True, "f": False, "n": None, "neg": -1000}
    assert loads(cbor(v)) == v
    assert loads(bytes.fromhex("c24101")) == b"\x01"           # a tag is skipped
    assert va["RP_ID"] == RP


@pytest.mark.parametrize("raw", ["", "18", "5a0000", "9f01ff", "5f4101ff", "f93c00", "a1a0", "0101",
                                 "62c328", "1c"])
def test_cbor_rejects_broken_input(va, raw):
    with pytest.raises(va["WebAuthnError"]):
        va["cbor_loads"](bytes.fromhex(raw))


def test_cbor_depth_limit(va):
    with pytest.raises(va["WebAuthnError"]):
        va["cbor_loads"](b"\x81" * 40 + b"\x00")


# ---- assertions against generated fixtures ----------------------------------
def register(va, key, ch=b"c" * 32):
    r = key.create(b64u(ch))
    return va["wa_register"](ch, va["unb64u"](r["cdj"]), va["unb64u"](r["ao"]))


def check(va, cred, key, ch=b"g" * 32, **kw):
    a = key.get(b64u(ch), **kw)
    u = va["unb64u"]
    return va["wa_assert"](cred, ch, u(a["cdj"]), u(a["ad"]), u(a["sig"]))


@pytest.mark.parametrize("alg", [-7, -8, -257])
def test_register_and_assert_each_algorithm(va, alg):
    key = SoftKey(alg, RP, ORIGIN)
    cred = register(va, key)
    assert cred["id"] == key.id and cred["alg"] == alg
    assert check(va, cred, key) == 0


def test_assertion_checks(va):
    E = va["WebAuthnError"]
    key = SoftKey(-7, RP, ORIGIN)
    cred = register(va, key)
    u = va["unb64u"]
    a = key.get(b64u(b"g" * 32))
    with pytest.raises(E, match="challenge"):
        va["wa_assert"](cred, b"h" * 32, u(a["cdj"]), u(a["ad"]), u(a["sig"]))
    for kw, msg in (({"origin": "https://evil.example"}, "origin"), ({"rp_id": "evil.example"}, "RP ID"),
                    ({"flags": 0x01}, "not verified"), ({"flags": 0x04}, "not present"),
                    ({"kind": "webauthn.create"}, "ceremony")):
        with pytest.raises(E, match=msg):
            check(va, cred, key, **kw)
    a = key.get(b64u(b"g" * 32))
    sig = bytearray(u(a["sig"]))
    sig[-1] ^= 1
    with pytest.raises(E, match="signature"):
        va["wa_assert"](cred, b"g" * 32, u(a["cdj"]), u(a["ad"]), bytes(sig))
    other = SoftKey(-7, RP, ORIGIN)                              # signed by another key
    with pytest.raises(E, match="signature"):
        check(va, cred, other)


def test_signature_counter(va):
    E = va["WebAuthnError"]
    key = SoftKey(-8, RP, ORIGIN, count=5)                       # a YubiKey counts every use
    cred = register(va, key)
    assert cred["count"] == 5
    cred["count"] = check(va, cred, key)
    assert cred["count"] == 6
    key.count = 3                                                # a clone with an older counter
    with pytest.raises(E, match="counter"):
        check(va, cred, key)


def test_registration_needs_uv_and_none_unknown_keys(va):
    E = va["WebAuthnError"]
    key = SoftKey(-7, RP, ORIGIN)
    r = key.create(b64u(b"c" * 32), flags=0x01)
    with pytest.raises(E, match="not verified"):
        va["wa_register"](b"c" * 32, va["unb64u"](r["cdj"]), va["unb64u"](r["ao"]))
    key.cose = {1: 2, 3: -36, -1: 1, -2: b"\x00" * 32, -3: b"\x00" * 32}   # ES512 is not offered
    r = key.create(b64u(b"c" * 32))
    with pytest.raises(E, match="unsupported"):
        va["wa_register"](b"c" * 32, va["unb64u"](r["cdj"]), va["unb64u"](r["ao"]))


# ---- trusted-device cookie ----------------------------------------------------
def test_trusted_device_cookie(va):
    auth, now = {"epoch": 3}, 1_800_000_000
    val = va["dev_cookie"](auth, "10.77.0.10", "Safari", now)
    chk = va["dev_check"]
    assert chk(auth, val, "10.77.0.10", now + 60)["ip"] == "10.77.0.10"
    assert chk(auth, val, "10.77.0.11", now + 60) is None, "another WG address"
    assert chk(auth, val, "10.77.0.10", now + 31 * 86400) is None, "expired"
    raw, sig = val.rsplit(".", 1)
    forged = b64u(json.dumps({"d": auth["trusted"][0]["id"], "ip": "10.77.0.10", "e": 3, "x": now + 10 ** 6}).encode())
    assert chk(auth, forged + "." + sig, "10.77.0.10", now) is None, "payload changed, old signature"
    assert chk(auth, raw + "." + b64u(b"x" * 32), "10.77.0.10", now) is None, "forged signature"
    assert chk(auth, "garbage", "10.77.0.10", now) is None
    auth["epoch"] = 4
    assert chk(auth, val, "10.77.0.10", now) is None, "sign out everywhere"
    auth["epoch"] = 3
    auth["trusted"] = []
    assert chk(auth, val, "10.77.0.10", now) is None, "forgotten in the settings"


def test_session_limits(va):
    lim = va["session_limits"]
    assert lim({}) == (4 * 3600, 7 * 86400)
    assert lim({"panel": {"session_idle_min": "60", "session_max_days": "3"}}) == (3600, 3 * 86400)
    assert lim({"panel": {"session_idle_min": 5, "session_max_days": 999}}) == (4 * 3600, 7 * 86400)
    assert lim({"panel": {"session_idle_min": "x"}}) == (4 * 3600, 7 * 86400)
    assert lim({"panel": {"session_idle_min": 1440, "session_max_days": 1}}) == (86400, 86400)


# ---- in the running panel -------------------------------------------------------
def add_key(panel, c, tok, alg=-7, name="MacBook", code=None):
    st, _, t, _ = c.req("POST", "/wa/options", {"csrf": tok, "kind": "reg", "code": code or panel.code()})
    o = json.loads(t)
    assert st == 200, o
    assert o["authenticatorSelection"]["userVerification"] == "required"
    assert o["authenticatorSelection"]["residentKey"] == "required"
    key = SoftKey(alg, "127.0.0.1", panel.origin)
    r = key.create(o["challenge"], o["user"]["id"])
    st, _, t, _ = c.req("POST", "/wa/register", {"csrf": tok, "name": name, **r})
    assert st == 200 and json.loads(t)["ok"], t
    return key


def passkey_login(panel, key, ip="10.77.0.20", remember=False, client=None):
    c = client or Client(panel, ip)
    st, _, t, _ = c.req("POST", "/login/wa/options", {})
    o = json.loads(t)
    assert st == 200 and o["userVerification"] == "required" and o["rpId"] == "127.0.0.1", o
    data = {"cid": o["cid"], **key.get(o["challenge"])}
    if remember:
        data["remember"] = "1"
    st, _, t, _ = c.req("POST", "/login/wa", data)
    return c, st, json.loads(t)


def auth_json(panel):
    return json.loads(panel.hub.read("/etc/vpnadmin/auth.json"))


def test_passkey_register_login_and_remove(panel):
    st, _, t, _ = Client(panel).req("GET", "/login")
    assert "data-wa-login" not in t, "no keys yet: no passkey button"
    c, tok = logged_in(panel)
    assert c.req("POST", "/wa/options", {"csrf": tok, "kind": "reg"})[0] == 403, "adding a key needs a code"
    key = add_key(panel, c, tok)
    wait_log(panel, "sign-in key «MacBook»")
    st, _, t, _ = c.req("GET", "/settings?full=1")
    assert "MacBook" in t and "data-wa-reg" in t and "data-wa-confirm" in t
    st, _, t, _ = Client(panel).req("GET", "/login")
    assert "data-wa-login" in t
    assert not re.search(r"<script(?![^>]*\bsrc=)", t), "no inline scripts (CSP)"

    lc, st, r = passkey_login(panel, key)
    assert st == 200 and r["ok"] and lc.cookie
    assert lc.req("GET", "/")[0] == 200
    wait_log(panel, "key «MacBook»")
    assert auth_json(panel)["webauthn"][0]["used"] > 0

    # a key the panel does not know, a wrong origin and a reused challenge are refused
    _, st, _ = passkey_login(panel, SoftKey(-7, "127.0.0.1", panel.origin))
    assert st == 401
    evil = SoftKey(-7, "127.0.0.1", "https://evil.example")
    evil.cred_id, evil.priv, evil.cose = key.cred_id, key.priv, key.cose
    _, st, _ = passkey_login(panel, evil)
    assert st == 401
    c2 = Client(panel, "10.77.0.21")
    o = json.loads(c2.req("POST", "/login/wa/options", {})[2])
    a = key.get(o["challenge"])
    assert c2.req("POST", "/login/wa", {"cid": o["cid"], **a})[0] == 200
    assert c2.req("POST", "/login/wa", {"cid": o["cid"], **a})[0] == 400

    # removing needs a code (or a touch)
    kid = auth_json(panel)["webauthn"][0]["id"]
    c.req("POST", "/settings", {"csrf": tok, "act": "wa_rm", "id": kid, "code": "000000"})
    assert auth_json(panel)["webauthn"]
    c.req("POST", "/settings", {"csrf": tok, "act": "wa_rm", "id": kid, "code": panel.code()})
    assert auth_json(panel)["webauthn"] == []
    wait_log(panel, "Sign-in key «MacBook» removed")


def test_touch_confirms_critical_action(panel):
    c, tok = logged_in(panel)
    key = add_key(panel, c, tok, alg=-8, name="YubiKey")
    c, tok = logged_in(panel, "10.77.0.30")                     # a new session: nothing is fresh
    st, _, t, _ = c.req("POST", "/c/phone/conf", {"csrf": tok, "act": "file"})
    assert "PrivateKey" not in t
    st, _, t, _ = c.req("POST", "/wa/options", {"csrf": tok, "kind": "confirm"})
    o = json.loads(t)
    assert [x["id"] for x in o["allowCredentials"]] == [key.id]
    bad = SoftKey(-8, "127.0.0.1", panel.origin)
    bad.cred_id = key.cred_id
    st, _, t, _ = c.req("POST", "/wa/confirm", {"csrf": tok, **bad.get(o["challenge"])})
    assert st == 401
    st, _, t, _ = c.req("POST", "/c/phone/conf", {"csrf": tok, "act": "file"})
    assert "PrivateKey" not in t, "a failed touch confirms nothing"
    o = json.loads(c.req("POST", "/wa/options", {"csrf": tok, "kind": "confirm"})[2])
    st, _, t, _ = c.req("POST", "/wa/confirm", {"csrf": tok, **key.get(o["challenge"])})
    assert st == 200 and json.loads(t)["ok"]
    st, _, t, _ = c.req("POST", "/c/phone/conf", {"csrf": tok, "act": "file"})
    assert st == 200 and "PrivateKey" in t
    assert c.req("POST", "/wa/confirm", {"csrf": "x", **key.get(o["challenge"])})[0] == 403, "CSRF"


def test_trusted_device_sign_in(panel):
    c = Client(panel, "10.77.0.40")
    st, loc, _, _ = c.req("POST", "/login", {"password": "correct horse battery", "code": panel.code(), "remember": "1"})
    assert st == 303 and c.cookie and c.dev
    wait_log(panel, "password and code")
    c.req("POST", "/logout", {"csrf": c.csrf(c.req("GET", "/settings?full=1")[2])})
    assert not c.cookie and c.dev
    st, _, t, _ = c.req("GET", "/login")
    assert 'name="password"' not in t and "trusted" in t
    st, _, t, _ = c.req("POST", "/login", {"code": "000000"})
    assert st == 401 and not c.cookie
    st, loc, _, _ = c.req("POST", "/login", {"code": panel.code()})
    assert st == 303 and c.cookie, "a trusted device needs only the code"
    wait_log(panel, "trusted device and code")
    st, _, t, _ = c.req("GET", "/settings?full=1")
    assert "(this device)" in t

    # the same cookie from another WG address is worth nothing
    other = Client(panel, "10.77.0.41")
    other.dev = c.dev
    st, _, t, _ = other.req("GET", "/login")
    assert 'name="password"' in t
    st, *_ = other.req("POST", "/login", {"code": panel.code()})
    assert st == 401 and not other.cookie

    # sign out everywhere: all sessions end, the device is forgotten
    tok = c.csrf(c.req("GET", "/settings?full=1")[2])
    st, loc, *_ = c.req("POST", "/settings", {"csrf": tok, "act": "logout_everywhere"})
    assert loc == "/login"
    assert c.req("GET", "/")[1] == "/login"
    assert auth_json(panel)["trusted"] == []
    st, _, t, _ = c.req("GET", "/login")
    assert 'name="password"' in t


def test_passkey_login_can_remember_device(panel):
    c, tok = logged_in(panel)
    key = add_key(panel, c, tok)
    lc, st, r = passkey_login(panel, key, "10.77.0.50", remember=True)
    assert st == 200 and lc.dev
    assert [d["ip"] for d in auth_json(panel)["trusted"]] == ["10.77.0.50"]
    tok = lc.csrf(lc.req("GET", "/settings?full=1")[2])
    did = auth_json(panel)["trusted"][0]["id"]
    lc.req("POST", "/settings", {"csrf": tok, "act": "dev_forget", "id": did})
    assert auth_json(panel)["trusted"] == []


def test_session_length_setting(panel):
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/settings?full=1")
    assert '<option value="240" selected>' in t and '<option value="7" selected>' in t
    c.req("POST", "/settings", {"csrf": tok, "act": "session_len", "idle": "60", "max": "3"})
    conf = panel.hub.read("/etc/wgctl/config.toml")
    assert 'session_idle_min = "60"' in conf and 'session_max_days = "3"' in conf
    st, _, t, _ = c.req("GET", "/settings?full=1")
    assert '<option value="60" selected>' in t and '<option value="3" selected>' in t
    c.req("POST", "/settings", {"csrf": tok, "act": "session_len", "idle": "1440", "max": "30"})
    assert 'session_idle_min = "60"' in panel.hub.read("/etc/wgctl/config.toml"), "longer sessions need a code"
    c.req("POST", "/settings", {"csrf": tok, "act": "session_len", "idle": "1440", "max": "30", "code": panel.code()})
    assert 'session_max_days = "30"' in panel.hub.read("/etc/wgctl/config.toml")
    c.req("POST", "/settings", {"csrf": tok, "act": "session_len", "idle": "7", "max": "3"})
    assert 'session_idle_min = "1440"' in panel.hub.read("/etc/wgctl/config.toml")
    assert panel.hub.run("config", "--panel-idle", "7", ok=False).returncode != 0


def test_reset_keys_cli(panel):
    c, tok = logged_in(panel)
    add_key(panel, c, tok)
    epoch = auth_json(panel)["epoch"]
    r = subprocess.run([sys.executable, "-I", str(VPNADMIN), "reset-keys"], env=panel.env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    a = auth_json(panel)
    assert a["webauthn"] == [] and a["trusted"] == [] and a["epoch"] == epoch + 1
    assert c.req("GET", "/")[1] == "/login", "all sessions end"
    wait_log(panel, "All sign-in keys (1)")


def test_without_cryptography_panel_keeps_totp(panel, tmp_path):
    """python3-cryptography missing: the module still loads and passkeys report themselves unavailable."""
    stub = tmp_path / "cryptography"
    stub.mkdir()
    (stub / "__init__.py").write_text("raise ImportError('no cryptography in this test')\n")
    code = ("import runpy,sys; sys.path.insert(0, sys.argv[1]); m = runpy.run_path(sys.argv[2]);"
            "print(m['HAVE_CRYPTO'], m['wa_ready']({'webauthn': [{'id': 'x'}]}))")
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path), str(VPNADMIN)], env=panel.env,
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.split() == ["False", "False"], r.stderr

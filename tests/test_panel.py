"""vpnadmin web panel: authentication, CSRF, sensitive actions, page rendering."""
import html
import json
import re
import socket
import time
from pathlib import Path

from conftest import Client, PASSWORD


def wait_log(panel, text, timeout=8):
    """Panel events are written in the background: poll the log for a while."""
    end = time.time() + timeout
    while time.time() < end:
        log = panel.hub.read("/var/log/wgctl.log")
        if text in log:
            return log
        time.sleep(0.2)
    raise AssertionError(f"{text!r} not in log")


def logged_in(panel, ip="10.77.0.10"):
    c = Client(panel, ip)
    st, loc, _, _ = c.login()
    assert st == 303 and loc == "/" and c.cookie
    st, _, t, _ = c.req("GET", "/")
    return c, c.csrf(t)


def test_redirects_and_security_headers(panel):
    c = Client(panel)
    st, loc, _, _ = c.req("GET", "/")
    assert st == 303 and loc == "/login"
    st, _, _, r = c.req("GET", "/login")
    h = dict(r.getheaders())
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert "max-age" in h["Strict-Transport-Security"]
    assert h["Cross-Origin-Opener-Policy"] == "same-origin"
    assert h.get("Server", "").strip() == "vpnadmin"


def test_login_requires_same_origin(panel):
    c = Client(panel)
    st, *_ = c.req("POST", "/login", {"user": "admin", "password": PASSWORD, "code": "1"}, origin=False)
    assert st == 403
    st, *_ = c.req("POST", "/login", {"user": "admin", "password": PASSWORD, "code": "1"},
                   origin=False, headers={"Origin": "https://evil.example"})
    assert st == 403


def test_non_ascii_login_is_401_not_500(panel):
    st, *_ = Client(panel).req("POST", "/login", {"password": "пароль", "code": "1"})
    assert st == 401


def test_lockout_after_five_failures(panel):
    c = Client(panel, "10.77.0.50")
    for _ in range(5):
        c.req("POST", "/login", {"user": "admin", "password": "wrong", "code": "1"})
    st, loc, t, _ = c.login()
    assert not c.cookie and "Too many failed attempts" in t


def test_spoofed_first_forwarded_for_is_ignored(panel):
    c = Client(panel, "1.2.3.4, 10.77.0.51")
    c.req("POST", "/login", {"user": "admin", "password": "wrong", "code": "1"})
    log = wait_log(panel, "10.77.0.51")
    assert "1.2.3.4" not in log


def test_csrf_and_origin_on_actions(panel):
    c, tok = logged_in(panel)
    assert c.req("POST", "/c/phone", {"act": "extend"})[0] == 403
    assert c.req("POST", "/c/phone", {"act": "extend", "csrf": tok}, origin=False,
                 headers={"Origin": "https://evil.example"})[0] == 403
    assert c.req("POST", "/c/phone", {"act": "extend", "csrf": "щось"})[0] == 403
    assert c.req("POST", "/c/phone", {"act": "extend", "csrf": tok})[0] == 303


def test_config_needs_code(panel):
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/c/phone/conf")
    assert "PrivateKey" not in t
    st, _, t, _ = c.req("POST", "/c/phone/conf", {"csrf": tok, "act": "file"})
    assert st == 303 and "PrivateKey" not in t, "right after login the config needs a fresh code"
    st, _, t, r = c.req("POST", "/c/phone/conf", {"csrf": tok, "act": "file", "code": panel.code()})
    assert st == 200 and "PrivateKey" in t
    assert "attachment" in (r.getheader("Content-Disposition") or "")
    wait_log(panel, "Config phone downloaded from the panel")


def test_five_wrong_codes_end_session(panel):
    c, tok = logged_in(panel)
    for _ in range(5):
        c.req("POST", "/c/phone", {"csrf": tok, "act": "admin_off", "code": "000000"})
    assert c.req("GET", "/")[1] == "/login"


def test_form_text_never_becomes_options(panel):
    c, tok = logged_in(panel)
    st, loc, _, _ = c.req("POST", "/new", {"csrf": tok, "name": "Audit1", "note": "--admin", "autorevoke": "1",
                                          "kind": "perm", "site": "nas"})
    assert loc == "/c/audit1", "uppercase is normalised"
    cl = panel.hub.state()["clients"]["audit1"]
    assert cl["note"] == "--admin" and not cl["admin"]


def test_dangerous_backends_rejected_in_panel(panel):
    c, tok = logged_in(panel)
    for bk in ("http://127.0.0.1:8090", "http://localhost:2019", "http://10.77.0.1:443",
               "http://169.254.169.254:80", "--insecure"):
        c.req("POST", "/sites", {"csrf": tok, "name": "audit-s", "backend": bk})
        assert "audit-s" not in panel.hub.state()["sites"], bk


def test_negative_content_length(panel):
    c, _ = logged_in(panel)
    s = socket.create_connection(("127.0.0.1", panel.port), timeout=10)
    s.sendall(f"POST /settings HTTP/1.1\r\nHost: x\r\nCookie: {c.cookie}\r\nX-Forwarded-For: {c.ip}\r\nContent-Length: -1\r\n"
              f"Origin: {panel.origin}\r\n\r\n".encode())
    assert s.recv(100).decode(errors="replace").split(" ")[1] == "400"


def test_pages_render_in_english(panel):
    c, _ = logged_in(panel)
    for p in ("/", "/log", "/log?cat=security", "/keys", "/keys?f=online", "/keys?f=server", "/keys/new", "/sites", "/s/nas",
              "/services", "/c/phone", "/settings", "/locations", "/l/home", "/users", "/access", "/access?tab=users",
              "/access?tab=check&k=phone&s=nas"):
        st, _, t, _ = c.req("GET", p)
        assert st == 200 and "<footer>" in t and "Traceback" not in t, p
        visible = re.sub(r"<[^>]+>", " ", t).replace("Українська", "")   # language names stay native
        assert not re.search("[А-Яа-яІіЇїЄє]", visible), (p, re.findall("[А-Яа-яІіЇїЄє][^<]{0,40}", visible)[:3])
    st, _, t, _ = c.req("GET", "/nope")
    assert st == 404


def test_logout(panel):
    c, tok = logged_in(panel)
    c.req("POST", "/logout", {"csrf": tok})
    assert c.req("GET", "/")[1] == "/login"


def test_location_add_and_router_config(panel):
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/locations")
    assert st == 200 and "/l/home" in t
    form = {"csrf": tok, "act": "add", "name": "office", "title": "Office", "networks": "10.20.0.0/24"}
    st, *_ = c.req("POST", "/locations", dict(form, code="000000"))
    assert "office" not in panel.hub.state()["locations"], "adding a location needs a valid code"
    st, loc, *_ = c.req("POST", "/locations", dict(form, code=panel.code()))
    assert st == 303 and "office" in panel.hub.state()["locations"]
    # right after creation the router config is shown without another code
    st, _, t, _ = c.req("POST", "/l/office/conf", {"csrf": tok, "fmt": "mikrotik"})
    assert st == 200 and "/interface wireguard add" in t
    wait_log(panel, "office")


def test_location_networks_change_needs_code(panel):
    c, tok = logged_in(panel)
    c.req("POST", "/l/home", {"csrf": tok, "act": "save", "title": "Home", "networks": "192.168.1.0/24,10.9.0.0/24"})
    assert panel.hub.state()["locations"]["home"]["networks"] == ["192.168.1.0/24"]
    c.req("POST", "/l/home", {"csrf": tok, "act": "save", "title": "Home", "networks": "192.168.1.0/24,10.9.0.0/24",
                              "code": panel.code()})
    assert panel.hub.state()["locations"]["home"]["networks"] == ["192.168.1.0/24", "10.9.0.0/24"]


def test_location_conf_needs_code_later(panel):
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("POST", "/l/home/conf", {"csrf": tok, "fmt": "wg"})
    assert "PrivateKey" not in t
    st, _, t, _ = c.req("POST", "/l/home/conf", {"csrf": tok, "fmt": "wg", "code": panel.code()})
    assert st == 200 and "PrivateKey" in t


def test_language_switch_keeps_session(panel):
    c, tok = logged_in(panel)
    st, *_ = c.req("POST", "/settings", {"csrf": tok, "act": "language", "language": "uk"})
    assert st == 303
    assert 'language = "uk"' in panel.hub.read("/etc/wgctl/config.toml")
    end = time.time() + 15
    while time.time() < end:
        try:
            st, _, t, _ = c.req("GET", "/settings?full=1")
            if st == 200 and "Налаштування" in t:
                break
        except OSError:
            pass
        time.sleep(0.3)
    else:
        raise AssertionError("panel did not come back in Ukrainian with the same session")


def test_location_reissue_and_delete_need_code(panel):
    c, tok = logged_in(panel)
    pub = panel.hub.state()["locations"]["home"]["pubkey"]
    c.req("POST", "/l/home", {"csrf": tok, "act": "reissue", "code": "000000"})
    assert panel.hub.state()["locations"]["home"]["pubkey"] == pub
    c.req("POST", "/l/home", {"csrf": tok, "act": "reissue", "code": panel.code()})
    assert panel.hub.state()["locations"]["home"]["pubkey"] != pub
    st, loc, *_ = c.req("POST", "/l/home", {"csrf": tok, "act": "rm", "code": panel.code()})
    assert "home" not in panel.hub.state()["locations"]


def test_login_form_without_passkeys(panel):
    st, _, t, _ = Client(panel).req("GET", "/login")
    assert 'name="user"' in t and 'name="password"' in t and 'name="code"' in t
    c = Client(panel)
    st, loc, _, _ = c.login()
    assert st == 303 and loc == "/" and c.cookie


def test_access_page_can_close_site_for_all_sites_key(panel):
    panel.hub.run("add", "mac", "--sites", "*", "--admin")
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access?q=nas")
    on = re.findall(r'name="on" value="([^"]+)" checked', t)
    assert "key|mac|s|nas" in on and "key|phone|s|nas" in on
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "keys", "on": [x for x in on if x != "key|mac|s|nas"]})
    assert panel.hub.state()["clients"]["mac"]["except"] == ["nas"]
    assert panel.hub.state()["clients"]["phone"]["sites"] == ["nas"]


def test_roles_in_panel(panel):
    c, tok = logged_in(panel)
    st, loc, _, _ = c.req("POST", "/keys/new", {"csrf": tok, "name": "pi_4b", "kind": "perm", "role": "server", "autorevoke": "1"})
    assert loc == "/c/pi_4b"
    cl = panel.hub.state()["clients"]["pi_4b"]
    assert (cl["role"], cl["ip"], cl["admin"]) == ("server", "10.77.0.20", False)
    _, _, t, _ = c.req("GET", "/c/pi_4b")
    assert "Name, role and address" in t and "10.77.0.20" in t
    ids = re.findall(r' id="([^"]+)"', t)
    assert len(ids) == len(set(ids)) and {"edit", "term", "conf", "remove", "ssh"} <= set(ids)
    _, _, t, _ = c.req("GET", "/keys?f=server")
    keys = t.split("<table", 1)[1].split("</table>", 1)[0]
    assert 'href="/c/pi_4b"' in keys and 'href="/c/phone"' not in keys
    _, _, t, _ = c.req("GET", "/")
    assert "r-server" in t and "r-admin" in t, "device rings are coloured by role"
    c.req("POST", "/c/pi_4b", {"csrf": tok, "act": "save", "role": "client", "ip": "77", "new": "pi_4b"})
    cl = panel.hub.state()["clients"]["pi_4b"]
    assert (cl["role"], cl["ip"]) == ("client", "10.77.0.77")
    _, loc, _, _ = c.req("POST", "/c/pi_4b", {"csrf": tok, "act": "save", "new": "Pi-Bot"})
    assert loc == "/c/pi-bot" and "pi-bot" in panel.hub.state()["clients"]
    c.req("POST", "/c/pi-bot", {"csrf": tok, "act": "save", "role": "admin"})
    assert panel.hub.state()["clients"]["pi-bot"]["role"] == "client", "admin only through the code-protected button"


def test_address_of_a_new_key(panel):
    """The number is chosen in the form; a taken one, one of another role or one a site still points to is refused."""
    c, tok = logged_in(panel)
    new = {"csrf": tok, "kind": "perm", "role": "client", "autorevoke": "1"}
    assert c.req("POST", "/keys/new", {**new, "name": "tv", "ip": "77"})[1] == "/c/tv"
    assert panel.hub.state()["clients"]["tv"]["ip"] == "10.77.0.77"
    for ip in ("77", "12", "abc"):
        st, loc, t, _ = c.req("POST", "/keys/new", {**new, "name": "tv2", "ip": ip})
        assert loc != "/c/tv2" and "tv2" not in panel.hub.state()["clients"], ip
    c.req("POST", "/sites", {"csrf": tok, "name": "cast", "backend": "http://10.77.0.77:8008"})
    _, _, t, _ = c.req("GET", "/c/tv")
    assert "cast" in t.split('id="remove"', 1)[1].split("</dialog>", 1)[0], "deleting names the sites that run on the device"
    c.req("POST", "/c/tv", {"csrf": tok, "act": "revoke", "code": panel.code()})
    assert panel.hub.state()["clients"]["tv"]["status"] == "revoked"
    c.req("POST", "/keys/new", {**new, "name": "tv2", "ip": "77"})
    assert "tv2" not in panel.hub.state()["clients"], "requests to cast would reach the new device"
    panel.hub.run("site", "rm", "cast")
    assert c.req("POST", "/keys/new", {**new, "name": "tv2", "ip": "77"})[1] == "/c/tv2", "the number is free again"


def test_forms_of_a_key_survive_odd_input(panel):
    c, tok = logged_in(panel)
    for act in ("save", "term"):                              # the key was deleted while its page was open
        assert c.req("POST", "/c/gone", {"csrf": tok, "act": act})[:2] == (303, "/keys")
    for ip in ("\u00b2", "\u0663", "-1", "7777"):
        assert c.req("POST", "/c/phone", {"csrf": tok, "act": "save", "ip": ip})[0] == 303
    assert panel.hub.state()["clients"]["phone"]["ip"] == "10.77.0.10"
    st, _, t, _ = c.req("POST", "/keys/new", {"csrf": tok, "name": "phone", "kind": "perm", "role": "client", "site": "nas", "ip": "60"})
    assert st == 200 and re.search(r'name="site" value="nas" checked', t) and 'value="60"' in t, "a refused form keeps what was chosen"
    assert not re.search(r'name="autorevoke" value="1" checked', t)
    # a location: a refused save does not rename it
    c.req("POST", "/l/home", {"csrf": tok, "act": "save", "name": "flat", "title": "x", "networks": "10.0.0.0/8"})
    assert "flat" not in panel.hub.state()["locations"]


def test_underscore_key_on_site_and_log_pages(panel):
    panel.hub.run("add", "macbook_m2")
    c, tok = logged_in(panel)
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "keys", "on": ["key|phone|s|nas", "key|macbook_m2|s|nas"]})
    assert "nas" in panel.hub.state()["clients"]["macbook_m2"]["sites"]
    st, _, t, _ = c.req("GET", "/log?client=macbook_m2")
    assert st == 200 and "Traceback" not in t


def test_admin_ssh_service_page(panel):
    panel.hub.run("add", "pi", "--role", "server")
    panel.hub.run("add", "guest1")
    panel.hub.run("set", "pi", "--ssh", "on")
    c = Client(panel)
    c.login()
    st, _, body, _ = c.req("GET", "/t/pi-ssh")
    assert st == 200
    assert "All keys with the admin role have access automatically" in body
    assert re.search(r'href="/c/phone"><svg[^>]*>(?:(?!</svg>).)*</svg>phone</a>(?:(?!class="ln").)*<span class="pill">always</span>', body), "an admin is listed, but not to be changed"
    assert 'href="/access?q=pi-ssh"' in body and 'value="access"' not in body and 'href="/c/guest1"><svg' not in body, "shown here, changed on the Access page"


def test_server_ssh_toggle_on_key_page(panel):
    panel.hub.run("add", "pi", "--role", "server")
    c, tok = logged_in(panel)
    st, _, body, _ = c.req("GET", "/c/pi")
    assert 'href="#ssh"' in body and 'value="ssh_on"' in body
    assert c.req("POST", "/c/pi", {"act": "ssh_on", "sport": "2222", "csrf": tok})[0] == 303
    sv = panel.hub.state()["services"]["pi-ssh"]
    assert (sv["target_port"], sv["admins"]) == (2222, True)
    _, _, body, _ = c.req("GET", "/c/pi")
    assert 'value="ssh_off"' in body and "pi-ssh." in body
    assert c.req("POST", "/c/pi", {"act": "ssh_off", "csrf": tok})[0] == 303
    assert "pi-ssh" not in panel.hub.state()["services"]
    _, _, body, _ = c.req("GET", "/c/phone")                  # an admin key has no such block
    assert "SSH for admins" not in body


def test_sites_page_sso_filters_and_add_form(panel):
    """SSO on the site page (off needs a code), new options in the add form, filters on the list."""
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/s/nas")
    assert "Single sign-on" in t and "There is no site with the sign-in page yet" in t and 'value="sso_on"' in t
    c.req("POST", "/sites", {"csrf": tok, "name": "auth", "backend": "http://127.0.0.1:9091"})
    c.req("POST", "/s/nas", {"csrf": tok, "act": "sso_on"})
    assert panel.hub.state()["sites"]["nas"]["sso"] is True
    st, _, t, _ = c.req("GET", "/s/nas")
    assert "There is no site with the sign-in page yet" not in t and 'value="sso_off"' in t
    st, _, t, _ = c.req("GET", "/s/auth")
    assert "This is the SSO sign-in page" in t and "nas" in t
    # turning SSO off weakens protection: without a fresh code it is refused
    c.req("POST", "/s/nas", {"csrf": tok, "act": "sso_off", "code": "000000"})
    assert panel.hub.state()["sites"]["nas"]["sso"] is True
    # add form: paths and SSO are applied right after the site is created
    c.req("POST", "/sites", {"csrf": tok, "name": "wiki", "backend": "http://192.168.1.11:80",
                             "paths": "/app/*, /api/*", "sso": "1"})
    w = panel.hub.state()["sites"]["wiki"]
    assert w["sso"] is True and w["paths"] == ["/app/*", "/api/*"]
    st, _, t, _ = c.req("GET", "/sites?f=sso")
    assert 'href="/sites?f=sso">SSO <b>2</b></a>' in t and ">wiki<" in t and ">nas<" in t and ">auth<" not in t
    st, _, t, _ = c.req("GET", "/sites")
    assert ">auth<" in t and "paths only" in t


def test_site_home_page_switch(panel):
    """Technical sites can be kept off the home page: from the add form and from the site settings."""
    c, tok = logged_in(panel)
    c.req("POST", "/sites", {"csrf": tok, "name": "hook", "backend": "http://127.0.0.1:8803", "tech": "1"})
    assert panel.hub.state()["sites"]["hook"]["home"] is False
    st, _, t, _ = c.req("GET", "/sites")
    assert "not on home page" in t
    st, _, t, _ = c.req("GET", "/s/hook")
    assert 'name="home" value="1">' in t
    c.req("POST", "/s/hook", {"csrf": tok, "act": "save", "backend": "http://127.0.0.1:8803", "home": "1"})
    assert "home" not in panel.hub.state()["sites"]["hook"]
    st, _, t, _ = c.req("GET", "/s/hook")
    assert 'name="home" value="1" checked>' in t


def test_users_section(panel):
    """SSO users in the panel: add with a password (sent on stdin), groups, keys, site access, 2FA reset needs a code."""
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/users")
    assert st == 200 and "SSO users" in t and 'value="add"' in t      # no users file yet: the panel manages them
    c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "anna", "display": "Anna K", "groups": "team, ops",
                             "role": "admin", "password": "correct horse battery", "code": panel.code()})
    yml = panel.hub.read("/etc/authelia/users.yml")
    assert "anna:" in yml and '"Anna K"' in yml and "$pbkdf2-sha512$310000$" in yml and 'groups: ["admin", "ops", "team"]' in yml
    assert "correct horse" not in yml
    c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "bob"})
    st, _, t, _ = c.req("GET", "/users/bob")
    assert st == 200 and "bob" in t
    # a key belongs to anna; anna may enter nas (SSO)
    panel.hub.run("site", "set", "nas", "--sso", "on")
    st, _, t, _ = c.req("GET", "/users/anna")
    cand = re.search(r'name="act" value="keys"><input type="hidden" name="cand" value="([^"]*)"', t).group(1)
    c.req("POST", "/users/anna", {"csrf": tok, "act": "keys", "cand": cand, "key": ["phone"]})
    assert panel.hub.state()["clients"]["phone"]["owners"] == ["anna"]
    st, _, t, _ = c.req("GET", "/users/anna")
    assert 'href="/s/nas">nas</a>' in t and "everyone who signed in" in t
    # site rights live on the Access page: only bob and the group team on nas
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "users", "r|bob|nas": "own", "g|bob|nas": "user", "r|group:team|nas": "profile", "r|*|nas": ""})
    assert sorted(panel.hub.state()["sites"]["nas"]["sso_grants"]) == ["bob", "group:team"]
    # new password: generated and shown once
    c.req("POST", "/users/bob", {"csrf": tok, "act": "password"})
    st, _, t, _ = c.req("GET", "/users/bob")
    assert "shown once" in t
    # deleting needs a fresh code
    c.req("POST", "/users/bob", {"csrf": tok, "act": "delete", "code": "000000"})
    assert "bob" in panel.hub.state()["sso"]["users"]


def test_user_admin_needs_code(panel):
    """Whoever sets a password or makes an admin gets into the sites: it needs a code, like the group admin on the Access page."""
    c, tok = logged_in(panel)
    users = lambda: panel.hub.state().get("sso", {}).get("users") or {}
    add = {"csrf": tok, "act": "add", "display": "X", "password": "correct horse battery"}
    st, _, t, _ = c.req("POST", "/users", {**add, "name": "boss", "role": "admin"})
    assert st == 200 and 'class="note bad"' in t and 'value="boss"' in t and "boss" not in users()
    c.req("POST", "/users", {**add, "name": "boss", "role": "user", "groups": "team, Admin"})
    assert "boss" not in users()
    c.req("POST", "/users", {**add, "name": "anna", "role": "user"})
    was = users()["anna"]
    for act in ({"act": "password", "password": "another long password"}, {"act": "invite"}, {"act": "save", "role": "admin"}, {"act": "save", "role": "user", "groups": "admin"}):
        c.req("POST", "/users/anna", {"csrf": tok, **act})
        c.req("POST", "/users/anna", {"csrf": tok, **act, "code": ""})
    assert users()["anna"] == was
    c.req("POST", "/users/anna", {"csrf": tok, "act": "save", "role": "user", "phone": "+380671112233"})
    assert users()["anna"]["phone"] == "+380671112233", "an ordinary change needs no code"
    c.req("POST", "/users/anna", {"csrf": tok, "act": "save", "role": "admin", "phone": "+380671112233", "code": panel.code()})
    assert users()["anna"]["role"] == "admin"


def test_apps_oidc(panel):
    """Applications outside the VPN (OIDC): turning on needs a code; add a Cloudflare Access client and an app
    with a secret; the secret is shown once; a new secret and deleting need a code."""
    c, tok = logged_in(panel)
    panel.hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "anna", "role": "admin", "password": "correct horse battery", "code": panel.code()})
    st, _, t, _ = c.req("GET", "/apps")
    assert st == 200 and 'value="oidc_on"' in t and 'action="/apps"' in t
    c.req("POST", "/apps", {"csrf": tok, "act": "oidc_on", "code": "000000"})
    assert not panel.hub.state()["sso"].get("oidc", {}).get("enabled")
    c.req("POST", "/apps", {"csrf": tok, "act": "oidc_on", "code": panel.code()})
    assert panel.hub.state()["sso"]["oidc"]["enabled"]
    st, _, t, _ = c.req("GET", "/apps")
    assert "https://auth.example.org/jwks.json" in t and 'name="kind"' in t
    c.req("POST", "/apps", {"csrf": tok, "act": "add", "id": "cf", "kind": "cloudflare", "team": "myteam"})
    st, _, t, _ = c.req("GET", "/apps/cf")
    assert st == 200 and "Client secret" in t and "https://auth.example.org/api/oidc/token" in t
    assert panel.hub.state()["sso"]["oidc"]["clients"]["cf"]["redirects"] == ["https://myteam.cloudflareaccess.com/cdn-cgi/access/callback"]
    c.req("POST", "/apps", {"csrf": tok, "act": "add", "id": "grafana", "kind": "secret", "allow": ["group:admin", "x y"],
                            "redirects": "https://grafana.example.net/cb\nhttps://grafana.example.net/cb2"})
    g = panel.hub.state()["sso"]["oidc"]["clients"]["grafana"]
    assert g["redirects"] == ["https://grafana.example.net/cb", "https://grafana.example.net/cb2"] and g["allow"] == ["group:admin"]
    c.req("POST", "/apps/grafana", {"csrf": tok, "act": "save", "name": "Grafana", "redirects": "https://grafana.example.net/cb",
                                    "auth_method": "client_secret_post"})
    g = panel.hub.state()["sso"]["oidc"]["clients"]["grafana"]
    assert g["name"] == "Grafana" and g["allow"] == [] and g["auth_method"] == "client_secret_post"
    old = g["hash"]
    c.req("POST", "/apps/grafana", {"csrf": tok, "act": "secret", "code": "000000"})
    assert panel.hub.state()["sso"]["oidc"]["clients"]["grafana"]["hash"] == old
    c.req("POST", "/apps/grafana", {"csrf": tok, "act": "secret", "code": panel.code()})
    assert panel.hub.state()["sso"]["oidc"]["clients"]["grafana"]["hash"] != old
    st, _, t, _ = c.req("GET", "/apps")
    assert "Grafana" in t and "Cloudflare Access" in t
    c.req("POST", "/apps/grafana", {"csrf": tok, "act": "delete", "code": panel.code()})
    assert "grafana" not in panel.hub.state()["sso"]["oidc"]["clients"]


def test_old_addresses_redirect(panel):
    """Old addresses keep working: the log is a page again, the server is in the settings."""
    c, tok = logged_in(panel)
    for old, new in (("/?client=phone&cat=security", "/log?client=phone&cat=security"),
                     ("/server", "/settings#vps"), ("/new", "/keys/new"),
                     ("/?f=server", "/keys?f=server"), ("/c/phone/conf", "/c/phone")):
        st, loc, _, _ = c.req("GET", old)
        assert (st, loc) == (303, new), old
    # forms of 1.x still post to the old addresses
    st, loc, _, _ = c.req("POST", "/new", {"csrf": tok, "name": "old-form", "kind": "perm", "autorevoke": "1"})
    assert loc == "/c/old-form" and "old-form" in panel.hub.state()["clients"]


def test_overview_is_read_only(panel):
    """The overview: the map, the server, and what needs attention, and no form that changes anything."""
    c, _ = logged_in(panel)
    st, _, t, _ = c.req("GET", "/")
    main = t.split('<main class="main">', 1)[1].split("</main>", 1)[0]
    assert st == 200 and all(x in main for x in ("Network map", "Needs attention")) and "<table" not in main
    assert not re.search(r'<form[^>]*method="post"', main, re.I), "no POST forms on the overview"
    assert 'action="/logout"' in t, "only the sidebar has the sign-out form"
    st, _, t, _ = c.req("GET", "/log?cat=security&n=999")
    assert st == 200 and 'class="on" href="/log?cat=security"' in t


def test_overview_attention_and_map_links(panel):
    """A site that does not answer is named with a link; a link of the map has a lane per direction."""
    hub = panel.hub
    hub.run("site", "add", "wiki", "http://127.0.0.1:8800")
    st = hub.state()
    st["sites"]["wiki"]["health"] = {"ok": False, "ts": int(time.time())}
    (hub.root / "etc/wgctl/state.json").write_text(json.dumps(st))
    c, _ = logged_in(panel)                              # after the changes: the panel caches what it read
    main = c.req("GET", "/")[2].split('<main class="main">', 1)[1]
    for k in hub.state()["clients"]:
        assert re.findall(rf'data-flow="c/{k}" data-i="(\d)"', main) == ["0", "1"] * 2, "to the hub and from it, on the map and on its phone version"
        assert f'data-k="c/{k}"' in main
    card = re.search(r'<g class="dm lc ok">.*?This VPS.*?</g>', main).group(0)
    assert re.search(r'<a href="/s/wiki"[^>]*data-s="not responding', card)
    assert '<circle class="dt bad"' in card and re.search(r'<text class="mi bad"[^>]*>wiki<', main), "red on the card and named beside it"
    assert re.search(r'<div class="pb bad">.*?Site wiki does not respond.*?href="/s/wiki"', main)


def test_map_with_more_locations_than_places(panel):
    """No card is drawn over another: the last one stands for the rest, a silent location is always seen."""
    st = panel.hub.state()
    base = st["locations"]["home"]
    for i in range(9):
        st["locations"][f"branch{i}"] = {**base, "title": f"Branch {i}", "ip": f"10.9.0.{230 + i}", "networks": [f"172.20.{i}.0/24"]}
    (panel.hub.root / "etc/wgctl/state.json").write_text(json.dumps(st))
    c, _ = logged_in(panel)
    page = c.req("GET", "/")[2]
    for svg, room in ((page.split('<div class="map">', 1)[1].split("</svg>", 1)[0], 7), (page.split('<div class="msys">', 1)[1].split("</svg>", 1)[0], 6)):
        cards = re.findall(r'<rect class="pl \w+" x="(\d+)" y="(\d+)"', svg)
        assert len(cards) == len(set(cards)) == room
        assert re.search(r'<a href="/locations" data-t="\d+ more"', svg)


def problems(c):
    main = c.req("GET", "/")[2].split('id="attention"', 1)[1].split("</section></section>", 1)[0]
    return re.findall(r'<div class="pb (\w+)">.*?<b>(.*?)</b><p>(.*?)</p>', main)


def test_overview_groups_problems_by_their_cause(panel):
    """Sites of a silent location are named with it; three and more in one place are one line; words of a key are escaped."""
    hub = panel.hub
    hub.run("location", "add", "attic", "--title", "Attic", "--networks", "10.44.0.0/24")
    for i in range(3):
        hub.run("site", "add", f"far{i}", f"http://10.44.0.{5 + i}:80")
        hub.run("site", "add", f"own{i}", f"http://127.0.0.1:{8800 + i}")
    st = hub.state()
    for i in range(3):
        for n in (f"far{i}", f"own{i}"):
            st["sites"][n]["health"] = {"ok": False, "ts": int(time.time())}
    st["clients"]["phone"].update(suspect="<b>Tor</b>", suspect_at=int(time.time()))
    (hub.root / "etc/wgctl/state.json").write_text(json.dumps(st))
    c, _ = logged_in(panel)
    found = problems(c)
    levels = [k for k, *_ in found]
    assert levels == sorted(levels, key=["bad", "warn", "info"].index), "the worst first"
    attic = [w for k, t, w in found if "Attic" in t]
    assert len(attic) == 1 and "far0, far1, far2" in attic[0]
    assert ("bad", "Sites and services not responding on the VPS itself: 3", "own0, own1, own2.") in found
    assert not any("Site own" in t or "Site far" in t for _, t, _ in found)
    assert any("phone" in t and w == "&lt;b&gt;Tor&lt;/b&gt;." for _, t, w in found)
    t = c.req("GET", "/")[2]
    n = sum(k != "info" for k in levels)
    assert f'href="#attention">Needs attention: {n}</a>' in t


def test_navigation_and_new_pages(panel):
    c, _ = logged_in(panel)
    st, _, t, _ = c.req("GET", "/keys")
    nav = t.split('<ul class="nav">', 1)[1].split("</ul>", 1)[0]
    for href in ("/", "/locations", "/keys", "/sites", "/services", "/users", "/access", "/settings"):
        assert f'href="{href}"' in nav, href
    assert 'href="/keys" class=on aria-current=page' in nav
    assert 'href="/c/phone"' in t and 'href="#new"' in t and 'action="/keys/new"' in t
    st, _, t, _ = c.req("GET", "/c/phone")
    assert 'href="/access?tab=keys&amp;q=phone"' in t and 'name="act" value="sites"' not in t, "site rights moved off the key page"
    st, loc, _, _ = c.req("GET", "/c/phone/access")
    assert st == 303 and loc == "/access?tab=keys&q=phone"
    st, _, t, _ = c.req("GET", "/sites")
    assert 'id="add-tcp"' not in t and 'id="add"' in t
    st, _, t, _ = c.req("GET", "/services")
    assert st == 200 and 'id="add-tcp"' in t and 'action="/t/new"' in t
    st, _, t, _ = c.req("GET", "/access")
    assert st == 200 and 'role="tablist"' in t and 'href="/access?tab=check"' in t
    st, _, t, _ = c.req("GET", "/settings?full=1")
    for anchor in ("panel", "vps", "sso", "notify", "keys", "lang"):
        assert f'id="{anchor}"' in t, anchor
    assert "<h2>Backups</h2>" in t, "server actions moved to settings"


def test_search_index_needs_session(panel):
    st, loc, _, _ = Client(panel).req("GET", "/api/search")
    assert (st, loc) == (303, "/login")
    c, _ = logged_in(panel)
    st, _, t, r = c.req("GET", "/api/search")
    assert st == 200 and r.getheader("Content-Type").startswith("application/json")
    items = json.loads(t)
    assert {"t": "phone", "u": "/c/phone", "k": "key", "d": ""}.items() <= next(x for x in items if x["u"] == "/c/phone").items()
    assert any(x["u"] == "/s/nas" for x in items) and any(x["u"] == "/settings#vps" for x in items)


def test_static_assets(panel):
    c = Client(panel)
    for path, ctype in (("/static/app.css", "text/css"), ("/static/icons.svg", "image/svg+xml"),
                        ("/static/theme.js", "application/javascript")):
        st, _, t, r = c.req("GET", path)
        assert st == 200 and r.getheader("Content-Type").startswith(ctype), path
    st, _, t, r = c.req("GET", "/login")
    csp = r.getheader("Content-Security-Policy")
    assert "default-src 'self'" in csp and "unsafe-inline" not in csp
    assert "<script>" not in t and " style=" not in t


def test_settings_open_as_a_shell(panel):
    """The page comes at once with the first section; the others are read one by one, or all together without JS."""
    c, _ = logged_in(panel)
    st, _, t, _ = c.req("GET", "/settings")
    assert st == 200 and t.count(" data-lazy>") == 5 and 'value="passwd"' in t and "<h2>Backups</h2>" not in t
    assert '<noscript><meta http-equiv="refresh" content="0;url=/settings?full=1"></noscript>' in t
    st, _, t, _ = c.req("GET", "/settings?part=vps")
    assert st == 200 and 'id="vps"' in t and "<h2>Backups</h2>" in t and 'id="notify"' not in t
    st, _, t, _ = c.req("GET", "/settings?part=nope")
    assert st == 200 and t.count(" data-lazy>") == 5


def test_background_read_keeps_messages(panel):
    c, tok = logged_in(panel)
    c.req("POST", "/s/nas", {"csrf": tok, "act": "save", "backend": "http://192.168.1.10:5000", "note": "x", "log": "full", "home": "1"})
    st, _, t, _ = c.req("GET", "/s/nas", headers={"X-Background": "1", "X-Refresh": "active"})
    assert st == 200 and 'class="tst' not in t
    st, _, t, _ = c.req("GET", "/s/nas")
    assert 'class="tst ok"' in t


def test_idle_page_does_not_prolong_session(panel):
    m = panel.mod
    tok = m["new_session"]("10.77.0.10", "ua", 1)
    s, h = m["SESSIONS"][tok], m["H"].__new__(m["H"])
    h.client_address, h.path = ("10.77.0.10", 0), "/"

    def visit(kind):
        h.headers = {"Cookie": f"{m['COOKIE']}={tok}", "X-Refresh": kind}
        return h.session()[1]
    s["seen"] = before = time.time() - 600
    assert visit("idle") is s and s["seen"] == before
    assert visit("active") is s and s["seen"] > before
    s["seen"], h.path = before, "/api/live"
    assert visit("active") is s and s["seen"] == before, "neither does the live data stream"
    s["seen"] = time.time() - m["IDLE_SEC"] - 5
    assert visit("idle") is None, "an idle page is signed out in time"


def test_locations_table(panel):
    c, _ = logged_in(panel)
    st, _, t, _ = c.req("GET", "/locations")
    row = t.split('<tr data-href="/l/home">', 1)[1].split("</tr>", 1)[0]
    assert "192.168.1.0/24" in row and 'href="/s/nas"' in row and 'class="mini"' in row and "↓" in row


def test_charts_carry_their_data(panel):
    c, _ = logged_in(panel)
    st, _, t, _ = c.req("GET", "/c/phone")
    raw = html.unescape(re.search(r'data-chart="([^"]*)"', t).group(1))
    d = json.loads(raw)
    assert d["kind"] == "bars" and d["fmt"] == "bytes" and [x["k"] for x in d["series"]] == ["tx:phone", "rx:phone"]
    assert "<svg" in t.split("data-chart=", 1)[1][:len(raw) * 6 + 400], "the server's SVG is there for browsers without JS"


def test_second_factor_and_sign_in_look(panel):
    hub, c = panel.hub, panel.c if hasattr(panel, "c") else Client(panel)
    c.login()
    hub.run("sso", "user", "add", "anna")
    d = hub.root / "etc/authelia"
    (d / "configuration.yml").write_text("access_control:\n  rules:\n    - domain: '*.example.org'\n      subject: 'group:admin'\n"
                                         "      policy: two_factor\n    - domain: '*.example.org'\n      policy: one_factor\n")
    t = c.req("GET", "/users/anna")[2]
    assert 'value="mfa_on"' in t and "every admin is asked" in t
    c.req("POST", "/users/anna", {"csrf": c.csrf(t), "act": "mfa_on"})
    assert hub.state()["sso"]["users"]["anna"]["mfa"] is True
    t = c.req("GET", "/users/anna")[2]
    assert 'value="mfa_off"' in t and "every admin is asked" not in t
    c.req("POST", "/users/anna", {"csrf": c.csrf(t), "act": "mfa_off", "code": "000000"})
    assert hub.state()["sso"]["users"]["anna"]["mfa"] is True, "turning it off needs a code"
    c.req("POST", "/apps", {"csrf": c.csrf(t), "act": "look", "theme": "dark", "logo": "hub"})
    assert hub.state()["sso"]["look"] == {"theme": "dark", "logo": "hub"}


def test_messages_say_what_changed(panel):
    """A saved form names the object and the fields that differ; many keys of a user are one message; nothing waits before the sign-in."""
    hub = panel.hub
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/")
    assert 'class="tst' not in t, "a new session starts without cards"
    c.req("POST", "/s/nas", {"csrf": tok, "act": "save", "backend": hub.state()["sites"]["nas"]["backend"], "note": "The big disk", "home": "1"})
    t = html.unescape(c.req("GET", "/s/nas")[2])
    assert "Site nas saved." in t and "note: – → The big disk" in t and "address:" not in t
    c.req("POST", "/s/nas", {"csrf": tok, "act": "save", "backend": hub.state()["sites"]["nas"]["backend"], "note": "The big disk", "home": "1"})
    assert "The values are the same as before" in c.req("GET", "/s/nas")[2]


def test_hub_name_is_changed_in_settings(panel):
    c, tok = logged_in(panel)
    cfg = lambda: panel.hub.read("/etc/wgctl/config.toml")
    assert 'name="brand" value="Test VPN"' in c.req("GET", "/settings?full=1")[2]
    c.req("POST", "/settings", {"csrf": tok, "act": "brand", "brand": "  Home  & Co "})
    assert 'brand = "Home & Co"' in cfg()
    t = c.req("GET", "/")[2]
    assert "· Home &amp; Co</title>" in t and "<span>Home &amp; Co</span>" in t and "Test VPN" not in t.split('class="toasts"')[0]
    stub = next((panel.hub.root / "var/lib/wgctl/stub").glob("*.html")).read_text()
    assert "Home &amp; Co" in stub, "pages served by Caddy carry the new name too"
    for bad in ('a"b', "a\\b", "<b>", "{{.Host}}", "$(x)", "", "x" * 41):
        c.req("POST", "/settings", {"csrf": tok, "act": "brand", "brand": bad})
        assert 'brand = "Home & Co"' in cfg(), bad
    c.req("POST", "/settings", {"csrf": "x", "act": "brand", "brand": "Other"})
    assert 'brand = "Home & Co"' in cfg()


def test_address_ranges_in_settings(panel):
    """Ranges are changed in the settings; when the numbers for locations run out, no location can be added."""
    c, tok = logged_in(panel)
    _, _, t, _ = c.req("GET", "/settings?full=1")
    assert "Address ranges" in t and 'name="admin"' in t and "data-ranges=" in t
    form = {"csrf": tok, "act": "ranges", "location": "2-3", "admin": "10-19, 60-69", "server": "20-50", "client": "70-250"}
    assert c.req("POST", "/settings", form)[1] == "/settings#keys"
    cfg = panel.hub.read("/etc/wgctl/config.toml")
    assert 'admin = "10-19, 60-69"' in cfg and 'location = "2-3"' in cfg
    for bad in ({"admin": "10-30"}, {"client": ""}, {"location": "2-3 admin=5"}, {"server": '"x'}):
        c.req("POST", "/settings", {**form, **bad})
    assert panel.hub.read("/etc/wgctl/config.toml") == cfg, "a refused form changes nothing"
    n = len(panel.hub.state()["locations"])
    for i in range(n, 2):
        panel.hub.run("location", "add", f"loc{i}")
    time.sleep(panel.mod["CACHE_SEC"] + .1)
    _, _, t, _ = c.req("GET", "/locations")
    assert 'name="networks"' not in t and "Address ranges" in t, "the form is replaced by the reason"
    c.req("POST", "/locations", {"csrf": tok, "act": "add", "name": "extra", "code": panel.code()})
    assert "extra" not in panel.hub.state()["locations"]


def test_keys_stand_in_tables_by_role(panel):
    c, tok = logged_in(panel)
    panel.hub.run("add", "box", "--role", "server")
    time.sleep(panel.mod["CACHE_SEC"] + .1)        # changed past the panel, so it may show what it has read
    t = c.req("GET", "/keys")[2]
    assert t.count("<table") == len({k["role"] for k in panel.hub.state()["clients"].values() if k["status"] != "revoked"})
    assert t.index("kg-h r-admin") < t.index("kg-h r-server")


def test_key_page_explains_what_to_do(panel):
    """A state that needs the admin comes with its reason and the steps out of it."""
    h = panel.hub
    c = Client(panel)
    c.login()
    f = h.root / "etc/wgctl/state.json"
    for change, words in (
            ({"moved": {"from": "10.77.0.60", "ts": int(time.time()), "rx": 0}}, ("waits for its new address", "10.77.0.60", "<ol>")),
            ({"status": "disabled", "disabled_reason": "double"}, ("several devices used it", "Reissue the config", "<ol>")),
            ({"suspect": "new country DE", "suspect_kind": "country", "suspect_at": int(time.time())}, ("new country DE", "It's me, trust", "<ol>"))):
        st = json.loads(f.read_text())
        old = json.dumps(st)
        st["clients"]["phone"].update(change)
        f.write_text(json.dumps(st))
        time.sleep(panel.mod["CACHE_SEC"] + .1)
        page = html.unescape(c.req("GET", "/c/phone")[2]).lower()
        for w in words:
            assert w.lower() in page, (change, w)
        f.write_text(old)


def test_closed_windows_stay_hidden():
    """A class with a display of its own must not reveal a closed <dialog> (1.22.0 showed the quick search on every page)."""
    css = (Path(__file__).resolve().parent.parent / "share/static/app.css").read_text()
    assert "dialog:not([open]){display:none!important}" in css


def test_who_gets_which_messages(panel):
    """The table of events: saved as it stands; the guard events of the group go off only with a code."""
    c, tok = logged_in(panel)
    show = lambda: json.loads(panel.hub.run("notify", "show", "--json").stdout)
    ev = lambda: {x["key"]: x for x in show()["events"]}
    t = c.req("GET", "/settings?part=notify")[2]
    assert "There is no group chat" in t and "goes to nobody" not in t.split("<table")[1]
    was = ev()
    form = {"csrf": tok, "act": "notify_rules", "users": "1",
            **{f"{k}-{x['key']}": "1" for x in was.values() for k in ("group", "owner") if x[k]}}
    c.req("POST", "/settings", {k: v for k, v in form.items() if k != "group-log"})
    assert ev() == was, "no code, nothing is saved"
    form.pop("owner-exp")
    form["group-on"] = "1"
    c.req("POST", "/settings", form)
    assert ev()["exp"]["owner"] is False and ev()["on"]["group"] is True
    c.req("POST", "/settings", {"csrf": tok, "act": "notify_when", "on": "1", "from": "22:30", "to": "06:15", "report_at": "09:00"})
    n = show()
    assert n["quiet"] == {"on": True, "from": "22:30", "to": "06:15"} and n["merge"] is False and n["report_at"] == "09:00"
    c.req("POST", "/settings", {"csrf": tok, "act": "notify_when", "from": "25:99", "to": "x", "report_at": "09:30"})
    assert show()["quiet"] == n["quiet"] and show()["report_at"] == "09:00"
    c.req("POST", "/settings", {"csrf": "x", "act": "notify_when", "from": "01:00", "to": "02:00"})
    assert show()["quiet"] == n["quiet"]
    form.pop("group-log")
    c.req("POST", "/settings", {**form, "code": panel.code()})
    assert ev()["log"]["group"] is False


def test_page_of_message_texts(panel):
    c, tok = logged_in(panel)
    texts = lambda: {m["key"]: m for m in json.loads(panel.hub.run("notify", "show", "--json").stdout)["messages"]}
    for k in texts():
        assert c.req("GET", "/texts?m=" + k)[0] == 200, k
    assert c.req("GET", "/texts?m=nope")[0] == 200
    m = next(m for m in texts().values() if m["owner"] and "name" in m["words"])
    where = "/texts?m=" + m["key"]
    assert c.req("POST", where, {"csrf": tok, "act": "text", "admin": "<b>{name}</b> & co", "owner": m["owner"]})[1] == where
    assert texts()[m["key"]]["mine"] == {"admin": "<b>{name}</b> & co"}
    t = c.req("GET", where)[2]
    assert "&lt;b&gt;{name}&lt;/b&gt; &amp; co</textarea>" in t and "<b>{name}" not in t
    c.req("POST", where, {"csrf": tok, "act": "text", "admin": "{nosuch}", "owner": ""})
    assert texts()[m["key"]]["mine"] == {"admin": "<b>{name}</b> & co"}, "an unknown word is refused"
    c.req("POST", where, {"csrf": "x", "act": "text_std"})
    assert texts()[m["key"]]["mine"]
    c.req("POST", where, {"csrf": tok, "act": "text_std"})
    assert not texts()[m["key"]]["mine"]


def test_exceptions_of_a_key(panel):
    c, tok = logged_in(panel)
    panel.hub.run("set", "phone", "--phone", "+15551230009")
    own = lambda: panel.hub.state()["clients"]["phone"].get("notify") or {}
    assert "No exceptions" in c.req("GET", "/c/phone")[2]
    c.req("POST", "/c/phone", {"csrf": tok, "act": "own", "exp": "0", "net": "1", "bad": "1", "sus": ""})
    assert own() == {"exp": False, "net": True}, "events that are not for users stay out"
    assert "Exceptions:" in c.req("GET", "/c/phone")[2]
    c.req("POST", "/c/phone", {"csrf": tok, "act": "own_reset"})
    assert own() == {}


def test_end_one_session(panel):
    c, tok = logged_in(panel)
    t = c.req("GET", "/settings?part=panel")[2]
    assert "this session" in t and 'value="session_end"' not in t
    d = Client(panel)
    d.login(code=panel.code())
    t = c.req("GET", "/settings?part=panel")[2]
    sid = re.search(r'name="sid" value="([^"]+)"', t).group(1)
    assert sid not in d.cookie, "the page never shows the session itself"
    c.req("POST", "/settings", {"csrf": tok, "act": "session_end", "sid": "nope"})
    assert d.req("GET", "/")[0] == 200
    c.req("POST", "/settings", {"csrf": tok, "act": "session_end", "sid": sid})
    assert d.req("GET", "/")[0] == 303 and c.req("GET", "/")[0] == 200


def test_reading_never_clears_the_cache(panel):
    """A read taken for a change would throw away what the page has just read, and every call would run twice."""
    src = (Path(__file__).resolve().parent.parent / "src/vpnadmin").read_text()
    calls = re.findall(r'wgj\(("[^)]*)\)', src) + re.findall(r'\(("[a-z]+"(?:, "[a-z0-9-]+")*),?\)', " ".join(re.findall(r"prefetch\((.*)", src)))
    assert len(calls) > 40
    for c in calls:
        args = re.findall(r'"([^"]*)"', c)
        assert panel.mod["_is_read"]([*args, "--json"]), c


def test_servers_stand_on_the_inner_orbit(panel):
    panel.hub.run("add", "box", "--role", "server")
    c, _ = logged_in(panel)
    main = c.req("GET", "/")[2]
    big = main[main.index('<div class="map'):main.index('<div class="msys')]
    ring = [tuple(map(float, m)) for m in re.findall(r'<ellipse class="ring(?: outer)?" cx="(\d+)" cy="(\d+)" rx="(\d+)" ry="(\d+)"', big)]

    def orbit(name):
        x, y = map(float, re.search(rf'href="/c/{name}".*?translate\((\d+) (\d+)\)', big).groups())
        return min((0, 1), key=lambda i: abs(((x - ring[i][0]) / ring[i][2]) ** 2 + ((y - ring[i][1]) / ring[i][3]) ** 2 - 1))
    assert orbit("box") == 0 and orbit("phone") == 1


def test_access_headings_are_level(panel):
    panel.hub.run("site", "set", "nas", "--note", "Files of the family")
    c, _ = logged_in(panel)
    main = c.req("GET", "/access")[2]
    head = main[main.index("<thead>"):main.index("</thead>")]
    cols = re.findall(r'<th class="col".*?</th>', head)
    assert len(cols) and all(x.count('class="nt n1"') == 1 for x in cols), "every column keeps the room for a description"
    nas = next(x for x in cols if 'data-n="nas"' in x)
    assert nas.index(">nas</a>") < nas.index("Files of the family") < nas.index(">Home<")
    assert "data-flip" not in main

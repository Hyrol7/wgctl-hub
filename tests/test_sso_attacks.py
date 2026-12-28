"""What a signed-in user, a visitor or a backend could do to get somebody else's rights. The behaviour was checked with a real Authelia
and Caddy; here: the configuration that stops it stays in place."""
import json
import re

import pytest


@pytest.fixture
def sso(hub_en):
    h = hub_en
    new = h.root / "caddy28"
    new.write_text("#!/bin/sh\n[ \"$1\" = list-modules ] && echo http.handlers.log_append\nexit 0\n")
    new.chmod(0o755)
    h.env["WGCTL_CADDY_BIN"] = str(new)
    h.run("site", "add", "auth", "http://127.0.0.1:9091")
    h.run("sso", "user", "add", "anna", "--role", "admin", "--groups", "ops")
    h.run("sso", "user", "add", "bob")
    for n in ("nas", "plain"):
        h.run("site", "add", n, "http://127.0.0.1:8800")
    h.run("site", "set", "nas", "--sso", "on", "--sso-groups", "editors")
    h.run("site", "revoke", "nas", "*")
    h.run("site", "grant", "nas", "anna", "--role", "viewer", "--groups", "editors")
    h.run("add", "phone", "--sites", "auth,nas,plain")
    return h


def site(h, name):
    return h.read("/etc/caddy/wgctl.caddy").split(f"handle @site_{name} {{")[1].split("\n\t@site_")[0]


def test_session_cookie_never_reaches_a_backend(sso):
    line = 'header_up Cookie "(^|; *)(authelia_session)=[^;]*" ""'
    assert line in site(sso, "nas") and line in site(sso, "plain")
    assert "Cookie" not in site(sso, "auth"), "Authelia itself needs it"
    conf = sso.root / "etc/authelia/configuration.yml"
    conf.write_text("theme: auto\nsession:\n  name: 'hub_sid'\n  cookies:\n    - domain: 'example.org'\n      name: other.sid\nstorage:\n  name: no\n")
    sso.run("render")
    names = re.search(r'header_up Cookie "\(\^\|; \*\)\(([^)]*)\)', site(sso, "plain")).group(1)
    assert names == r"authelia_session|hub_sid|other\.sid"
    cut = lambda c: re.sub(r"^; *", "", re.sub(rf"(^|; *)({names})=[^;]*", "", c))
    assert cut("authelia_session=x; a=1") == cut("a=1; hub_sid=x") == "a=1"
    assert cut("xauthelia_session=1; other.sid=2; b=3") == "xauthelia_session=1; b=3" and cut("hub_sid=x") == ""


def test_visitor_cannot_forge_or_hide_who_he_is(sso):
    nas = site(sso, "nas")
    ask = nas.index("forward_auth")
    for x in ("request_header -Remote-User", "request_header -Remote_*", "@sso_hop_nas header_regexp Connection (?i)remote",
              "request_header @sso_hop_nas -Connection"):
        assert nas.index(x) < ask, x
    assert "header_up -Authorization" in nas[ask:].split("}")[0], "no password sign-in past the portal"
    assert "header_up -Remote_*" in site(sso, "plain")


def test_own_grant_as_in_profile_beats_the_one_for_everyone(sso):
    sso.run("site", "grant", "nas", "*", "--role", "admin")
    sso.run("site", "grant", "nas", "bob", "--role", "profile")
    nas = site(sso, "nas")
    assert nas.index('request_header @sso_a_nas Remote-Groups "admin"') < nas.index("request_header @sso_u_nas_2 Remote-Groups {http.vars.wgctl_ag}")


def test_linked_application_gets_the_groups_of_its_site(sso):
    sso.run("sso", "oidc", "on")
    sso.run("sso", "oidc", "client", "add", "app", "--redirect", "https://app.example.net/cb", "--site", "nas")
    sso.run("sso", "oidc", "client", "add", "free", "--redirect", "https://free.example.net/cb")
    yml = lambda: sso.read("/etc/authelia/oidc.yml")
    app = lambda: yml().split('client_id: "app"')[1].split("client_id:")[0]
    expr = lambda: json.loads(re.search(r"expression: (.*)", yml()).group(1))
    assert expr() == 'username == "anna" ? ["viewer", "editors"] : (groups.filter(g, false))'
    assert 'claims_policy: "wgctl_app"' in app() and '- "wgctl_groups"' in app() and '- "groups"' not in app()
    assert 'claims_policy: "wgctl"' in yml().split('client_id: "free"')[1] and '- "groups"' in yml().split('client_id: "free"')[1]
    auth = site(sso, "auth")
    assert "query client_id=app\n" in auth and 'query scope "(^| )groups( |$)" "${1}wgctl_groups${2}"' in auth
    # only the groups change: the application has to learn that too
    sso.run("site", "grant", "nas", "anna", "--role", "user")
    assert expr().startswith('username == "anna" ? ["user"] :')
    sso.run("site", "grant", "nas", "group:ops", "--role", "profile")
    sso.run("site", "set", "nas", "--sso-roles", "user,viewer")
    assert expr() == ('username == "anna" ? ["user"] : ("ops" in groups && ("user" in groups || "viewer" in groups) ? groups : '
                      '(groups.filter(g, false)))')
    # every grant as in the profile: Authelia's own groups are right
    sso.run("site", "grant", "nas", "anna", "--role", "profile")
    assert "wgctl_groups" not in yml() and "expression" not in yml() and "wgctl_groups" not in site(sso, "auth")


def test_authelia_reads_changes_of_users_at_once(sso):
    (sso.root / "etc/authelia/configuration.yml").write_text("theme: auto\n")
    sso.run("render")
    base = sso.read("/etc/authelia/wgctl.yml")
    assert "watch: true" in base and "refresh_interval: 'always'" in base and "password_change:\n    disable: true" in base
    assert "/etc/authelia/wgctl.yml" in sso.read("/etc/systemd/system/authelia.service.d/wgctl-oidc.conf")


def test_two_users_cannot_share_an_email(sso):
    for args in (("add", "eve", "--email", "ANNA@example.org"), ("set", "bob", "--email", "anna@example.org")):
        r = sso.run("sso", "user", *args, ok=False)
        assert r.returncode != 0 and "anna" in r.stderr
    sso.run("sso", "user", "set", "anna", "--email", "eve@example.org")
    assert sso.run("sso", "user", "add", "eve", ok=False).returncode != 0, "the default address of a new user counts too"
    sso.run("sso", "user", "set", "anna", "--email", "eve@example.org")


def test_internal_backend_never_sees_a_forged_source_header(sso):
    """A signed-in key could tell a backend a false source address with X-Real-Ip, Forwarded or Via. Caddy sets
    X-Forwarded-* itself; these three it would pass on, so on an internal site they are removed."""
    for name in ("nas", "plain"):
        block = site(sso, name)
        for h in ("-X-Real-Ip", "-Forwarded", "-Via"):
            assert f"header_up {h}" in block, (name, h)
    # a public site keeps them: there the client is Cloudflare, which sets the real visitor address
    sso.run("cloudflare", "--zone", "0" * 32)
    sso.env["WGCTL_CF_FAKE"] = "1"
    sso.run("site", "set", "plain", "--public", "on")
    pub = sso.read("/etc/caddy/wgctl.caddy").split("\nplain.example.org {")[1]
    assert "header_up -Forwarded" not in pub and "header_up -X-Real-Ip" not in pub


def test_paths_site_refuses_traversal_and_path_parameters(sso):
    """--paths is a boundary: only the listed paths reach the backend. A path with '..', ';' or '\\' is refused before
    the list is checked, because a backend could read /api/..;/x as /x and so leave the allowed paths."""
    sso.run("site", "set", "nas", "--paths", "/api/*", "--paths", "/health")
    nas = site(sso, "nas")
    assert "@trav_nas path_regexp" in nas
    guard = nas.split("@trav_nas path_regexp ")[1].split("\n")[0]
    for bad in (r"\.\.", ";", "%2e%2e", "%3b", "%5c", "\\\\"):
        assert bad in guard, bad
    assert nas.index("handle @trav_nas {") < nas.index("handle @paths_nas {"), "the guard runs first"

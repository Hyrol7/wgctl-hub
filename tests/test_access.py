"""Access model (state 4): several key owners, per-site roles, groups and grants, the 1.x migration and
`wgctl access apply`."""
import json
import subprocess
import sys

from conftest import WGCTL


def users_yml(hub):
    return hub.read("/etc/authelia/users.yml")


def setup_users(hub):
    hub.run("sso", "user", "add", "anna", "--role", "admin", "--groups", "team")
    hub.run("sso", "user", "add", "bob", "--groups", "team,ops")
    hub.run("sso", "user", "add", "carl", "--role", "viewer")
    hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub.run("site", "add", "nas", "http://127.0.0.1:8800")
    hub.run("site", "add", "wiki", "http://127.0.0.1:8801")
    hub.run("site", "add", "docs", "http://127.0.0.1:8802")
    hub.run("add", "laptop", "--sites", "*", "--admin")


def block(hub, site):
    wild = hub.read("/etc/caddy/wgctl.caddy").split("*.example.org {", 1)[1]
    return wild.split(f"handle @site_{site} {{", 1)[1].split("\n\t}", 1)[0]


def write_old_state(hub, mutate):
    """Turn the current state into a 1.x one (version 3) and let the test shape it."""
    path = hub.root / "etc/wgctl/state.json"
    st = json.loads(path.read_text())
    st["version"] = 3
    for s in st["sites"].values():
        s.pop("sso_grants", None)
        s.pop("sso_groups", None)
    for c in st["clients"].values():
        c.pop("owners", None)
    mutate(st)
    path.write_text(json.dumps(st))
    return st


def apply_batch(hub, batch, *extra, ok=True, env=None):
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "access", "apply", *extra], input=json.dumps(batch),
                       env=env or hub.env, capture_output=True, text=True, timeout=60)
    if ok:
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    assert r.returncode != 0, r.stdout
    return r


# --- key owners -----------------------------------------------------------------------------------------------
def test_key_owners(hub_en):
    setup_users(hub_en)
    hub_en.run("add", "pc")
    hub_en.run("set", "pc", "--owners", "anna,bob")
    v = json.loads(hub_en.run("show", "pc", "--json").stdout)
    assert v["owners"] == ["anna", "bob"] and v["owner"] == "anna"
    hub_en.run("set", "pc", "--owner-add", "carl", "--owner-rm", "anna")
    assert hub_en.state()["clients"]["pc"]["owners"] == ["bob", "carl"]
    assert "owner" not in hub_en.state()["clients"]["pc"]
    hub_en.run("set", "pc", "--owner", "anna")          # the 1.x form replaces all owners
    assert hub_en.state()["clients"]["pc"]["owners"] == ["anna"]
    assert hub_en.run("set", "pc", "--owner-add", "nobody", ok=False).returncode != 0
    assert hub_en.run("set", "pc", "--owner", "anna", "--owners", "bob", ok=False).returncode != 0
    hub_en.run("set", "pc", "--owners", "anna,bob")
    # every owner sees the key on their page; removing a user drops them from the owners only
    users = {u["name"]: u for u in json.loads(hub_en.run("sso", "user", "list", "--json").stdout)}
    assert users["anna"]["keys"] == ["pc"] and users["bob"]["keys"] == ["pc"]
    hub_en.run("sso", "user", "rm", "anna")
    assert hub_en.state()["clients"]["pc"]["owners"] == ["bob"]
    hub_en.run("set", "pc", "--owners", "none")
    assert hub_en.state()["clients"]["pc"]["owners"] == []


def test_portal_counts_every_owner(hub_en):
    setup_users(hub_en)
    hub_en.run("add", "shared", "--sites", "wiki")
    hub_en.run("set", "shared", "--owners", "bob,carl")
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    subprocess.run([sys.executable, "-I", str(WGCTL), "sso", "portal", "on"], env=dict(hub_en.env, WGCTL_CF_FAKE="1"),
                   check=True, capture_output=True)
    for u in ("bob", "carl"):
        assert "wiki.example.org" in hub_en.read(f"/var/lib/wgctl/portal/u/{u}.html"), u
    assert "wiki.example.org" not in hub_en.read("/var/lib/wgctl/portal/u/anna.html")


# --- per-site roles, groups and grants ---------------------------------------------------------------------------
def test_site_roles_groups_grants(hub_en):
    setup_users(hub_en)
    hub_en.run("site", "set", "nas", "--sso", "on", "--sso-roles", "admin,user", "--sso-groups", "sound-editors,uploaders")
    s = hub_en.state()["sites"]["nas"]
    assert s["sso_roles"] == ["admin", "user"] and s["sso_groups"] == ["sound-editors", "uploaders"]
    hub_en.run("site", "grant", "nas", "anna", "--role", "admin", "--groups", "sound-editors")
    hub_en.run("site", "grant", "nas", "bob", "--role", "user", "--groups", "uploaders,sound-editors")
    hub_en.run("site", "revoke", "nas", "*")
    # checked against the site: roles it accepts, its own groups, existing users
    for args in (["carl", "--role", "viewer"], ["bob", "--role", "user", "--groups", "nope"],
                 ["nobody", "--role", "user"], ["bob", "--role", "profile", "--groups", "uploaders"],
                 ["group:Bad Name", "--role", "user"]):
        assert hub_en.run("site", "grant", "nas", *args, ok=False).returncode != 0, args
    assert hub_en.run("site", "set", "nas", "--sso-groups", "admin", ok=False).returncode != 0, "a role is not a group"
    assert hub_en.run("site", "set", "nas", "--sso-roles", "", ok=False).returncode != 0
    assert hub_en.run("site", "set", "nas", "--sso-roles", "viewer", ok=False).returncode != 0, "grants still use admin/user"
    assert hub_en.run("site", "set", "nas", "--sso-groups", "uploaders", ok=False).returncode != 0, "anna has sound-editors"
    assert hub_en.run("site", "revoke", "nas", "carl", ok=False).returncode != 0
    grants = hub_en.state()["sites"]["nas"]["sso_grants"]
    assert grants == {"anna": {"role": "admin", "groups": ["sound-editors"]},
                      "bob": {"role": "user", "groups": ["sound-editors", "uploaders"]}}
    j = next(x for x in json.loads(hub_en.run("site", "list", "--json").stdout) if x["name"] == "nas")
    assert j["sso_roles"] == ["admin", "user"] and j["sso_grants"] == grants and j["sso_allow"] == ["anna", "bob"]


def test_caddy_headers_per_site(hub_en):
    """Caddy lets in only users with a grant and rewrites Remote-Groups to the role and groups of that site."""
    setup_users(hub_en)
    hub_en.run("site", "set", "nas", "--sso", "on", "--sso-groups", "sound-editors")
    hub_en.run("site", "revoke", "nas", "*")
    hub_en.run("site", "grant", "nas", "anna", "--role", "viewer")
    hub_en.run("site", "grant", "nas", "group:team", "--role", "user", "--groups", "sound-editors")
    hub_en.run("site", "set", "wiki", "--sso", "on", "--sso-roles", "admin,viewer")
    hub_en.run("site", "revoke", "wiki", "*")
    hub_en.run("site", "grant", "wiki", "group:ops", "--role", "profile")
    hub_en.run("site", "grant", "wiki", "anna", "--role", "admin")
    nas = block(hub_en, "nas")
    order = [nas.index(x) for x in ("request_header -Remote-Groups", "forward_auth", "vars wgctl_ag {http.request.header.Remote-Groups}",
                                    "@sso_g_nas_0 expression `{http.vars.wgctl_ag}.matches('(^|,) *(team) *(,|$)')`",
                                    "request_header @sso_g_nas_0 Remote-Groups \"user,sound-editors\"",
                                    "@sso_u_nas_1 expression `{http.request.header.Remote-User} == 'anna'`",
                                    "request_header @sso_u_nas_1 Remote-Groups \"viewer\"",
                                    "@sso_ok_nas vars wgctl_ok yes", "reverse_proxy @sso_ok_nas http://127.0.0.1:8800",
                                    "ssodeny.html")]
    assert order == sorted(order), nas
    wiki = block(hub_en, "wiki")
    # "as in the profile": no rewrite, but only for the roles the site accepts
    assert ("@sso_g_wiki_0 expression `{http.vars.wgctl_ag}.matches('(^|,) *(ops) *(,|$)') && "
            "{http.vars.wgctl_ag}.matches('(^|,) *(admin|viewer) *(,|$)')`") in wiki
    assert "request_header @sso_g_wiki_0" not in wiki and "request_header @sso_u_wiki_1 Remote-Groups \"admin\"" in wiki
    # the portal page follows the same rules: bob (user, in ops) is not let into wiki, it accepts admin and viewer only
    users = {u["name"]: u for u in json.loads(hub_en.run("sso", "user", "list", "--json").stdout)}
    assert "nas" in users["bob"]["sites"] and "wiki" not in users["bob"]["sites"]
    assert "wiki" in users["anna"]["sites"] and "nas" not in users["carl"]["sites"]
    # nobody with a grant: everyone gets the 403 page
    hub_en.run("site", "revoke", "docs", "*", ok=False)
    hub_en.run("site", "set", "docs", "--sso", "on")
    hub_en.run("site", "revoke", "docs", "*")
    docs = block(hub_en, "docs")
    assert "wgctl_ok yes" in docs and "expression" not in docs and "ssodeny.html" in docs
    # removing a user removes their grants
    hub_en.run("sso", "user", "rm", "anna")
    assert "anna" not in hub_en.read("/etc/caddy/wgctl.caddy")


def test_sso_allow_compat(hub_en):
    """--sso-allow (1.x) still works: it becomes grants "as in the profile", and none means everyone who signed in."""
    setup_users(hub_en)
    hub_en.run("site", "set", "nas", "--sso", "on")
    assert hub_en.state()["sites"]["nas"]["sso_grants"] == {"*": {"role": None, "groups": []}}
    hub_en.run("site", "grant", "nas", "anna", "--role", "admin")
    hub_en.run("site", "set", "nas", "--sso-allow", "anna,group:team")
    g = hub_en.state()["sites"]["nas"]["sso_grants"]
    assert g == {"anna": {"role": "admin", "groups": []}, "group:team": {"role": None, "groups": []}}, "a kept grant keeps its role"
    hub_en.run("site", "set", "nas", "--sso-allow", "none")
    assert hub_en.state()["sites"]["nas"]["sso_grants"] == {"*": {"role": None, "groups": []}}


# --- migration from 1.x ---------------------------------------------------------------------------------------------
def test_migration_managed_users(hub_en):
    setup_users(hub_en)
    hub_en.run("add", "pc")
    hub_en.run("site", "set", "nas", "--sso", "on")
    hub_en.run("site", "set", "wiki", "--sso", "on")
    caddy_before = hub_en.read("/etc/caddy/wgctl.caddy")
    before = write_old_state(hub_en, lambda st: (
        st["sites"]["nas"].update(sso_allow=["bob", "group:admin"]),     # a list: users and groups
        st["clients"]["pc"].update(owner="carl"),
        st["sites"]["docs"].update(sso_allow=["carl"])))                   # a list on a site without SSO
    # wiki: SSO with an empty list = everyone who signed in
    hub_en.run("list")                          # any call converts and saves once
    st = hub_en.state()
    assert st["version"] == 4 and st["clients"]["pc"]["owners"] == ["carl"] and "owner" not in st["clients"]["pc"]
    nas, wiki, docs = st["sites"]["nas"], st["sites"]["wiki"], st["sites"]["docs"]
    assert "sso_allow" not in nas and "sso_allow" not in docs
    assert nas["sso_grants"] == {"bob": {"role": "user", "groups": ["ops", "team"]}, "group:admin": {"role": None, "groups": []}}
    assert nas["sso_groups"] == ["ops", "team"]
    assert wiki["sso_grants"] == {"anna": {"role": "admin", "groups": ["team"]}, "bob": {"role": "user", "groups": ["ops", "team"]},
                                  "carl": {"role": "viewer", "groups": []}}
    assert docs["sso_grants"] == {"carl": {"role": "viewer", "groups": []}}
    # a copy of the state from before, kept once
    pre = json.loads(hub_en.read("/etc/wgctl/backup/state.json.before-v4"))
    assert pre["version"] == 3 and pre["sites"]["nas"]["sso_allow"] == before["sites"]["nas"]["sso_allow"]
    # same people get in, with the same Remote-Groups as the portal gave them in 1.x
    hub_en.run("render")
    caddy = block(hub_en, "wiki")
    assert 'request_header @sso_u_wiki_1 Remote-Groups "user,ops,team"' in caddy
    assert 'request_header @sso_u_wiki_0 Remote-Groups "admin,team"' in caddy
    assert "forward_auth" in caddy_before
    users = {u["name"]: u for u in json.loads(hub_en.run("sso", "user", "list", "--json").stdout)}
    assert sorted(users["bob"]["sites"]) == ["nas", "wiki"] and "nas" in users["anna"]["sites"] and "nas" not in users["carl"]["sites"]
    # a second run changes nothing
    hub_en.run("list")
    assert hub_en.state() == st


def test_migration_users_file_by_hand(hub_en):
    """Users kept in users.yml by hand: wgctl does not know them, so "everyone" stays everyone."""
    hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("site", "add", "nas", "http://127.0.0.1:8800")
    hub_en.run("site", "add", "wiki", "http://127.0.0.1:8801")
    hub_en.run("site", "set", "nas", "--sso", "on")
    hub_en.run("site", "set", "wiki", "--sso", "on")
    write_old_state(hub_en, lambda st: st["sites"]["wiki"].update(sso_allow=["oleksandr", "group:team"]))
    hub_en.run("render")
    st = hub_en.state()
    assert st["sites"]["nas"]["sso_grants"] == {"*": {"role": None, "groups": []}}
    assert st["sites"]["wiki"]["sso_grants"] == {"oleksandr": {"role": None, "groups": []}, "group:team": {"role": None, "groups": []}}
    assert "Remote-Groups \"" not in hub_en.read("/etc/caddy/wgctl.caddy"), "the portal's groups reach the backends as before"


def test_migration_without_sso(hub_en):
    hub_en.run("site", "add", "nas", "http://127.0.0.1:8800")
    write_old_state(hub_en, lambda st: None)
    hub_en.run("site", "list")
    st = hub_en.state()
    assert st["version"] == 4 and "sso_grants" not in st["sites"]["nas"]


# --- access apply ------------------------------------------------------------------------------------------------------
def test_access_apply(hub_en):
    setup_users(hub_en)
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub_en.run("add", "phone", "--sites", "nas")
    hub_en.run("tcp", "add", "rdp", "192.168.1.40:3389")
    hub_en.run("site", "set", "nas", "--sso", "on")
    batch = {
        "sites": {"nas": {"sso_roles": ["admin", "user"], "sso_groups": ["editors"],
                          "grant": {"anna": {"role": "admin", "groups": ["editors"]}, "group:team": {"role": "profile"}},
                          "revoke": ["*"]}},
        "keys": {"phone": {"grant": ["wiki"], "deny": ["nas"], "owners": ["anna", "bob"]}},
        "locations": {"home": {"sites": ["docs"]}},
        "services": {"rdp": {"add": ["phone"]}},
    }
    dry = apply_batch(hub_en, batch, "--dry-run")
    assert dry["dry_run"] and dry["changed"] and "nas" not in hub_en.state()["sites"]["nas"].get("sso_groups", [])
    assert hub_en.state()["sites"]["nas"]["sso_grants"] == {"*": {"role": None, "groups": []}}
    out = apply_batch(hub_en, batch)
    assert out["ok"] and out["changed"] and len(out["changes"]) >= 6
    st = hub_en.state()
    assert st["sites"]["nas"]["sso_grants"] == {"anna": {"role": "admin", "groups": ["editors"]},
                                                "group:team": {"role": None, "groups": []}}
    assert st["clients"]["phone"]["sites"] == ["wiki"] and st["clients"]["phone"]["owners"] == ["anna", "bob"]
    assert st["locations"]["home"]["sites"] == ["docs"] and st["services"]["rdp"]["allow"] == ["phone"]
    assert 'request_header @sso_u_nas_1 Remote-Groups "admin,editors"' in block(hub_en, "nas")
    assert "Доступи змінено пакетом" in hub_en.read("/var/log/wgctl.log") or "Access changed in one batch" in hub_en.read("/var/log/wgctl.log")
    # the same batch again changes nothing
    assert apply_batch(hub_en, {"keys": {"phone": {"grant": ["wiki"]}}})["changed"] is False


def test_access_apply_all_or_nothing(hub_en):
    setup_users(hub_en)
    hub_en.run("add", "phone", "--sites", "nas")
    before = hub_en.state()
    caddy = hub_en.read("/etc/caddy/wgctl.caddy")
    bad = [
        {"keys": {"phone": {"grant": ["wiki"]}}, "sites": {"nas": {"grant": {"nobody": {"role": "user"}}}}},
        {"keys": {"phone": {"grant": ["wiki"]}, "ghost": {"grant": ["nas"]}}},
        {"keys": {"phone": {"grant": ["wiki"], "colour": "red"}}},
        {"keys": {"phone": {"sites": "*"}}},                              # "all sites" is for admins only
        {"keys": {"phone": {"grant": "wiki"}}},
        {"keys": {"phone": {"grant": ["../x"]}}},
        {"sites": {"nas": {"sso_roles": ["root"]}}},
        {"sites": {"nas": {"grant": {"anna": {"role": "admin", "groups": ["x"]}}}}},     # not a group of the site
        {"sites": {"nas": {"grant": {"anna": {}}}}},
        {"sites": {"nas": {"grant": {"anna": {"role": "admin", "groups": ["editors"]}}}, "sso_groups": ["editors"]},
         "services": {"nope": {"add": ["phone"]}}},
        {"drop": {}},
        [],
    ]
    for b in bad:
        apply_batch(hub_en, b, ok=False)
        assert hub_en.state() == before, b
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "access", "apply"], input="{not json", env=hub_en.env,
                       capture_output=True, text=True)
    assert r.returncode != 0
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "access", "apply"], input=" " * (300 * 1024), env=hub_en.env,
                       capture_output=True, text=True)
    assert r.returncode != 0
    # Caddy refuses the new config: the old one comes back and the state stays as it was
    fail = hub_en.root / "caddy-fail"
    fail.write_text("#!/bin/sh\necho refused >&2\nexit 1\n")
    fail.chmod(0o755)
    apply_batch(hub_en, {"keys": {"phone": {"grant": ["wiki"]}}}, ok=False, env=dict(hub_en.env, WGCTL_CADDY_BIN=str(fail)))
    assert hub_en.state() == before and hub_en.read("/etc/caddy/wgctl.caddy") == caddy


def test_panel_may_use_new_commands(hub_en):
    setup_users(hub_en)
    env = dict(hub_en.env, SUDO_USER="vpnadmin")
    for args, inp in ((["access", "apply", "--dry-run"], "{}"), (["site", "grant", "nas", "anna", "--role", "admin"], None),
                      (["site", "revoke", "nas", "anna"], None)):
        r = subprocess.run([sys.executable, "-I", str(WGCTL), *args], input=inp, env=env, capture_output=True, text=True)
        assert "not available from the web panel" not in r.stderr, (args, r.stderr)

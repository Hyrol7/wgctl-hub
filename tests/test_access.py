"""The Access page (2.0): key and user matrices, the batch apply (JSON and the no-JS form), the access check."""
import json
import re
import time

from conftest import Client


def logged_in(panel):
    c = Client(panel)
    c.login()
    st, _, t, _ = c.req("GET", "/access")
    return c, c.csrf(t)


def post_json(c, path, obj):
    return c.req("POST", path, headers={"Content-Type": "application/json"}, raw=json.dumps(obj))


def checked(t):
    """The cells that are on in the key matrix, as the no-JS form would send them."""
    return re.findall(r'name="on" value="([^"]+)" checked', t)


def set_state(hub, fn):
    p = hub.root / "etc/wgctl/state.json"
    st = json.loads(p.read_text())
    fn(st)
    p.write_text(json.dumps(st))


def test_key_matrix_shows_rights_and_automatic_cells(panel):
    hub = panel.hub
    hub.run("site", "add", "blog", "http://192.168.1.20")
    hub.run("site", "add", "ext", "https://example.net", "--external")
    hub.run("add", "mac", "--sites", "*", "--admin")
    hub.run("add", "laptop", "--sites", "nas")
    hub.run("add", "pi", "--role", "server")
    hub.run("set", "pi", "--ssh", "on")
    set_state(hub, lambda st: st["sites"]["blog"].update(public=True))
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access")
    assert st == 200 and 'id="m-keys"' in t and 'id="acc-pending"' in t
    on = checked(t)
    assert "key|laptop|s|nas" in on and "key|laptop|s|blog" not in on
    assert "key|mac|s|nas" in on, "all sites: on, a click makes an exception"
    assert re.search(r'<label class="cell all" title="[^"]*All sites', t)
    assert "Public site: open to everyone" in t and "key|laptop|s|blog" not in t, "a public site is automatic"
    assert "key|mac|s|ext" not in t and "An external site is not part of" in t
    assert "A key with the admin role" in t and "key|phone|t|pi-ssh" not in t and "key|laptop|t|pi-ssh" in t
    assert "loc|home|s|nas" in t and "loc|home|t|pi-ssh" in t, "locations get sites and TCP services"
    # search: rows are filtered, the rest stays on the page (hidden) so the form still sends it
    st, _, t, _ = c.req("GET", "/access?q=lapt")
    assert re.search(r'<tr data-q="laptop[^"]*" data-t="laptop">', t) and re.search(r'<tr data-q="mac[^"]*" data-t="mac" hidden>', t)
    st, _, t, _ = c.req("GET", "/access?q=blo")
    assert re.search(r'<th class="col" data-n="nas"[^>]* hidden>', t) and re.search(r'<th class="col" data-n="blog" data-place="[^"]*">', t)


def test_key_matrix_form_without_js(panel):
    """No JS: the matrix is a form; every cell is compared with what was sent, one `access apply`."""
    hub = panel.hub
    hub.run("add", "mac", "--sites", "*", "--admin")
    hub.run("add", "laptop")
    hub.run("site", "add", "wiki", "http://192.168.1.12")
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access?q=lap")
    on = [x for x in checked(t) if x != "key|mac|s|nas"] + ["key|laptop|s|wiki", "loc|home|s|nas"]
    st, loc, _, _ = c.req("POST", "/access/apply", {"csrf": tok, "tab": "keys", "q": "lap", "on": on})
    assert st == 303 and loc == "/access?tab=keys&q=lap"
    s = hub.state()
    assert s["clients"]["mac"]["except"] == ["nas"] and s["clients"]["mac"]["sites"] == "*"
    assert s["clients"]["laptop"]["sites"] == ["wiki"] and s["locations"]["home"]["sites"] == ["nas"]
    assert s["clients"]["phone"]["sites"] == ["nas"], "untouched"
    assert "Applied in one batch" in c.req("GET", "/access")[2]
    assert "Access changed in one batch" in hub.read("/var/log/wgctl.log")
    # nothing changed: nothing runs
    st, _, t, _ = c.req("GET", "/access")
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "keys", "on": checked(t)})
    assert "No changes" in c.req("GET", "/access")[2]


def test_apply_json_batch(panel):
    hub = panel.hub
    hub.run("add", "laptop")
    hub.run("add", "pi", "--role", "server")
    hub.run("set", "pi", "--ssh", "on")
    c, tok = logged_in(panel)
    batch = {"keys": {"laptop": {"grant": ["nas"]}, "phone": {"deny": ["nas"]}}, "services": {"pi-ssh": {"add": ["laptop"]}}}
    st, _, t, r = post_json(c, "/access/apply", {"csrf": tok, "batch": batch})
    assert st == 200 and r.getheader("Content-Type").startswith("application/json")
    j = json.loads(t)
    assert j["ok"] and len(j["changes"]) == 3
    s = hub.state()
    assert s["clients"]["laptop"]["sites"] == ["nas"] and s["clients"]["phone"]["sites"] == []
    assert s["services"]["pi-ssh"]["allow"] == ["laptop"]
    # a wrong name: wgctl refuses the whole batch, nothing changes
    st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "batch": {"keys": {"laptop": {"deny": ["nas"]}, "nope": {"grant": ["nas"]}}}})
    assert st == 400 and not json.loads(t)["ok"] and hub.state()["clients"]["laptop"]["sites"] == ["nas"]
    # CSRF and origin hold for JSON too
    assert post_json(c, "/access/apply", {"csrf": "x", "batch": batch})[0] == 403
    assert c.req("POST", "/access/apply", headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
                 raw=json.dumps({"csrf": tok, "batch": batch}))[0] == 403
    assert c.req("POST", "/access/apply", headers={"Content-Type": "application/json"}, raw="[1")[0] == 400
    assert post_json(c, "/access/apply", {"csrf": tok, "batch": []})[0] == 400


def sso_hub(panel):
    hub = panel.hub
    for name, role, groups in (("anna", "admin", ""), ("bob", "user", "team")):
        hub.run("sso", "user", "add", name, "--role", role, *(["--groups", groups] if groups else []))
    hub.run("site", "add", "wiki", "http://192.168.1.12")
    hub.run("site", "set", "wiki", "--sso", "on")
    hub.run("site", "set", "wiki", "--sso-groups", "editors")
    hub.run("add", "laptop", "--sites", "wiki")
    hub.run("set", "laptop", "--owners", "bob")
    return hub


def test_user_matrix_roles_groups_and_code(panel):
    hub = sso_hub(panel)
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access?tab=users")
    assert st == 200 and '<div id="p-users">' in t and '<div id="p-keys" hidden>' in t
    assert 'name="r|bob|wiki"' in t and 'name="r|group:team|wiki"' in t and 'name="r|*|wiki"' in t
    assert 'name="g|bob|wiki" value="editors"' in t
    assert "has it through everyone who signed in: user" in t, "a new SSO site starts with * (as in the profile)"
    assert 'data-n="nas"' not in t[t.index('id="m-users"'):], "only sites with SSO"
    # no JS: bob gets user + editors, * goes away
    st, loc, _, _ = c.req("POST", "/access/apply", {"csrf": tok, "tab": "users", "r|bob|wiki": "own", "g|bob|wiki": ["user", "editors"],
                                                    "r|*|wiki": "", "r|anna|wiki": ""})
    assert loc == "/access?tab=users"
    g = hub.state()["sites"]["wiki"]["sso_grants"]
    assert g == {"bob": {"role": "user", "groups": ["editors"]}}
    assert "Remote-Groups" in hub.read("/etc/caddy/wgctl.caddy")
    # the admin role needs a fresh code
    st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "batch": {"sites": {"wiki": {"grant": {"anna": {"role": "admin"}}}}}})
    j = json.loads(t)
    assert st == 400 and j["need_code"] and "anna" not in hub.state()["sites"]["wiki"]["sso_grants"]
    st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "code": panel.code(),
                                                 "batch": {"sites": {"wiki": {"grant": {"anna": {"role": "admin"}}}}}})
    assert st == 200 and hub.state()["sites"]["wiki"]["sso_grants"]["anna"]["role"] == "admin"
    # fresh for a few minutes: "everyone who signed in" goes through now without a new code
    st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "batch": {"sites": {"wiki": {"grant": {"*": {"role": "viewer"}}}}}})
    assert st == 200 and hub.state()["sites"]["wiki"]["sso_grants"]["*"] == {"role": "viewer", "groups": []}


def test_widening_needs_code_without_js(panel):
    hub = sso_hub(panel)
    c, tok = logged_in(panel)
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "users", "r|group:admin|wiki": "profile"})
    assert "group:admin" not in hub.state()["sites"]["wiki"]["sso_grants"]
    assert "a code from the app is needed" in c.req("GET", "/access?tab=users")[2]
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "users", "r|group:admin|wiki": "profile", "code": panel.code()})
    assert hub.state()["sites"]["wiki"]["sso_grants"]["group:admin"] == {"role": None, "groups": []}


def test_check_access(panel):
    hub = sso_hub(panel)
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access?tab=check&u=bob&k=laptop&s=wiki")
    assert st == 200 and '<div id="p-check">' in t and 'class="verdict ok"' in t and "laptop has access to wiki" in t
    assert "The site receives the groups: user, team (through “everyone who signed in”)" in t
    st, _, t, _ = c.req("GET", "/access?tab=check&u=anna&k=laptop&s=wiki")
    assert 'class="verdict ok"' in t and "is not an owner" not in t, "with SSO the role decides, not the key's owner"
    st, _, t, _ = c.req("GET", "/access?tab=check&u=anna&k=laptop&s=nas")
    assert "anna is not an owner of laptop" in t, "a VPN site without SSO: the home page goes by the key's owners"
    st, _, t, _ = c.req("GET", "/access?tab=check&u=bob&k=&s=wiki")
    assert 'class="verdict no"' in t and "the device has no key" in t
    st, _, t, _ = c.req("GET", "/access?tab=check&u=bob&k=phone&s=wiki")
    assert "phone has no access to wiki" in t
    hub.run("site", "grant", "wiki", "anna", "--role", "admin")
    hub.run("site", "revoke", "wiki", "*")
    time.sleep(3.2)                                     # the panel caches wgctl reads for 3 s
    st, _, t, _ = c.req("GET", "/access?tab=check&u=bob&k=laptop&s=wiki")
    assert 'class="verdict no"' in t and "No grant on wiki" in t
    st, _, t, _ = c.req("GET", "/access?tab=check&u=&k=phone&s=nas")
    assert 'class="verdict ok"' in t and "Site without SSO" in t
    st, _, t, _ = c.req("GET", "/access?tab=check&u=x%22&k=%3Cb%3E&s=nope")
    assert st == 200 and "Choose a site" in t


def test_site_page_sso_settings_and_who(panel):
    hub = sso_hub(panel)
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/s/wiki")
    assert "Who has access" in t and 'href="/c/laptop"' in t and "Everyone who signed in" in t
    assert 'name="act" value="sso_cfg"' in t and 'href="/access?q=wiki"' in t
    assert 'name="who"' not in t, "key toggles moved to the Access page"
    c.req("POST", "/s/wiki", {"csrf": tok, "act": "sso_cfg", "role": ["user", "viewer"], "groups": "editors, Uploaders", "default": "profile"})
    s = hub.state()["sites"]["wiki"]
    assert s["sso_roles"] == ["user", "viewer"] and s["sso_groups"] == ["editors", "uploaders"]
    # admin for everyone who signed in needs a code
    c.req("POST", "/s/wiki", {"csrf": tok, "act": "sso_cfg", "role": ["admin", "user", "viewer"], "groups": "editors", "default": "admin"})
    assert hub.state()["sites"]["wiki"]["sso_roles"] == ["user", "viewer"]
    c.req("POST", "/s/wiki", {"csrf": tok, "act": "sso_cfg", "role": ["admin", "user", "viewer"], "groups": "editors",
                              "default": "admin", "code": panel.code()})
    s = hub.state()["sites"]["wiki"]
    assert s["sso_roles"] == ["admin", "user", "viewer"] and s["sso_grants"]["*"]["role"] == "admin"
    c.req("POST", "/s/wiki", {"csrf": tok, "act": "sso_cfg", "role": ["admin", "user", "viewer"], "groups": "editors", "default": ""})
    assert "*" not in hub.state()["sites"]["wiki"]["sso_grants"]


def test_old_rights_blocks_link_to_access(panel):
    sso_hub(panel)
    c, tok = logged_in(panel)
    st, loc, _, _ = c.req("GET", "/c/phone/access")
    assert st == 303 and loc == "/access?tab=keys&q=phone"
    st, _, t, _ = c.req("GET", "/c/phone")
    assert 'href="/access?tab=keys&amp;q=phone"' in t and 'value="sites"' not in t
    st, _, t, _ = c.req("GET", "/users/bob")
    assert 'href="/access?tab=users&amp;q=bob"' in t and 'value="sites"' not in t
    assert '<span class=pill>user</span><span class=pill>team</span>' in t and "everyone who signed in" in t, "the groups the site receives"


def app_hub(panel):
    hub = sso_hub(panel)
    hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub.run("sso", "oidc", "on")
    hub.run("sso", "oidc", "client", "add", "viewer", "--name", "Viewer", "--redirect", "https://wiki.example.org/cb", "--allow", "anna")
    hub.run("sso", "oidc", "client", "add", "cloud", "--redirect", "https://cloud.example.net/cb")
    return hub


def apps(hub):
    return hub.state()["sso"]["oidc"]["clients"]


def test_applications_in_the_matrix(panel):
    hub = app_hub(panel)
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access")
    assert "user|anna|a|viewer" in checked(t) and "user|*|a|cloud" in checked(t) and "user|bob|a|viewer" not in checked(t)
    assert "The site opens, but the application refuses: bob." in t
    st, _, t, _ = c.req("GET", "/access?tab=check&u=bob&k=laptop&s=wiki")
    assert 'class="verdict no"' in t and "access_denied" in t
    # everyone -> bob only; the last one cannot be taken away
    st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "batch": {"apps": {"cloud": {"add": ["bob"], "rm": ["*"]}}}})
    assert st == 200 and apps(hub)["cloud"]["allow"] == ["bob"] and "user:bob" in hub.read("/etc/authelia/oidc.yml")
    st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "batch": {"apps": {"cloud": {"rm": ["bob"]}}}})
    assert st == 400 and apps(hub)["cloud"]["allow"] == ["bob"]
    # open to everyone: a code
    for ch in ({"add": ["*"]}, {"allow": ["*"]}):
        st, _, t, _ = post_json(c, "/access/apply", {"csrf": tok, "batch": {"apps": {"cloud": ch}}})
        assert st == 400 and json.loads(t)["need_code"]
    # no JS
    st, _, t, _ = c.req("GET", "/access")
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "matrix", "on": checked(t) + ["user|bob|a|viewer"]})
    assert apps(hub)["viewer"]["allow"] == ["anna", "bob"] and hub.state()["clients"]["laptop"]["sites"] == ["wiki"]


def test_application_linked_to_a_site(panel):
    hub = app_hub(panel)
    c, tok = logged_in(panel)
    st, loc, _, _ = c.req("POST", "/apps/viewer", {"csrf": tok, "act": "link", "site": "wiki"})
    assert loc == "/access" and apps(hub)["viewer"]["site"] == "wiki"
    st, _, t, _ = c.req("GET", "/access")
    assert "|a|viewer" not in t and "+ Viewer" in t, "one column for the site and its application"
    yml = lambda: hub.read("/etc/authelia/oidc.yml").split("wgctl_viewer:")[1].split("clients:")[0]
    assert 'default_policy: "one_factor"' in yml(), "wiki lets in everyone who signed in"
    post_json(c, "/access/apply", {"csrf": tok, "batch": {"sites": {"wiki": {"grant": {"bob": {"role": "user"}}, "revoke": ["*"]}}}})
    assert 'default_policy: "deny"' in yml() and "user:bob" in yml() and "user:anna" not in yml()
    # the page saves without touching the shared list; unlinking keeps the people
    c.req("POST", "/apps/viewer", {"csrf": tok, "act": "save", "name": "Viewer", "site": "wiki", "redirects": "https://wiki.example.org/cb"})
    assert apps(hub)["viewer"]["site"] == "wiki"
    c.req("POST", "/apps/viewer", {"csrf": tok, "act": "save", "name": "Viewer", "site": "", "redirects": "https://wiki.example.org/cb"})
    assert "site" not in apps(hub)["viewer"] and apps(hub)["viewer"]["allow"] == ["bob"]


def test_own_groups_only(panel):
    """A grant may give just the site's own groups, or several groups; the batch and the CLI take the same list."""
    hub = sso_hub(panel)
    c, tok = logged_in(panel)
    grants = lambda: hub.state()["sites"]["wiki"]["sso_grants"]
    post = lambda g: post_json(c, "/access/apply", {"csrf": tok, "batch": {"sites": {"wiki": {"grant": g}}}})
    assert post({"bob": {"groups": ["editors"]}})[0] == 200 and grants()["bob"] == {"role": "", "groups": ["editors"]}
    caddy = hub.read("/etc/caddy/wgctl.caddy")
    assert 'Remote-Groups "editors"' in caddy, "the profile's groups never reach the site with this grant"
    st, _, t, _ = c.req("GET", "/access?tab=users")
    assert re.search(r'data-l="[^"]*bob[^"]* → wiki">editors</button>', t, re.I)
    assert post({"bob": {"groups": ["editors", "viewer", "user"]}})[0] == 200
    assert grants()["bob"] == {"role": "user", "groups": ["viewer", "editors"]} and 'Remote-Groups "user,viewer,editors"' in hub.read("/etc/caddy/wgctl.caddy")
    before = grants()
    # nothing chosen, an unknown group, a profile with groups, another spelling of admin: refused, nothing changes
    for g in ({"groups": []}, {}, {"groups": ["nope"]}, {"role": "profile", "groups": ["editors"]}, {"groups": ["Admin"]}, {"role": "", "groups": []},
              {"role": 5, "groups": ["editors"]}, {"groups": "admin"}, {"groups": [["admin"]]}, {"role": "root"}):
        assert post({"bob": g})[0] == 400 and grants() == before, g
    # admin among the groups asks for a code like the role did
    st, _, t, _ = post({"bob": {"groups": ["editors", "admin"]}})
    assert st == 400 and json.loads(t)["need_code"] and grants() == before


def test_groups_from_the_command_line(panel):
    hub = sso_hub(panel)
    hub.run("site", "grant", "wiki", "bob", "--groups", "editors")
    assert hub.state()["sites"]["wiki"]["sso_grants"]["bob"] == {"role": "", "groups": ["editors"]}
    hub.run("site", "grant", "wiki", "bob", "--groups", "viewer,editors")
    assert hub.state()["sites"]["wiki"]["sso_grants"]["bob"] == {"role": "viewer", "groups": ["editors"]}
    hub.run("site", "grant", "wiki", "bob", "--role", "user", "--groups", "editors")
    assert hub.state()["sites"]["wiki"]["sso_grants"]["bob"] == {"role": "user", "groups": ["editors"]}


def test_locations_in_the_check(panel):
    sso_hub(panel)
    c, _ = logged_in(panel)
    st, _, t, _ = c.req("GET", "/access?tab=check&u=bob&k=l:home&s=wiki")
    assert st == 200 and 'class="verdict no"' in t and "Through the tunnel of the location" in t and "has no access to wiki" in t

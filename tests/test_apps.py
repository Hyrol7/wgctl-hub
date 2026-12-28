"""Applications (OIDC): their address, who sees them on the home page and on the user's page, their page in the panel."""
import json

import pytest

from test_panel import logged_in
from test_portal import page, setup


def view(hub, cid):
    return next(c for c in json.loads(hub.run("sso", "oidc", "--json").stdout)["clients"] if c["id"] == cid)


def add(hub, cid, *extra, back="https://git.example.net/cb"):
    hub.run("sso", "oidc", "client", "add", cid, "--name", cid.title(), "--redirect", back, *extra)


@pytest.fixture
def apps(hub_en):
    setup(hub_en)
    if "auth" not in hub_en.state()["sites"]:
        hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("sso", "oidc", "on")
    return hub_en


def test_address_of_an_application(apps):
    add(apps, "gitea")
    assert view(apps, "gitea")["url"] == "https://git.example.net/", "from the redirect address"
    apps.run("sso", "oidc", "client", "add", "cf", "--cloudflare", "myteam")
    add(apps, "dev", back="http://localhost:3000/cb")
    assert view(apps, "cf")["url"] == view(apps, "dev")["url"] == ""
    apps.run("sso", "oidc", "client", "set", "gitea", "--url", "https://git.example.net/explore")
    assert view(apps, "gitea")["url"] == "https://git.example.net/explore"
    for bad in ("javascript:alert(1)", "http://git.example.net/", "https://a b/", "https://x.example/\"onclick=1", "https://u:p@x.example/", "//x.example", "https://x.example/#a", "https://"):
        assert apps.run("sso", "oidc", "client", "set", "gitea", "--url", bad, ok=False).returncode, bad
    apps.run("sso", "oidc", "client", "set", "gitea", "--url", "none")
    assert view(apps, "gitea")["url"] == "" and "git.example.net" not in page(apps, "taras")
    apps.run("sso", "oidc", "client", "set", "gitea", "--url", "auto")
    assert "https://git.example.net/" in page(apps, "taras")


def test_only_those_who_may_sign_in_see_it(apps):
    add(apps, "gitea", "--allow", "taras")
    add(apps, "admins", "--allow", "group:admin", back="https://adm.example.net/cb")
    seen = lambda who, host: f'href="https://{host}/"' in page(apps, who)
    assert seen("taras", "git.example.net") and not seen("olena", "git.example.net")
    roles = {n: u["role"] for n, u in apps.state()["sso"]["users"].items()}
    for n, r in roles.items():
        assert seen(n, "adm.example.net") == (r == "admin"), n
    assert view(apps, "gitea")["who"] == ["taras"]
    apps.run("sso", "user", "set", "taras", "--disabled", "on")
    assert view(apps, "gitea")["who"] == []
    apps.run("sso", "oidc", "off")
    assert not seen("olena", "adm.example.net")


def test_linked_application_follows_its_site(apps):
    apps.run("site", "grant", "cams", "olena", "--role", "viewer")
    add(apps, "viewer", "--site", "cams")
    assert "olena" in view(apps, "viewer")["who"] and "taras" not in view(apps, "viewer")["who"]
    assert apps.run("site", "set", "cams", "--sso", "off", ok=False).returncode, "its site still controls access"
    apps.run("site", "revoke", "cams", "olena")
    assert "olena" not in view(apps, "viewer")["who"]


def test_name_cannot_break_the_page(apps):
    apps.run("sso", "oidc", "client", "add", "x", "--name", "<b>x</b>", "--redirect", "https://git.example.net/cb", "--url", "https://git.example.net/?a=1&b=2")
    html = page(apps, "taras")
    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>x</b>" not in html and "?a=1&amp;b=2" in html


def test_pages_of_the_panel(panel):
    c, tok = logged_in(panel)
    st, _, t, _ = c.req("GET", "/apps")
    assert st == 200 and "Disabled" in t
    panel.hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    panel.hub.run("sso", "user", "add", "anna", "--password-stdin", input="long-enough-password\n")
    panel.hub.run("sso", "oidc", "on")
    st, _, t, _ = c.req("POST", "/apps", {"csrf": tok, "act": "add", "id": "gitea", "name": "Git & Co", "kind": "secret", "redirects": "https://git.example.net/cb", "url": "javascript:x"})
    assert st == 200 and "Address of the application: https" in t and "Git &amp; Co" in t and "https://git.example.net/cb" in t, "what was typed stays"
    c.req("POST", "/apps", {"csrf": tok, "act": "add", "id": "gitea", "name": "Git & Co", "kind": "secret", "redirects": "https://git.example.net/cb"})
    st, _, t, _ = c.req("GET", "/apps")
    assert "Git &amp; Co" in t and 'href="https://git.example.net/"' in t and "all users" in t
    st, _, t, _ = c.req("GET", "/users/anna")
    assert 'href="/apps/gitea"' in t
    save = {"csrf": tok, "act": "save", "name": "Git", "redirects": "https://git.example.net/cb", "allow": "anna"}
    c.req("POST", "/apps/gitea", {**save, "url": "", "hide": "1"})
    assert view(panel.hub, "gitea")["url"] == "" and view(panel.hub, "gitea")["who"] == ["anna"]
    c.req("POST", "/apps/gitea", {**save, "url": ""})
    assert view(panel.hub, "gitea")["url"] == "https://git.example.net/"
    st, _, t, _ = c.req("GET", "/apps/gitea")
    assert st == 200 and "https://auth.example.org/api/oidc/token" in t and 'id="secret"' in t and "/users/anna" in t
    assert c.req("GET", "/settings?part=sso")[0] == 200

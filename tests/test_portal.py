"""The personal home page (portal) on the 2.0 access model: per-site grants, several owners of a key."""
import re
import subprocess
import sys
from datetime import datetime

from conftest import WGCTL


def wgctl_cf(hub, *args):
    """Commands that talk to Cloudflare, with its fake."""
    r = subprocess.run([sys.executable, "-I", str(WGCTL), *args], env=dict(hub.env, WGCTL_CF_FAKE="1"),
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def page(hub, user):
    return hub.read(f"/var/lib/wgctl/portal/u/{user}.html")


def cards(hub, user):
    """site -> the card's HTML, in the order shown."""
    return {m.group(1): m.group(0) for m in re.finditer(r'<a class="card[^"]*" href="https://([a-z0-9-]+)\.example\.org">.*?</a>',
                                                         page(hub, user))}


def setup(hub):
    for u, extra in (("olena", ["--role", "admin"]), ("taras", []), ("ira", ["--role", "viewer", "--groups", "team"])):
        hub.run("sso", "user", "add", u, "--password-stdin", *extra, input="correct horse battery\n")
    hub.run("location", "add", "home", "--title", "Home", "--networks", "192.168.1.0/24")
    hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    for n, url in (("nas", "http://192.168.1.10:5000"), ("wiki", "http://127.0.0.1:8800"), ("grafana", "http://127.0.0.1:8801"),
                   ("blog", "http://127.0.0.1:8802"), ("hook", "http://127.0.0.1:8803"), ("cams", "http://127.0.0.1:8804")):
        hub.run("site", "add", n, url)
    hub.run("site", "set", "wiki", "--sso", "on", "--sso-groups", "editors")
    hub.run("site", "revoke", "wiki", "*")
    hub.run("site", "grant", "wiki", "olena", "--role", "admin", "--groups", "editors")
    hub.run("site", "grant", "wiki", "group:team", "--role", "user")
    hub.run("site", "set", "grafana", "--sso", "on", "--sso-roles", "admin,viewer")
    hub.run("site", "revoke", "grafana", "*")
    hub.run("site", "grant", "grafana", "ira", "--role", "viewer")
    hub.run("site", "set", "cams", "--sso", "on")
    hub.run("site", "revoke", "cams", "*")
    hub.run("site", "grant", "cams", "olena", "--role", "admin")
    hub.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    wgctl_cf(hub, "site", "set", "blog", "--public", "on")
    wgctl_cf(hub, "site", "set", "hook", "--public", "on")
    hub.run("site", "set", "hook", "--home", "off")
    # one key, two owners; taras owns nothing that opens cams
    hub.run("add", "family-tablet", "--sites", "nas,cams")
    hub.run("set", "family-tablet", "--owners", "taras,ira")
    hub.run("add", "olena-mac", "--sites", "*", "--admin")
    hub.run("set", "olena-mac", "--owners", "olena")
    wgctl_cf(hub, "sso", "portal", "on")


def test_portal_follows_grants_and_key_owners(hub_en):
    setup(hub_en)
    o, t, i = cards(hub_en, "olena"), cards(hub_en, "taras"), cards(hub_en, "ira")
    # olena: her grants (wiki as admin + editors, cams), every VPN site through her admin key, the public blog
    assert list(o) == ["blog", "cams", "nas", "wiki"]
    assert '<span class="badge role">admin</span><span class="badge">editors</span>' in o["wiki"]
    assert "grafana" not in o, "a key that opens the network is not a grant on an SSO site"
    # taras: no role on any SSO site, so only what his shared key opens without SSO, and the public blog;
    # cams is behind SSO and he has no grant there even though the key reaches it
    assert list(t) == ["blog", "nas"]
    # ira: a grant through her group (wiki as user), her own grant (grafana as viewer) without any key to it,
    # nas through the key she shares with taras
    assert list(i) == ["blog", "grafana", "nas", "wiki"]
    assert '<span class="badge role">user</span>' in i["wiki"] and '<span class="badge role">viewer</span>' in i["grafana"]
    assert 'class="card v"' in i["grafana"] and "через VPN" not in i["grafana"]      # English hub
    assert 'class="card" href="https://blog.example.org"' in i["blog"] and "role" not in i["blog"]
    # technical sites and the sign-in portal itself never show
    for p in (o, t, i):
        assert "hook" not in p and "auth" not in p


def test_portal_updates_when_access_changes(hub_en):
    setup(hub_en)
    hub_en.run("site", "grant", "cams", "taras", "--role", "viewer")
    assert "cams" in cards(hub_en, "taras")
    hub_en.run("set", "family-tablet", "--owner-rm", "taras")
    assert list(cards(hub_en, "taras")) == ["blog", "cams"], "nas came only through the key"
    hub_en.run("site", "revoke", "wiki", "group:team")
    assert "wiki" not in cards(hub_en, "ira")
    hub_en.run("site", "grant", "wiki", "*", "--role", "profile")
    assert '<span class="badge role">viewer</span>' in cards(hub_en, "ira")["wiki"], "as in the profile: her own role"


def test_portal_page_is_self_contained_and_escaped(hub_en):
    setup(hub_en)
    hub_en.run("sso", "user", "set", "ira", "--display", "<Ira & co>")
    hub_en.run("site", "set", "nas", "--note", "Files <b>here</b>")
    p = page(hub_en, "ira")
    assert "&lt;Ira &amp; co&gt;" in p and "<Ira" not in p and "Files &lt;b&gt;here&lt;/b&gt;" in p
    assert not re.search(r'<script\b|<link (?!rel="icon" type="image/svg\+xml" href="data:)|src="http|url\(http', p), "no scripts and nothing from other hosts"
    assert 'href="https://auth.example.org/logout?rd=' in p and '<meta name="robots" content="noindex">' in p
    hub_en.run("sso", "user", "add", "nobody", "--password-stdin", input="correct horse battery\n")
    assert list(cards(hub_en, "nobody")) == ["blog"], "a user with nothing still sees the public sites"
    hub_en.run("site", "set", "blog", "--home", "off")
    assert "No site has been opened to you yet." in page(hub_en, "nobody")


def at(hub, day):
    """wgctl sees this day, noon in Kyiv (the hub's time zone)."""
    hub.env["WGCTL_NOW"] = str(int(datetime.fromisoformat(f"{day}T12:00:00+02:00").timestamp()))
    hub.run("monitor")
    return page(hub, "ira")


def test_festive_look_follows_the_date(hub_en):
    hub_en.env["WGCTL_NOW"] = str(int(datetime.fromisoformat("2026-12-23T23:59:00+02:00").timestamp()))
    setup(hub_en)
    plain = page(hub_en, "ira")
    assert "Welcome, ira" in plain and 'class="fl"' not in plain and "@keyframes" not in plain
    for day, hello, count in (("2026-12-24", "Happy holidays, ira!", "8 days to the New Year"),
                              ("2026-12-25", "Merry Christmas, ira!", "7 days to the New Year"),
                              ("2026-12-28", "Happy holidays, ira!", "4 days to the New Year"),
                              ("2026-12-31", "Happy New Year’s Eve, ira!", "New Year is tomorrow"),
                              ("2027-01-01", "Happy New Year, ira!", None), ("2027-01-07", "Happy holidays, ira!", None)):
        p = at(hub_en, day)
        assert f"<h1>{hello}</h1>" in p and 'class="fl"' in p and 'class="vil"' in p, day
        assert (f'<p class="count">{count}</p>' in p) if count else 'class="count"' not in p, day
        assert not re.search(r'<script\b|<link (?!rel="icon" type="image/svg\+xml" href="data:)|src="http|url\(http', p), "still no scripts and nothing from other hosts"
        assert list(cards(hub_en, "ira")) == ["blog", "grafana", "nas", "wiki"]
        assert not set(re.findall(r"var\((--[\w-]+)\)", p)) - set(re.findall(r"(--[\w-]+):", p)), "every CSS variable is defined"
    assert at(hub_en, "2027-01-08") == plain, "gone by itself"


def test_festive_look_can_be_turned_off(hub_en):
    setup(hub_en)
    assert 'class="fl"' in at(hub_en, "2026-12-25")
    hub_en.run("sso", "portal", "--festive", "off")
    assert 'class="fl"' not in page(hub_en, "ira") and 'class="fl"' not in at(hub_en, "2026-12-26")
    hub_en.run("sso", "portal", "--festive", "on")
    assert 'class="fl"' in page(hub_en, "ira")
    assert hub_en.run("sso", "portal", ok=False).returncode != 0


def test_pages_shown_instead_of_a_site(hub_en):
    def stub(name):
        return hub_en.read(f"/var/lib/wgctl/stub/{name}.html")

    names = ("noaccess", "ssodeny", "notfound", "disabled", "unavailable")
    setup(hub_en)
    for n in names:
        p = stub(n)
        assert '<a class="go" href="https://example.org/">Go to example.org</a>' in p, n
        assert '<svg class="art"' in p and "prefers-reduced-motion" in p, n
        assert not re.search(r'<(script|img)\b|<link (?!rel="icon" type="image/svg\+xml" href="data:)|src=|url\((?!/\.wgctl-font/onest-(cyr|lat)\.woff2\))|\{\{', p), "nothing to load but the font"
        for used in re.findall(r"animation:(\w+) ", p):
            assert f"@keyframes {used}{{" in p, (n, used)
    # the check page goes through Caddy templates: only its own placeholder is there
    hub_en.run("config", "--brand", "A <b> & co", ok=False)
    p = stub("device-check")
    assert p.count("{{") == 1 and "{{.RemoteIP}}" in p and 'class="go"' not in p
    hub_en.run("config", "--brand", "Home hub")
    assert "Home hub" in stub("notfound") and 'class="go"' in stub("notfound")
    wgctl_cf(hub_en, "sso", "portal", "off")
    assert all('class="go"' not in stub(n) for n in names), "no main page, no link to it"

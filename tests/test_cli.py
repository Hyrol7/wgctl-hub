"""wgctl command line: setup, keys, sites, locations, TCP services; both languages."""
import json
import os
import re
import subprocess

import pytest


def test_init_writes_config_and_wireguard(hub):
    cfg = hub.read("/etc/wgctl/config.toml")
    assert f'language = "{hub.lang}"' in cfg
    assert 'domain = "example.org"' in cfg
    wg = hub.read("/etc/wireguard/wg0.conf")
    assert "Address = 10.77.0.1/24" in wg and "PrivateKey = " in wg
    assert hub.state()["clients"] == {}
    # init refuses to overwrite
    r = hub.run("init", "--yes", "--domain", "x.org", "--public-ip", "1.2.3.4", ok=False)
    assert r.returncode != 0


def test_messages_follow_language(hub):
    out = hub.run("list").stdout
    if hub.lang == "en":
        assert "No clients" in out and not re.search("[а-яіїє]", out, re.I)
    else:
        assert "Клієнтів немає" in out


def test_add_client_with_site_and_render(hub):
    hub.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub.run("site", "add", "nas", "http://192.168.1.10:5000")
    hub.run("add", "phone", "--sites", "nas")
    st = hub.state()
    assert st["clients"]["phone"]["ip"] == "10.77.0.51", "a client gets the first address of the client range"
    conf = hub.read("/etc/wgctl/clients/phone.conf")
    assert "AllowedIPs = 10.77.0.1/32" in conf, "clients must reach only the hub, not the home network"
    assert "Endpoint = 198.51.100.7:51820" in conf
    caddy = hub.read("/etc/caddy/wgctl.caddy")
    assert "@site_nas host nas.example.org" in caddy
    assert re.search(r"@allow_nas remote_ip 10\.77\.0\.51\b", caddy)
    wg = hub.read("/etc/wireguard/wg0.conf")
    assert "AllowedIPs = 10.77.0.2/32, 192.168.1.0/24" in wg or "192.168.1.0/24" in wg


def test_site_access_is_explicit(hub_en):
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub_en.run("site", "add", "nas", "http://192.168.1.10:5000")
    hub_en.run("add", "tablet")
    caddy = hub_en.read("/etc/caddy/wgctl.caddy")
    assert "10.77.0.51" not in caddy, "a new key gets no sites by default"
    hub_en.run("grant", "tablet", "nas")
    assert "10.77.0.51" in hub_en.read("/etc/caddy/wgctl.caddy")
    hub_en.run("deny", "tablet", "nas")
    assert "10.77.0.51" not in hub_en.read("/etc/caddy/wgctl.caddy")


@pytest.mark.parametrize("name", ["-x", "x-", "_x", "x_", "a" * 32, "ph one", "a.b"])
def test_bad_names_rejected(hub_en, name):
    assert hub_en.run("add", name, ok=False).returncode != 0


def test_uppercase_is_normalised(hub_en):
    hub_en.run("add", "Phone")
    assert "phone" in hub_en.state()["clients"]


@pytest.mark.parametrize("name", ["vpnadmin", "www"])
def test_reserved_site_names(hub_en, name):
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    assert hub_en.run("site", "add", name, "http://192.168.1.10:80", ok=False).returncode != 0


@pytest.mark.parametrize("backend", [
    "http://198.51.100.7:22", "http://10.77.0.1:8090", "http://127.0.0.1:2019",
    "http://169.254.169.254:80", "ftp://192.168.1.10", "http://192.168.1.10:99999",
])
def test_dangerous_backends_rejected(hub_en, backend):
    r = hub_en.run("site", "add", "bad", backend, ok=False)
    assert r.returncode != 0, backend


def test_guest_key_expires(hub_en):
    hub_en.run("add", "guest", "--hours", "2")
    c = hub_en.state()["clients"]["guest"]
    assert c["guest_until"] > 0 and c["status"] == "active"
    r = hub_en.run("add", "guest2", "--hours", "100", ok=False)
    assert r.returncode != 0
    r = hub_en.run("add", "guest3", "--hours", "2", "--admin", ok=False)
    assert r.returncode != 0, "guest keys never get the panel"


def test_revoke_removes_peer(hub_en):
    hub_en.run("add", "old")
    pub = hub_en.state()["clients"]["old"]["pubkey"]
    assert pub in hub_en.read("/etc/wireguard/wg0.conf")
    hub_en.run("revoke", "old", "--yes")
    assert pub not in hub_en.read("/etc/wireguard/wg0.conf")
    assert hub_en.state()["clients"]["old"]["status"] == "revoked"


def test_location_router_config(hub_en):
    out = hub_en.run("location", "add", "office", "--title", "Office", "--networks", "10.20.0.0/24").stdout
    assert "/interface wireguard add" in out
    conf = hub_en.read("/etc/wgctl/clients/location-office.conf")
    assert "AllowedIPs = 10.77.0.1/32" in conf
    r = hub_en.run("location", "add", "bad", "--networks", "10.77.0.0/24", ok=False)
    assert r.returncode != 0, "a location network must not overlap the VPN"


def test_tcp_service_rules(hub_en):
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub_en.run("add", "laptop")
    hub_en.run("tcp", "add", "nas-ssh", "192.168.1.10:22")
    hub_en.run("tcp", "allow", "nas-ssh", "laptop")
    svc = hub_en.state()["services"]["nas-ssh"]
    assert svc["port"] == 2201 and svc["allow"] == ["laptop"]
    r = hub_en.run("tcp", "add", "evil", "198.51.100.7:22", ok=False)
    assert r.returncode != 0


def test_json_list(hub_en):
    hub_en.run("add", "a1")
    rows = json.loads(hub_en.run("list", "--json").stdout)
    assert rows[0]["name"] == "a1"


def test_public_site_log_modes(hub_en):
    hub_en.run("site", "add", "hook", "http://127.0.0.1:8787")
    hub_en.run("site", "add", "other", "http://127.0.0.1:8788")
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    env_fake = dict(hub_en.env, WGCTL_CF_FAKE="1")
    import subprocess
    import sys
    from conftest import WGCTL
    for name in ("hook", "other"):
        subprocess.run([sys.executable, "-I", str(WGCTL), "site", "set", name, "--public", "on"], env=env_fake, check=True,
                       capture_output=True)

    def block(name):
        caddy = hub_en.read("/etc/caddy/wgctl.caddy")
        return caddy.split(f"{name}.example.org {{", 1)[1].split("\n}", 1)[0]

    assert "format json" in block("hook") and "regexp" not in block("hook")
    hub_en.run("site", "set", "hook", "--log", "hide-path")
    assert 'request>uri regexp "^(/[^/?]*)[/?].*$" "$1/[hidden]"' in block("hook")
    assert "format json" in block("other") and "regexp" not in block("other"), "other sites keep the full log"
    hub_en.run("site", "set", "hook", "--log", "off")
    assert "log {" not in block("hook") and "log {" in block("other")
    assert hub_en.run("site", "set", "hook", "--log", "maybe", ok=False).returncode != 0


def test_public_site_log_skip(hub_en):
    import subprocess
    import sys
    from conftest import WGCTL
    hub_en.run("site", "add", "hook", "http://127.0.0.1:8787")
    hub_en.run("site", "add", "other", "http://127.0.0.1:8788")
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    for name in ("hook", "other"):
        subprocess.run([sys.executable, "-I", str(WGCTL), "site", "set", name, "--public", "on"],
                       env=dict(hub_en.env, WGCTL_CF_FAKE="1"), check=True, capture_output=True)

    def block(name):
        return hub_en.read("/etc/caddy/wgctl.caddy").split(f"{name}.example.org {{", 1)[1].split("\n}", 1)[0]

    hub_en.run("site", "set", "hook", "--log-skip", "/s,/health", "--log-skip", "/static/*", "--log", "hide-path")
    assert "@nolog path /s /health /static/*" in block("hook") and "log_skip @nolog" in block("hook")
    assert "regexp" in block("hook"), "hide-path keeps working"
    assert "@nolog" not in block("other")
    for bad in ("s", "/a b", "/x{y}", '/"q"'):
        assert hub_en.run("site", "set", "hook", f"--log-skip={bad}", ok=False).returncode != 0, bad
    hub_en.run("site", "set", "hook", "--log-skip", "none")
    assert "@nolog" not in block("hook")


def test_site_paths(hub_en):
    """--paths: only these paths reach the backend, on the public and the VPN path; the rest gets 404 at the hub."""
    import subprocess
    import sys
    from conftest import WGCTL
    hub_en.run("site", "add", "in-hook", "http://127.0.0.1:8787")
    hub_en.run("site", "add", "other", "http://127.0.0.1:8788")
    hub_en.run("add", "laptop", "--sites", "*", "--admin")
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    subprocess.run([sys.executable, "-I", str(WGCTL), "site", "set", "in-hook", "--public", "on"],
                   env=dict(hub_en.env, WGCTL_CF_FAKE="1"), check=True, capture_output=True)

    def public():
        return hub_en.read("/etc/caddy/wgctl.caddy").split("in-hook.example.org {", 1)[1].split("\n}", 1)[0]

    def vpn():
        wild = hub_en.read("/etc/caddy/wgctl.caddy").split("*.example.org {", 1)[1]
        return wild.split("handle @site_in_hook {", 1)[1].split("\n\t}", 1)[0]

    assert "@paths" not in public() and "@paths" not in vpn(), "without --paths the whole site is forwarded"
    hub_en.run("site", "set", "in-hook", "--paths", "/hook/*", "--paths", "/health")
    pub = public()
    assert "\t@paths_in_hook path /hook/* /health\n\thandle @paths_in_hook {\n\t\treverse_proxy http://127.0.0.1:8787" in pub
    assert "@trav_in_hook path_regexp" in pub and pub.index("@trav_in_hook") < pub.index("handle @paths_in_hook"), "a path with .. or ; is refused first"
    assert pub.index("handle @paths_in_hook") < pub.rindex("rewrite * /notfound.html"), "everything else: 404"
    v = vpn()
    assert "@paths_in_hook path /hook/* /health" in v and "header_up -Cf-Connecting-Ip" in v and "notfound.html" in v
    assert "@paths" not in hub_en.read("/etc/caddy/wgctl.caddy").split("handle @site_other {", 1)[1].split("\n\t}", 1)[0]
    listed = [x for x in json.loads(hub_en.run("site", "list", "--json").stdout) if x["name"] == "in-hook"][0]
    assert listed["paths"] == ["/hook/*", "/health"]
    for bad in ("hook", "/a b", "/x{y}"):
        assert hub_en.run("site", "set", "in-hook", f"--paths={bad}", ok=False).returncode != 0, bad
    hub_en.run("site", "set", "in-hook", "--paths", "none")
    assert "@paths" not in public() and "paths" not in [x for x in json.loads(hub_en.run("site", "list", "--json").stdout) if x["name"] == "in-hook"][0]


def test_vpn_site_log_and_cf_headers(hub_en):
    hub_en.run("site", "add", "vpnhook", "http://127.0.0.1:8791")
    hub_en.run("site", "add", "plain", "http://127.0.0.1:8792")
    hub_en.run("add", "laptop", "--sites", "*", "--admin")
    caddy = hub_en.read("/etc/caddy/wgctl.caddy")
    assert "log_name" not in caddy, "without hide-path sites the config stays as before"
    assert "header_up -Cf-Connecting-Ip" in caddy and "header_up -True-Client-Ip" in caddy
    hub_en.run("site", "set", "vpnhook", "--log", "hide-path", "--log-skip", "/s,/health")
    hub_en.run("site", "set", "plain", "--log", "off")
    caddy = hub_en.read("/etc/caddy/wgctl.caddy")
    wild = caddy.split("*.example.org {", 1)[1]
    assert "\tlog_name wgctl\n" in wild and "log wgctl {" in wild and "log wgctl_hidden {" in wild
    site = wild.split("handle @site_vpnhook {", 1)[1].split("\n\t}", 1)[0]
    assert "log_name wgctl_hidden" in site and "@nolog_vpnhook path /s /health" in site and "log_skip @nolog_vpnhook" in site
    plain = wild.split("handle @site_plain {", 1)[1].split("\n\t}", 1)[0]
    assert "\t\tlog_skip\n" in plain


def test_location_lifecycle(hub_en):
    assert "No locations" in hub_en.run("location", "list").stdout
    hub_en.run("location", "add", "office", "--title", "Office", "--networks", "10.20.0.0/24")
    st = hub_en.state()["locations"]["office"]
    pub, ip = st["pubkey"], st["ip"]
    assert ip == "10.77.0.2"
    mt = hub_en.run("location", "conf", "office", "--format", "mikrotik").stdout
    assert "/interface wireguard add" in mt and "allowed-address=10.77.0.1/32" in mt
    ow = hub_en.run("location", "conf", "office", "--format", "openwrt").stdout
    assert "uci commit network" in ow and "10.77.0.2/24" in ow
    wg = hub_en.run("location", "conf", "office", "--format", "wg").stdout
    assert "AllowedIPs = 10.77.0.1/32" in wg
    assert "AllowedIPs = 10.77.0.2/32, 10.20.0.0/24" in hub_en.read("/etc/wireguard/wg0.conf")
    # a second location may not overlap the first one's networks
    r = hub_en.run("location", "add", "branch", "--networks", "10.20.0.128/25", ok=False)
    assert r.returncode != 0
    hub_en.run("location", "reissue", "office")
    assert hub_en.state()["locations"]["office"]["pubkey"] != pub
    hub_en.run("location", "set", "office", "--networks", "10.20.0.0/24,10.21.0.0/24", "--title", "HQ")
    loc = hub_en.state()["locations"]["office"]
    assert loc["networks"] == ["10.20.0.0/24", "10.21.0.0/24"] and loc["title"] == "HQ"
    hub_en.run("location", "rm", "office", "-y")
    assert "office" not in hub_en.state()["locations"]
    assert "10.20.0.0/24" not in hub_en.read("/etc/wireguard/wg0.conf")


def test_location_names_and_range(hub_en):
    for bad in ("Bad Name", "vpnadmin", "-x"):
        assert hub_en.run("location", "add", bad, "--networks", "10.30.0.0/24", ok=False).returncode != 0
    for i in range(8):
        hub_en.run("location", "add", f"l{i}", "--networks", f"10.{40 + i}.0.0/24")
    r = hub_en.run("location", "add", "l9", "--networks", "10.60.0.0/24", ok=False)
    assert r.returncode != 0, "only locations_from..locations_to addresses are available"


def test_location_adopt(hub_en):
    """A router added by hand to wg0.conf (before wgctl managed locations) is taken over with its keys."""
    import json
    import os
    import subprocess
    import sys
    from conftest import WGCTL
    pub = "HOMEPUBKEYHOMEPUBKEYHOMEPUBKEYHOMEPUBKEY0="
    wg = hub_en.root / "etc/wireguard/wg0.conf"
    wg.write_text(wg.read_text() + f"\n[Peer]\n# home router\nPublicKey = {pub}\nAllowedIPs = 10.77.0.2/32, 192.168.40.0/24\n")
    sp = hub_en.root / "etc/wgctl/state.json"
    st = json.loads(sp.read_text())
    st["locations"] = {"home": {"title": "Home", "pubkey": pub, "ip": "10.77.0.2", "networks": ["192.168.40.0/24"]},
                       "work": {"title": "Work"}}                       # an old placeholder without a router
    sp.write_text(json.dumps(st))
    assert list(hub_en.state()["locations"]) == ["home", "work"]
    assert "work" not in hub_en.run("location", "list").stdout, "placeholders are dropped"
    assert hub_en.run("location", "set", "home", "--networks", "192.168.41.0/24", ok=False).returncode != 0
    assert hub_en.run("location", "adopt", "home", ok=False, input="").returncode != 0, "terminal only"
    master, slave = os.openpty()
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "location", "adopt", "home"], env=hub_en.env,
                       stdin=slave, capture_output=True, text=True, timeout=60)
    os.close(master)
    os.close(slave)
    assert r.returncode == 0, r.stderr
    conf = wg.read_text()
    assert conf.count(pub) == 1 and "AllowedIPs = 10.77.0.2/32, 192.168.40.0/24" in conf
    assert (hub_en.root / "etc/wireguard/wg0.conf.before-adopt").exists()
    hub_en.run("location", "set", "home", "--networks", "192.168.40.0/24,192.168.41.0/24")
    assert "192.168.41.0/24" in wg.read_text()


@pytest.mark.parametrize("net", ["0.0.0.0/0", "127.0.0.0/8", "169.254.0.0/16", "8.8.8.0/24", "10.0.0.0/7"])
def test_location_network_must_be_private_lan(hub_en, net):
    assert hub_en.run("location", "add", "x", "--networks", net, ok=False).returncode != 0


def test_location_network_cannot_take_vps_network(hub_en):
    hub_en.env["WGCTL_HOST_NETS"] = "10.0.0.0/24"
    r = hub_en.run("location", "add", "x", "--networks", "10.0.0.0/16", ok=False)
    assert r.returncode != 0 and "VPS" in r.stderr + r.stdout


def test_all_sites_key_can_lose_one_site(hub_en):
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub_en.run("site", "add", "nas", "http://192.168.1.10:5000")
    hub_en.run("site", "add", "cam", "http://192.168.1.11:80")
    hub_en.run("add", "mac", "--sites", "*", "--admin")
    hub_en.run("deny", "mac", "cam")
    assert hub_en.state()["clients"]["mac"]["except"] == ["cam"]
    sites = {s["name"]: s["access"] for s in json.loads(hub_en.run("site", "list", "--json").stdout)}
    assert sites["cam"] == [] and sites["nas"] == ["mac"]
    hub_en.run("site", "add", "wiki", "http://192.168.1.12:80")          # new sites still come automatically
    sites = {s["name"]: s["access"] for s in json.loads(hub_en.run("site", "list", "--json").stdout)}
    assert sites["wiki"] == ["mac"]
    hub_en.run("set", "mac", "--sites", "*")                              # saving "*" again keeps the exception
    assert hub_en.state()["clients"]["mac"]["except"] == ["cam"]
    assert "except cam" in hub_en.run("show", "mac").stdout.replace(",", "")
    hub_en.run("grant", "mac", "cam")
    assert "except" not in hub_en.state()["clients"]["mac"]


def test_external_site(hub_en):
    """A VPN-only site whose backend is a service in the internet: a server without its own exit reaches an API through the hub."""
    import subprocess
    import sys
    from conftest import WGCTL
    hub_en.run("add", "srv", "--role", "server", "--sites", "none")
    hub_en.run("add", "laptop", "--admin", "--sites", "*")
    hub_en.run("site", "add", "api", "https://API.Example.net/", "--external")
    s = hub_en.state()["sites"]["api"]
    assert s["backend"] == "https://api.example.net" and s["external"] and s["upstream_host"] and not s["insecure"]

    def block():
        return hub_en.read("/etc/caddy/wgctl.caddy").split("@site_api host", 1)[1].split("\n\t}\n", 1)[0]

    assert "@allow_api" not in block(), "a key with all sites does not get an external site"
    assert hub_en.run("grant", "laptop", "api", ok=False).returncode != 0
    hub_en.run("grant", "srv", "api")
    b = block()
    ips = re.search(r"@allow_api remote_ip (.+)", b).group(1).split()
    assert ips == [hub_en.state()["clients"]["srv"]["ip"]]
    assert "reverse_proxy https://api.example.net {" in b and "header_up Host {upstream_hostport}" in b
    for h in ("X-Forwarded-For", "X-Forwarded-Proto", "X-Forwarded-Host", "Cf-Connecting-Ip"):
        assert f"header_up -{h}" in b, h
    assert "tls_insecure_skip_verify" not in b
    listed = {x["name"]: x for x in json.loads(hub_en.run("site", "list", "--json").stdout)}
    assert listed["api"]["access"] == ["srv"]

    # what must never pass
    for bad in ("http://api.example.net", "https://203.0.113.5", "https://localhost", "https://x.example.org",
                "https://api.example.net/v3", "api.example.net", "https://a_b.example.net"):
        assert hub_en.run("site", "add", "bad", bad, "--external", ok=False).returncode != 0, bad
    assert hub_en.run("site", "add", "bad", "https://api.example.net", "--external", "--insecure", ok=False).returncode != 0
    assert hub_en.run("site", "add", "bad", "https://api.example.net", ok=False).returncode != 0, "host names only with --external"
    assert hub_en.run("site", "set", "api", "--insecure", "on", ok=False).returncode != 0
    assert hub_en.run("site", "set", "api", "--upstream-host", "off", ok=False).returncode != 0
    assert hub_en.run("site", "set", "api", "--backend", "http://192.168.1.5", ok=False).returncode != 0
    hub_en.run("site", "set", "api", "--backend", "https://api2.example.net:8443")
    assert hub_en.state()["sites"]["api"]["backend"] == "https://api2.example.net:8443"
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "site", "set", "api", "--public", "on"],
                       env=dict(hub_en.env, WGCTL_CF_FAKE="1"), capture_output=True, text=True)
    assert r.returncode != 0 and "open proxy" in r.stderr
    assert not hub_en.state()["sites"]["api"].get("public")

    # an ordinary site is unchanged: no X-Forwarded-* removal
    hub_en.run("site", "add", "local", "http://127.0.0.1:3000")
    loc = hub_en.read("/etc/caddy/wgctl.caddy").split("@site_local host", 1)[1].split("\n\t}\n", 1)[0]
    assert "X-Forwarded-For" not in loc


def test_site_sso(hub_en):
    """--sso: the site is reached only through forward_auth to the SSO portal on the VPS, on the VPN and the public path;
    identity headers from the visitor are removed before the portal sets them."""
    import subprocess
    import sys
    from conftest import WGCTL
    hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("site", "add", "nas", "http://127.0.0.1:8800")
    hub_en.run("site", "add", "other", "http://127.0.0.1:8801")
    hub_en.run("add", "laptop", "--sites", "*", "--admin")

    def vpn(name):
        wild = hub_en.read("/etc/caddy/wgctl.caddy").split("*.example.org {", 1)[1]
        return wild.split(f"handle @site_{name} {{", 1)[1].split("\n\t}", 1)[0]

    assert "forward_auth" not in hub_en.read("/etc/caddy/wgctl.caddy")
    hub_en.run("site", "set", "nas", "--sso", "on")
    v = vpn("nas")
    assert "\t\t\troute {\n\t\t\t\trequest_header -Remote-User\n" in v
    assert v.index("request_header -Remote-Email") < v.index("forward_auth 127.0.0.1:9091 {") < v.index("reverse_proxy @sso_ok_nas http://127.0.0.1:8800")
    # a site that gets SSO keeps the 1.x default: everyone who signed in, with their own groups
    assert "@sso_a_nas expression `true`" in v and "Remote-Groups \"" not in v
    assert "uri /api/authz/forward-auth" in v and "copy_headers Remote-User Remote-Groups Remote-Email Remote-Name" in v
    assert "forward_auth" not in vpn("other") and "forward_auth" not in vpn("auth")
    assert "[SSO]" in hub_en.run("site", "list").stdout
    assert [x for x in json.loads(hub_en.run("site", "list", "--json").stdout) if x["name"] == "nas"][0]["sso"] is True
    # the portal itself and an external site cannot be behind SSO; the portal address stays on the VPS
    assert hub_en.run("site", "set", "auth", "--sso", "on", ok=False).returncode != 0
    for bad in ("10.0.0.5:9091", "127.0.0.1:22", "127.0.0.1:8090", "example.com:9091", "127.0.0.1"):
        assert hub_en.run("sso", "--backend", bad, ok=False).returncode != 0, bad
    hub_en.run("sso", "--backend", "127.0.0.1:9092")
    assert "forward_auth 127.0.0.1:9092 {" in vpn("nas")
    j = json.loads(hub_en.run("sso", "--json").stdout)
    assert j["backend"] == "127.0.0.1:9092" and j["sites"] == ["nas"] and j["portal"] is False
    # public path, together with --paths: the check sits inside the allowed paths
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    env = dict(hub_en.env, WGCTL_CF_FAKE="1")
    subprocess.run([sys.executable, "-I", str(WGCTL), "site", "set", "nas", "--public", "on", "--paths", "/app/*"],
                   env=env, check=True, capture_output=True)
    pub = hub_en.read("/etc/caddy/wgctl.caddy").split("nas.example.org {", 1)[1].split("\n}", 1)[0]
    assert pub.index("handle @paths_nas {") < pub.index("forward_auth 127.0.0.1:9092") < pub.index("reverse_proxy @sso_ok_nas http://127.0.0.1:8800")
    hub_en.run("site", "set", "nas", "--sso", "off")
    assert "forward_auth" not in hub_en.read("/etc/caddy/wgctl.caddy")


def test_sso_users_allow_and_portal(hub_en):
    """Users managed by wgctl (users.yml), per-site allow lists enforced by Caddy, key owners, personal portal pages."""
    import subprocess
    import sys
    from conftest import WGCTL
    users_yml = "/etc/authelia/users.yml"
    # an existing hand-written file must be imported first, not overwritten
    f = hub_en.root / users_yml.lstrip("/")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("users:\n  oleksandr:\n    displayname: 'Oleksandr'\n"
                 "    password: '$argon2id$v=19$m=65536,t=3,p=4$abc$def'\n    email: o@example.org\n"
                 "    groups: ['admins']\n  mg5:\n    displayname: \"МГ-5\"\n    password: '$argon2id$x'\n"
                 "    groups:\n      - diego\n")
    assert hub_en.run("sso", "user", "add", "x", ok=False).returncode != 0
    hub_en.run("sso", "user", "import")
    users = {u["name"]: u for u in json.loads(hub_en.run("sso", "user", "list", "--json").stdout)}
    assert users["oleksandr"]["role"] == "admin" and users["oleksandr"]["groups"] == []
    assert users["mg5"]["display"] == "МГ-5" and users["mg5"]["role"] == "user" and users["mg5"]["groups"] == ["diego"]
    y = hub_en.read(users_yml)
    assert '"$argon2id$v=19$m=65536,t=3,p=4$abc$def"' in y and 'groups: ["admin"]' in y and 'groups: ["user", "diego"]' in y
    # add with a password from stdin: never in the command line; pbkdf2-sha512 digest
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "sso", "user", "add", "mg2", "--display", "МГ-2",
                        "--groups", "diego", "--password-stdin"], input="correct horse battery\n",
                       env=hub_en.env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert re.search(r'mg2:\n    displayname: "МГ-2"\n    password: "\$pbkdf2-sha512\$310000\$[A-Za-z0-9./]{22}\$[A-Za-z0-9./]{86}"',
                     hub_en.read(users_yml))
    short = subprocess.run([sys.executable, "-I", str(WGCTL), "sso", "user", "set", "mg2", "--password-stdin"],
                           input="short\n", env=hub_en.env, capture_output=True, text=True)
    assert short.returncode != 0
    out = hub_en.run("sso", "user", "add", "guest").stdout
    assert re.search(r"\S{16}\s*$", out), "a random password is shown once"
    for bad in ("Guest", "a b", "../x", "-x"):
        assert hub_en.run("sso", "user", "add", bad, ok=False).returncode != 0, bad
    hub_en.run("sso", "user", "set", "guest", "--disabled", "on", "--role", "viewer")
    assert hub_en.run("sso", "user", "set", "guest", "--groups", "admin", ok=False).returncode != 0, "roles are not groups"
    assert "disabled: true" in hub_en.read(users_yml).split("guest:", 1)[1]
    assert 'groups: ["viewer"]' in hub_en.read(users_yml).split("guest:", 1)[1]

    # allow list: Caddy lets only these users/groups through, the rest get the hub's 403 page
    hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("site", "add", "diego", "http://127.0.0.1:8800")
    hub_en.run("site", "add", "bot", "http://127.0.0.1:8801")
    hub_en.run("site", "set", "diego", "--sso", "on", "--sso-allow", "group:diego,oleksandr")
    hub_en.run("site", "set", "bot", "--sso", "on", "--sso-allow", "group:admin")
    hub_en.run("add", "laptop", "--sites", "*", "--admin")
    caddy = hub_en.read("/etc/caddy/wgctl.caddy")
    d = caddy.split("handle @site_diego {", 1)[1].split("\n\t}", 1)[0]
    assert "@sso_u_diego_1 expression `{http.request.header.Remote-User} == 'oleksandr'`" in d
    assert "@sso_g_diego_0 expression `{http.vars.wgctl_ag}.matches('(^|,) *(diego) *(,|$)')`" in d
    assert "@sso_ok_diego vars wgctl_ok yes" in d and "@sso_a_diego" not in d
    assert "reverse_proxy @sso_ok_diego http://127.0.0.1:8800" in d and "ssodeny.html" in d
    assert "matches('(^|,) *(admin) *(,|$)')" in caddy.split("handle @site_bot {", 1)[1].split("\n\t}", 1)[0]
    assert hub_en.run("site", "set", "bot", "--sso-allow", "nobody", ok=False).returncode != 0
    assert hub_en.run("site", "set", "bot", "--sso-allow", "group:Bad Name", ok=False).returncode != 0

    # key owner and the personal page
    hub_en.run("add", "mg5-pc", "--sites", "diego")
    hub_en.run("set", "mg5-pc", "--owner", "mg5")
    assert json.loads(hub_en.run("show", "mg5-pc", "--json").stdout)["owners"] == ["mg5"]
    assert hub_en.run("set", "mg5-pc", "--owner", "nobody", ok=False).returncode != 0
    hub_en.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    env = dict(hub_en.env, WGCTL_CF_FAKE="1")
    subprocess.run([sys.executable, "-I", str(WGCTL), "site", "add", "blog", "http://127.0.0.1:8802"], env=env, check=True)
    subprocess.run([sys.executable, "-I", str(WGCTL), "site", "set", "blog", "--public", "on"], env=env, check=True)
    subprocess.run([sys.executable, "-I", str(WGCTL), "sso", "portal", "on"], env=env, check=True, capture_output=True)
    caddy = hub_en.read("/etc/caddy/wgctl.caddy")
    apex = caddy.split("\nexample.org {", 1)[1]
    assert "bind 198.51.100.7" in apex and "forward_auth 127.0.0.1:9091" in apex
    assert "rewrite * /u/{http.request.header.Remote-User}.html" in apex and "redir * / 302" in apex
    mg5 = hub_en.read("/var/lib/wgctl/portal/u/mg5.html")
    assert "diego.example.org" in mg5 and "blog.example.org" in mg5 and "bot.example.org" not in mg5
    assert "auth.example.org\"" not in mg5.replace("auth.example.org/logout", "")
    ol = hub_en.read("/var/lib/wgctl/portal/u/oleksandr.html")
    assert "diego.example.org" in ol and "bot.example.org" in ol
    assert 'class="card" href="https://blog.example.org"' in ol and 'class="card v" href="https://diego.example.org"' in ol
    # technical sites (APIs) stay off the home page, the site itself keeps working
    hub_en.run("site", "set", "blog", "--home", "off")
    assert "blog.example.org" not in hub_en.read("/var/lib/wgctl/portal/u/oleksandr.html")
    assert next(x for x in json.loads(hub_en.run("site", "list", "--json").stdout) if x["name"] == "blog")["home"] is False
    hub_en.run("site", "set", "blog", "--home", "on")
    assert "blog.example.org" in hub_en.read("/var/lib/wgctl/portal/u/oleksandr.html")
    assert not (hub_en.root / "var/lib/wgctl/portal/u/guest.html").exists(), "disabled users get no page"
    assert json.loads(hub_en.run("sso", "--json").stdout)["portal"] is True
    # removing a user drops them from allow lists, key owners and pages
    hub_en.run("sso", "user", "rm", "oleksandr")
    assert "oleksandr" not in hub_en.read("/etc/caddy/wgctl.caddy")
    assert not (hub_en.root / "var/lib/wgctl/portal/u/oleksandr.html").exists()
    subprocess.run([sys.executable, "-I", str(WGCTL), "sso", "portal", "off"], env=env, check=True, capture_output=True)
    assert "\nexample.org {" not in hub_en.read("/etc/caddy/wgctl.caddy")


def test_sso_users_file_readable_when_it_appears(hub_en):
    """Authelia reloads users.yml the moment the new file appears in its directory and ignores later attribute
    changes: the file must already carry Authelia's group then, or new users and passwords wait for a restart."""
    import ctypes
    import grp
    import struct
    import threading
    other = [g for g in os.getgroups() if g != os.getegid()] if os.geteuid() else [1]
    if not other:
        pytest.skip("needs a second group to tell the file's group apart")
    gid = other[0]
    cfg = hub_en.root / "etc/wgctl/config.toml"
    cfg.write_text(cfg.read_text() + f'\n[sso]\ngroup = "{grp.getgrgid(gid).gr_name}"\n')
    hub_en.run("sso", "user", "add", "anna")                   # creates the file, wgctl manages the users
    d = hub_en.root / "etc/authelia"
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init()
    assert fd >= 0
    IN_MOVED_TO, IN_CREATE = 0x80, 0x100
    assert libc.inotify_add_watch(fd, str(d).encode(), IN_MOVED_TO | IN_CREATE) >= 0
    seen = []

    def watch():
        buf = os.read(fd, 4096)
        i = 0
        while i < len(buf):
            _, mask, _, ln = struct.unpack_from("iIII", buf, i)
            name = buf[i + 16:i + 16 + ln].rstrip(b"\0").decode()
            if name == "users.yml":
                seen.append(os.stat(d / name).st_gid)     # what Authelia sees when it reloads
                return
            i += 16 + ln
        watch()

    t = threading.Thread(target=watch, daemon=True)
    t.start()
    hub_en.run("sso", "user", "add", "bob", "--password-stdin", input="correct horse battery\n")
    t.join(10)
    os.close(fd)
    assert seen == [gid]
    assert "bob:" in (d / "users.yml").read_text()


def test_sso_oidc_clients(hub_en):
    """OIDC: clients for apps outside the VPN, written to Authelia's second configuration file with
    hashed secrets, per-client policies (admins two_factor, allow lists), Cloudflare Access preset."""
    import re
    hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("sso", "user", "add", "anna", "--role", "admin")
    hub_en.run("sso", "user", "add", "bob", "--groups", "ops")
    assert hub_en.run("sso", "oidc", "client", "add", "x", "--redirect", "https://x.example.net/cb", ok=False).returncode != 0
    hub_en.run("sso", "oidc", "on")
    st = hub_en.state()["sso"]["oidc"]
    assert st["enabled"] and "BEGIN PRIVATE KEY" in st["key"] and len(st["hmac"]) >= 64
    dropin = hub_en.read("/etc/systemd/system/authelia.service.d/wgctl-oidc.conf")
    assert "ExecStart=\n" in dropin and "--config /etc/authelia/configuration.yml --config /etc/authelia/wgctl.yml --config /etc/authelia/oidc.yml" in dropin.replace(str(hub_en.root), "")
    assert hub_en.read("/etc/authelia/oidc.yml").strip().endswith("{}")      # no clients yet: nothing for Authelia
    out = hub_en.run("sso", "oidc", "client", "add", "grafana", "--redirect", "https://grafana.example.net/cb",
                     "--allow", "bob,group:ops").stdout
    secret = re.search(r"Client secret: (\S+)", out).group(1)
    assert "https://auth.example.org/api/oidc/token" in out
    hub_en.run("sso", "oidc", "client", "add", "cf", "--cloudflare", "myteam.cloudflareaccess.com", "--auth-method", "client_secret_post")
    hub_en.run("sso", "oidc", "client", "add", "spa", "--public", "--redirect", "http://localhost:5173/cb")
    for bad in (["--redirect", "http://evil.example.net/cb"], ["--redirect", "https://a.example.net/#x"], ["--redirect", "javascript:alert(1)"]):
        assert hub_en.run("sso", "oidc", "client", "add", "bad", *bad, ok=False).returncode != 0
    y = hub_en.read("/etc/authelia/oidc.yml")
    assert secret not in y and y.count("$pbkdf2-sha512$310000$") == 2
    assert '- "https://myteam.cloudflareaccess.com/cdn-cgi/access/callback"' in y
    assert 'token_endpoint_auth_method: "client_secret_post"' in y and 'token_endpoint_auth_method: "none"' in y
    assert '- ["group:admin", "user:bob"]' in y and 'default_policy: "deny"' in y        # allow list: others refused
    assert 'subject: "group:admin"' in y and 'claims_policy: "wgctl"' in y
    # changing the secret, the allow list; removing a user narrows, never widens
    out = hub_en.run("sso", "oidc", "client", "set", "grafana", "--new-secret").stdout
    assert re.search(r"secret.*: (\S+)", out).group(1) != secret
    hub_en.run("sso", "oidc", "client", "set", "grafana", "--allow", "bob")
    hub_en.run("sso", "user", "rm", "bob")
    assert hub_en.state()["sso"]["oidc"]["clients"]["grafana"]["allow"] == ["group:admin"]
    j = json.loads(hub_en.run("sso", "oidc", "--json").stdout)
    assert j["enabled"] and [c["id"] for c in j["clients"]] == ["cf", "grafana", "spa"] and j["portal_site"] == "auth"
    assert j["endpoints"]["jwks"] == "https://auth.example.org/jwks.json" and not j["portal_public"]
    assert "secret" not in json.dumps(j).replace("client_secret_", "")
    # Authelia itself accepts the file (when its binary is available)
    authelia = os.environ.get("WGCTL_TEST_AUTHELIA")
    if authelia:
        d = hub_en.root / "authelia-check"
        d.mkdir()
        for n in ("session", "storage", "jwt"):
            (d / n).write_text(os.urandom(32).hex())
        (d / "users.yml").write_text(hub_en.read("/etc/authelia/users.yml"))
        (d / "c.yml").write_text(f"""server: {{address: 'tcp://127.0.0.1:1/'}}
authentication_backend: {{file: {{path: '{d}/users.yml'}}}}
access_control: {{default_policy: deny, rules: [{{domain: ['example.org', '*.example.org'], policy: one_factor}}]}}
session: {{cookies: [{{domain: 'example.org', authelia_url: 'https://auth.example.org'}}]}}
storage: {{local: {{path: '{d}/db.sqlite3'}}}}
notifier: {{filesystem: {{filename: '{d}/n.txt'}}}}
""")
        env = dict(os.environ, AUTHELIA_SESSION_SECRET_FILE=str(d / "session"),
                   AUTHELIA_STORAGE_ENCRYPTION_KEY_FILE=str(d / "storage"),
                   AUTHELIA_IDENTITY_VALIDATION_RESET_PASSWORD_JWT_SECRET_FILE=str(d / "jwt"))
        r = subprocess.run([authelia, "validate-config", "--config", str(d / "c.yml"), "--config",
                            str(hub_en.root / "etc/authelia/oidc.yml")], env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
    hub_en.run("sso", "oidc", "client", "rm", "spa")
    hub_en.run("sso", "oidc", "off")
    assert "oidc.yml" not in hub_en.read("/etc/systemd/system/authelia.service.d/wgctl-oidc.conf")
    assert "grafana" in hub_en.state()["sso"]["oidc"]["clients"]


def test_oidc_client_follows_its_site(hub_en):
    h = hub_en
    h.run("location", "add", "home", "--networks", "192.168.1.0/24")
    for name, role in (("anna", "admin"), ("bob", "user"), ("carl", "viewer")):
        h.run("sso", "user", "add", name, "--role", role)
    h.run("site", "add", "auth", "http://127.0.0.1:9091")
    h.run("site", "add", "wiki", "http://192.168.1.12")
    h.run("sso", "oidc", "on")
    h.run("sso", "oidc", "client", "add", "app", "--redirect", "https://wiki.example.org/cb", "--allow", "bob")
    app = lambda: json.loads(h.run("sso", "oidc", "--json").stdout)["clients"][0]
    yml = lambda: h.read("/etc/authelia/oidc.yml").split("wgctl_app:")[1].split("clients:")[0]
    assert h.run("sso", "oidc", "client", "set", "app", "--site", "wiki", ok=False).returncode != 0, "a site without SSO"
    assert app()["suggest"] == ""
    h.run("site", "set", "wiki", "--sso", "on")
    assert app()["suggest"] == "wiki" and app()["allow"] == ["bob"]
    h.run("sso", "oidc", "client", "set", "app", "--site", "wiki")
    assert app()["site"] == "wiki" and app()["everyone"] and 'default_policy: "one_factor"' in yml()
    # rights are given on the site only, and the site stays while the application needs it
    assert h.run("sso", "oidc", "client", "set", "app", "--allow", "carl", ok=False).returncode != 0
    assert h.run("site", "set", "wiki", "--sso", "off", ok=False).returncode != 0
    assert h.run("site", "rm", "wiki", ok=False).returncode != 0 and "wiki" in h.state()["sites"]
    h.run("site", "grant", "wiki", "bob", "--role", "user")
    h.run("site", "revoke", "wiki", "*")
    assert app()["allow"] == ["bob"] and '["group:admin", "user:bob"]' in yml() and "carl" not in yml()
    # "as in the profile" on a site that does not accept every role
    h.run("site", "revoke", "wiki", "bob")
    assert 'policy: "deny"' in yml() and "one_factor" not in yml(), "nobody"
    h.run("site", "grant", "wiki", "carl", "--role", "profile")
    h.run("site", "grant", "wiki", "*", "--role", "profile")
    h.run("site", "set", "wiki", "--sso-roles", "admin,user")
    y = yml()
    assert 'default_policy: "deny"' in y and '["user:carl", "group:viewer"]' in y and '"group:user"' in y
    # a removed user leaves the application too
    h.run("sso", "user", "rm", "carl")
    assert "carl" not in yml()
    h.run("sso", "oidc", "client", "set", "app", "--site", "none")
    assert app()["site"] == "" and app()["allow"] == ["group:admin", "group:user"]
    h.run("site", "rm", "wiki")


AUTHELIA_RULES = """# my own file
access_control:
  default_policy: deny
  rules:
    # admins
    - domain: ['example.org', '*.example.org']
      subject: 'group:admin'
      policy: two_factor
    - domain: ['example.org', '*.example.org']
      policy: one_factor
log: {level: info}
"""


def sso_mfa(hub):
    return {u["name"]: u["mfa"] for u in json.loads(hub.run("sso", "user", "list", "--json").stdout)}


def test_second_factor_per_user(hub_en):
    """Every admin at first; the first choice moves Authelia's rule to the group 2fa and keeps today's admins in it."""
    hub_en.run("sso", "user", "add", "anna", "--role", "admin")
    hub_en.run("sso", "user", "add", "bob")
    hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("sso", "oidc", "on")
    hub_en.run("sso", "oidc", "client", "add", "app", "--redirect", "https://app.example.net/cb")
    assert sso_mfa(hub_en) == {"anna": True, "bob": False}
    conf = hub_en.root / "etc/authelia/configuration.yml"
    before = hub_en.read("/etc/authelia/users.yml")
    assert "2fa" not in before
    assert "configuration.yml" in hub_en.run("sso", "user", "set", "bob", "--2fa", "on", ok=False).stderr
    # rules wgctl does not know are left alone, and nothing else changes either
    for bad in (AUTHELIA_RULES.replace("      subject: 'group:admin'\n", ""), AUTHELIA_RULES.replace("deny", "two_factor"),
                AUTHELIA_RULES.replace("'group:admin'", "['group:admin', 'group:ops']"), "log: {level: info}\n"):
        conf.write_text(bad)
        assert "group:2fa" in hub_en.run("sso", "user", "set", "bob", "--2fa", "on", ok=False).stderr
        assert conf.read_text() == bad and hub_en.read("/etc/authelia/users.yml") == before
        assert "choice_2fa" not in hub_en.state()["sso"]
    conf.write_text(AUTHELIA_RULES)
    hub_en.run("sso", "user", "set", "bob", "--2fa", "on")
    assert conf.read_text() == AUTHELIA_RULES.replace("group:admin", "group:2fa")
    assert sso_mfa(hub_en) == {"anna": True, "bob": True}
    y = hub_en.read("/etc/authelia/users.yml")
    assert 'groups: ["admin", "2fa"]' in y and 'groups: ["user", "2fa"]' in y
    oidc = hub_en.read("/etc/authelia/oidc.yml")
    assert "group:2fa" in oidc and "group:admin" not in oidc
    # later changes touch the users file only; a new admin has the second factor from the start
    hub_en.run("sso", "user", "set", "anna", "--2fa", "off")
    hub_en.run("sso", "user", "add", "carl", "--role", "admin")
    assert sso_mfa(hub_en) == {"anna": False, "bob": True, "carl": True}
    assert 'groups: ["admin"]' in hub_en.read("/etc/authelia/users.yml") and hub_en.read("/etc/authelia/oidc.yml") == oidc
    assert hub_en.run("sso", "user", "set", "carl", "--groups", "2fa", ok=False).returncode != 0


def test_sso_look(hub_en):
    """Theme and logo of Authelia's sign-in page: a second configuration file and a folder with the pictures."""
    import base64
    d = hub_en.root / "etc/authelia"
    dropin = hub_en.root / "etc/systemd/system/authelia.service.d/wgctl-oidc.conf"
    assert hub_en.run("sso", "look", "--theme", "dark", ok=False).returncode != 0      # no Authelia yet
    d.mkdir(parents=True, exist_ok=True)
    (d / "configuration.yml").write_text(AUTHELIA_RULES)
    hub_en.run("sso", "look", "--theme", "dark", "--logo", "hub")
    assert 'theme: "dark"' in (d / "wgctl-look.yml").read_text() and "wgctl-look.yml" in dropin.read_text()
    logo = (d / "wgctl-assets/logo.png").read_bytes()
    assert logo[:4] == b"\x89PNG" and (d / "wgctl-assets/favicon.ico").read_bytes().endswith(logo)
    for bad in ("not base64!", base64.b64encode(b"<svg onload=alert(1)>" * 9).decode(), base64.b64encode(logo[:16] + b"\xff" * 99).decode()):
        assert hub_en.run("sso", "look", "--logo", "-", input=bad, ok=False).returncode != 0
    assert (d / "wgctl-assets/logo.png").read_bytes() == logo
    hub_en.run("sso", "look", "--logo", "none")
    assert not (d / "wgctl-assets/logo.png").exists() and 'theme: "dark"' in (d / "wgctl-look.yml").read_text()
    hub_en.run("sso", "look", "--logo", "-", input=base64.b64encode(logo).decode())
    look = json.loads(hub_en.run("sso", "--json").stdout)["look"]
    assert look == {"theme": "dark", "logo": "own"}
    hub_en.run("sso", "look", "--reset")
    assert not (d / "wgctl-look.yml").exists() and not dropin.exists() and (d / "configuration.yml").read_text() == AUTHELIA_RULES


def test_direct_visit_to_the_sign_in_page(hub_en):
    hub_en.run("site", "add", "auth", "http://127.0.0.1:9091")
    hub_en.run("sso", "user", "add", "anna")
    assert "@bare_auth" not in hub_en.read("/etc/caddy/wgctl.caddy")
    st = hub_en.root / "etc/wgctl/state.json"
    s = json.loads(st.read_text())
    s.setdefault("sso", {})["portal"] = {"enabled": True}
    s["sites"]["auth"]["public"] = True
    st.write_text(json.dumps(s))
    hub_en.run("render")
    c = hub_en.read("/etc/caddy/wgctl.caddy")
    assert "redir @bare_auth https://example.org/ 302" in c and "expression `{http.request.uri.query} == ''`" in c

"""Devices in a location's network, known by a pinned address: rights of their own, the address check, panel access."""
import json
import time

from conftest import Client
from test_ssh import nft_conf, run

IP = "192.168.1.20"


def home(hub):
    hub.run("location", "add", "home", "--title", "Home", "--networks", "192.168.1.0/24")
    hub.run("site", "add", "nas", "http://192.168.1.10:5000")
    hub.run("site", "add", "wiki", "http://192.168.1.10:8080")
    hub.run("location", "set", "home", "--sites", "nas")


def add(hub, *extra, name="laptop", ip=IP):
    return hub.run("location", "device-add", "home", name, "--ip", ip, "--pinned", *extra)


def visit(hub, ip=IP, ts=None):
    """A request from this address in Caddy's log."""
    with open(hub.root / "var/log/caddy/wgctl-access.log", "a") as f:
        f.write(json.dumps({"ts": ts or time.time() + 1, "status": 200,
                            "request": {"remote_ip": ip, "host": "device-check.example.org", "uri": "/"}}) + "\n")


def allow(hub, site):
    text = hub.read("/etc/caddy/wgctl.caddy")
    ln = next((x for x in text.splitlines() if f"@allow_{site} remote_ip" in x), "")
    return ln.split()[2:]


def panel_line(hub):
    return next((x for x in hub.read("/etc/caddy/wgctl.caddy").splitlines() if "@panel_ok" in x and "remote_ip" in x), "").split()[2:]


def test_needs_pinned_and_a_free_address_in_the_network(hub_en):
    home(hub_en)
    r = hub_en.run("location", "device-add", "home", "laptop", "--ip", IP, ok=False)
    assert r.returncode and "pin the address" in r.stderr
    for bad in ("192.168.2.20", "192.168.1.0", "192.168.1.255", "10.77.0.20", "nas", "::1"):
        assert hub_en.run("location", "device-add", "home", "x", "--ip", bad, "--pinned", ok=False).returncode, bad
    assert hub_en.run("location", "device-add", "home", "conf", "--ip", IP, "--pinned", ok=False).returncode
    add(hub_en)
    assert hub_en.run("location", "device-add", "home", "other", "--ip", IP, "--pinned", ok=False).returncode
    r = hub_en.run("location", "set", "home", "--networks", "192.168.5.0/24", ok=False)
    assert r.returncode and "laptop" in r.stderr, "a network with devices in it must not disappear"


def test_sites_of_its_own(hub_en):
    home(hub_en)
    add(hub_en)
    assert allow(hub_en, "nas") == ["10.77.0.2", IP], "starts with the location's sites"
    hub_en.run("location", "device-set", "home", "laptop", "--sites", "wiki")
    assert allow(hub_en, "nas") == ["10.77.0.2"] and allow(hub_en, "wiki") == [IP]
    hub_en.run("access", "apply", input=json.dumps({"locations": {"home/laptop": {"grant": ["nas"], "deny": ["wiki"]}}}))
    assert allow(hub_en, "nas") == ["10.77.0.2", IP] and allow(hub_en, "wiki") == []
    sites = {s["name"]: s for s in json.loads(hub_en.run("site", "list", "--json").stdout)}
    assert sites["nas"]["access"] == ["home", "home/laptop"]
    hub_en.run("site", "rm", "nas")
    assert hub_en.state()["locations"]["home"]["devices"]["laptop"]["sites"] == []
    hub_en.run("location", "device-rm", "home", "laptop")
    assert "device-check" not in hub_en.read("/etc/caddy/wgctl.caddy")


def test_admin_only_after_the_hub_saw_the_address(hub_en):
    home(hub_en)
    hub_en.run("add", "mac", "--admin")
    hub_en.run("panel", "on")
    visit(hub_en, ts=time.time() - 60)                                  # before the device was added: does not count
    add(hub_en)
    dev = ("location", "device-set", "home", "laptop")
    assert hub_en.run(*dev, "--admin", "on", ok=False).returncode
    visit(hub_en, ip="10.77.0.2")                                        # the router's address: NAT is still on
    assert hub_en.run("location", "device-check", "home", "laptop", ok=False).returncode
    visit(hub_en, ip="192.168.1.200")                                    # not a prefix match
    assert hub_en.run("location", "device-check", "home", "laptop", ok=False).returncode
    visit(hub_en)
    hub_en.run("location", "device-check", "home", "laptop")
    assert IP not in panel_line(hub_en)
    hub_en.run(*dev, "--admin", "on")
    assert IP in panel_line(hub_en)
    # a new address: checked again, no panel access until then
    assert hub_en.run(*dev, "--ip", "192.168.1.30", ok=False).returncode
    hub_en.run(*dev, "--ip", "192.168.1.30", "--pinned")
    d = hub_en.state()["locations"]["home"]["devices"]["laptop"]
    assert d["verified"] == 0 and not d["admin"]
    assert not {IP, "192.168.1.30"} & set(panel_line(hub_en))


def test_location_with_panel_lets_its_devices_in(hub_en):
    home(hub_en)
    hub_en.run("add", "mac", "--admin")                                  # .10
    hub_en.run("panel", "on")
    add(hub_en)
    hub_en.run("location", "set", "home", "--panel", "on")
    assert panel_line(hub_en) == ["10.77.0.2", "10.77.0.10", IP]


def test_firewall_opens_https_but_not_ssh(hub_en):
    home(hub_en)
    nft_conf(hub_en)
    run(hub_en, "tcp", "setup", "-y")
    hub_en.run("add", "mac", "--admin")
    run(hub_en, "ssh", "setup", "-y")
    add(hub_en)
    visit(hub_en)
    hub_en.run("location", "device-check", "home", "laptop")
    hub_en.run("location", "device-set", "home", "laptop", "--admin", "on")
    assert f"ip saddr {{ {IP} }} tcp dport 443 accept" in hub_en.read("/etc/nftables.d/wgctl-tcp.nft")
    assert IP not in hub_en.read("/etc/nftables.d/wgctl-ssh.nft"), "a pinned address must not open SSH"
    hub_en.run("location", "device-rm", "home", "laptop")
    assert IP not in hub_en.read("/etc/nftables.d/wgctl-tcp.nft")


def test_router_commands(hub_en):
    home(hub_en)
    add(hub_en)
    out = hub_en.run("location", "device-conf", "home", "laptop").stdout
    assert f"make-static [find address={IP}]" in out
    assert f"src-address={IP} dst-address=10.77.0.1" in out and "action=accept" in out


def test_panel_flow(panel):
    c = Client(panel)
    c.login()
    cs = c.csrf(c.req("GET", "/l/home")[2])
    form = {"csrf": cs, "act": "dev_add", "dev": "laptop", "title": "My laptop", "ip": IP}
    c.req("POST", "/l/home", {**form, "code": panel.code()})
    assert not panel.hub.state()["locations"]["home"].get("devices"), "no confirmation that the address is pinned"
    st, to, _, _ = c.req("POST", "/l/home", {**form, "pinned": "1", "code": panel.code()})
    assert to == "/l/home/laptop"
    page = c.req("GET", to)[2]
    assert "make-static" in page and "device-check.example.org" in page and 'value="admin_on"' not in page
    c.req("POST", to, {"csrf": cs, "act": "admin_on", "code": panel.code()})
    assert not panel.hub.state()["locations"]["home"]["devices"]["laptop"]["admin"]
    visit(panel.hub)
    c.req("POST", to, {"csrf": cs, "act": "check"})
    assert 'value="admin_on"' in c.req("GET", to)[2]
    c.req("POST", to, {"csrf": cs, "act": "admin_on", "code": panel.code()})
    assert panel.hub.state()["locations"]["home"]["devices"]["laptop"]["admin"]
    c.req("POST", to, {"csrf": cs, "act": "sites", "site": "nas"})
    assert "/l/home/laptop" in c.req("GET", "/access")[2] and "My laptop" in c.req("GET", "/s/nas")[2]
    batch = {"locations": {"home/laptop": {"deny": ["nas"]}}}
    r = c.req("POST", "/access/apply", raw=json.dumps({"csrf": cs, "batch": batch}), headers={"Content-Type": "application/json"})
    assert r[0] == 200, r[2]
    assert panel.hub.state()["locations"]["home"]["devices"]["laptop"]["sites"] == []
    assert c.req("GET", "/l/home/nope")[0] == 200
    _, to2, _, _ = c.req("POST", to, {"csrf": cs, "act": "rm", "code": panel.code()})
    assert to2.startswith("/l/home")
    assert not panel.hub.state()["locations"]["home"]["devices"]


def test_rename_a_location_and_its_device(hub_en):
    """Names change, keys, address, rights and the router's config do not."""
    home(hub_en)
    add(hub_en, "--sites", "wiki")
    hub_en.run("location", "device-set", "home", "laptop", "--note", "Desk by the window")
    before, conf = hub_en.state()["locations"]["home"], hub_en.read("/etc/wgctl/clients/location-home.conf")
    hub_en.run("add", "phone")
    hub_en.run("location", "add", "office", "--networks", "10.20.0.0/24")
    for bad in ("office", "phone", "home", "Bad Name"):
        assert hub_en.run("location", "rename", "home", bad, ok=False).returncode, bad
    hub_en.run("location", "rename", "home", "flat")
    st = hub_en.state()["locations"]
    assert "home" not in st and {k: st["flat"][k] for k in ("ip", "pubkey", "networks", "sites", "title")} == \
        {k: before[k] for k in ("ip", "pubkey", "networks", "sites", "title")}
    assert hub_en.read("/etc/wgctl/clients/location-flat.conf") == conf
    assert not (hub_en.root / "etc/wgctl/clients/location-home.conf").exists()
    assert "PrivateKey" in hub_en.run("location", "conf", "flat").stdout
    assert hub_en.run("location", "device-rename", "flat", "laptop", "conf", ok=False).returncode
    hub_en.run("location", "device-rename", "flat", "laptop", "studio-mac")
    d = {l["name"]: l for l in json.loads(hub_en.run("location", "list", "--json").stdout)}["flat"]["devices"]
    assert [(x["name"], x["title"], x["note"], x["ip"], x["sites"]) for x in d] == [("studio-mac", "studio-mac", "Desk by the window", IP, ["wiki"])]
    assert allow(hub_en, "wiki") == [IP]


def test_rename_in_the_panel(panel):
    hub = panel.hub
    hub.run("location", "set", "home", "--networks", "192.168.1.0/24")
    add(hub)
    c = Client(panel)
    c.login()
    tok = c.csrf(c.req("GET", "/l/home")[2])
    form = {"csrf": tok, "act": "save", "title": "Flat", "note": "Ground floor", "networks": "192.168.1.0/24"}
    st, loc, _, _ = c.req("POST", "/l/home", {**form, "name": "flat"})
    assert (st, loc) == (303, "/l/flat")
    page = c.req("GET", "/locations")[2]
    for word in ("Flat", "flat", "Ground floor", "192.168.1.0/24"):
        assert word in page, word
    assert 'href="/l/flat#edit"' not in page, "the list has no rename button"
    st, loc, _, _ = c.req("POST", "/l/flat/laptop", {"csrf": tok, "act": "save", "title": "Studio", "name": "studio", "note": "Desk", "ip": IP})
    assert (st, loc) == (303, "/l/flat/studio")
    assert "Desk" in c.req("GET", "/l/flat/studio")[2]


def test_location_page_groups_and_panel_access(panel):
    hub = panel.hub
    c = Client(panel)
    c.login()

    def opened():
        return bool(hub.state()["locations"]["home"].get("panel"))

    page = c.req("GET", "/l/home")[2]
    tok = c.csrf(page)
    for cid in ("act", "devices", "sites", "panel-on", "edit", "reissue", "remove"):
        assert page.count(f'id="{cid}"') == 1, cid
    assert page.count('class="grp"') == 3
    was = opened()
    if was:
        c.req("POST", "/l/home", {"csrf": tok, "act": "panel_off"})
    c.req("POST", "/l/home", {"csrf": tok, "act": "panel_on", "code": "000000"})
    assert not opened(), "opening the panel to a network needs a code"
    c.req("POST", "/l/home", {"csrf": tok, "act": "panel_on", "code": panel.code()})
    assert opened()
    c.req("POST", "/l/home", {"csrf": tok, "act": "save", "title": "Home", "name": "home", "networks": ""})
    assert opened(), "saving names keeps the access to the panel"
    c.req("POST", "/l/home", {"csrf": tok, "act": "panel_off"})
    assert not opened()
    # a router set up by hand: the page works and offers no forms the hub would refuse
    p = hub.root / "etc/wgctl/state.json"
    st = json.loads(p.read_text())
    st["locations"]["home"].update(managed=False, networks=[])
    p.write_text(json.dumps(st))
    c.req("POST", "/l/home", {"csrf": tok, "act": "sites", "all": "1"})
    st, _, page, _ = c.req("GET", "/l/home")
    assert st == 200 and "location adopt home" in page
    for cid in ("panel-on", "edit", "reissue", "remove", "conf"):
        assert f'id="{cid}"' not in page and f'"#{cid}"' not in page, cid


def test_lists_have_filters_and_search(panel):
    hub = panel.hub
    hub.run("location", "set", "home", "--title", "Home", "--networks", "192.168.1.0/24")
    hub.run("tcp", "add", "nas-ssh", "192.168.1.10:22")
    c = Client(panel)
    c.login()
    for path, name in (("/locations", "Home"), ("/keys", "phone"), ("/sites", "nas"), ("/services", "nas-ssh")):
        page = c.req("GET", path)[2]
        assert page.index('class="hero"') < page.index('class="facts"') < page.index('class="bar"') < page.index(name, page.index('class="bar"')), path
    assert "nas-ssh" not in c.req("GET", "/services?f=rdp")[2].split('class="bar"')[1].split("data-m=")[0]
    found = c.req("GET", "/log?q=NAS-ssh")[2].split('class="table logt"')[1]
    assert "nas-ssh" in found and "phone" not in found.split("</section>")[0]
    assert 'value="&lt;b&gt;"' in c.req("GET", "/log?q=%3Cb%3E")[2]


def test_panel_access_from_the_list_of_devices(panel):
    """The table of a location: no button before the address check, then a way to open the panel and to close it at once."""
    h, c = panel.hub, Client(panel)
    c.login()
    if "home" not in h.state()["locations"]:
        home(h)
    add(h)
    row = lambda: c.req("GET", "/l/home")[2].split('<table class="table dvs">')[1].split("</table>")[0]
    assert "/l/home/laptop#admin" not in row()
    visit(h)
    tok = c.csrf(c.req("GET", "/l/home")[2])
    c.req("POST", "/l/home/laptop", {"csrf": tok, "act": "check"})
    assert "/l/home/laptop#admin" in row() and 'value="admin_off"' not in row()
    c.req("POST", "/l/home/laptop", {"csrf": tok, "act": "admin_on"})
    assert not h.state()["locations"]["home"]["devices"]["laptop"]["admin"], "opening needs a code"
    c.req("POST", "/l/home/laptop", {"csrf": tok, "act": "admin_on", "code": panel.code()})
    assert 'value="admin_off"' in row() and "/l/home/laptop#admin" not in row()
    st, to, _, _ = c.req("POST", "/l/home/laptop", {"csrf": tok, "act": "admin_off", "back": "1"})
    assert (st, to) == (303, "/l/home#devices")
    assert not h.state()["locations"]["home"]["devices"]["laptop"]["admin"]


def test_services_for_a_location_and_its_device(hub_en):
    """A service opens for the address of the router, or for a device once the hub has seen it; the grant follows renames and removals."""
    h = hub_en
    nft_conf(h)
    run(h, "tcp", "setup", "-y")
    home(h)
    h.run("tcp", "add", "nas-ssh", "192.168.1.10:22")
    rule = lambda: next((ln for ln in h.read("/etc/nftables.d/wgctl-tcp.nft").splitlines() if "# nas-ssh" in ln), "")
    places = lambda: h.state()["services"]["nas-ssh"].get("places")
    router = h.state()["locations"]["home"]["ip"]
    h.run("tcp", "allow", "nas-ssh", "home")
    assert router in rule() and places() == ["home"]
    add(h)
    r = h.run("tcp", "allow", "nas-ssh", "home/laptop", ok=False)
    assert r.returncode and "device-check home laptop" in r.stderr
    visit(h)
    h.run("location", "device-check", "home", "laptop")
    h.run("tcp", "allow", "nas-ssh", "home/laptop")
    h.run("tcp", "deny", "nas-ssh", "home")
    assert IP in rule() and router not in rule()
    h.run("location", "device-set", "home", "laptop", "--ip", "192.168.1.78", "--pinned")
    assert not rule(), "a new address is not trusted before the check"
    visit(h, "192.168.1.78", time.time() + 5)
    h.run("location", "device-check", "home", "laptop")
    assert "192.168.1.78" in rule() and IP not in rule()
    h.run("location", "device-rename", "home", "laptop", "pc")
    h.run("location", "rename", "home", "flat")
    assert places() == ["flat/pc"] and "192.168.1.78" in rule()
    for bad in ("nope", "flat/nope"):
        assert h.run("tcp", "allow", "nas-ssh", bad, ok=False).returncode
    batch = {"services": {"nas-ssh": {"add": ["flat"], "rm": ["flat/pc"]}}}
    h.run("access", "apply", input=json.dumps(batch))
    assert places() == ["flat"]
    h.run("tcp", "allow", "nas-ssh", "flat/pc")
    h.run("location", "rm", "flat", "--yes")
    assert places() == [] and not rule()


def test_services_of_a_location_on_the_access_page(panel):
    """Cells of locations and checked devices are for clicking; the page of the service only shows who has it."""
    h, c = panel.hub, Client(panel)
    c.login()
    if "home" not in h.state()["locations"]:
        home(h)
    tok = c.csrf(c.req("GET", "/sites")[2])
    c.req("POST", "/tcp", {"csrf": tok, "act": "add", "name": "box-ssh", "ip": "192.168.1.10", "port": "22"})
    if "box-ssh" not in h.state().get("services", {}):
        h.run("tcp", "add", "box-ssh", "192.168.1.10:22")
    t = c.req("GET", "/access?tab=keys")[2]
    assert 'value="loc|home|t|box-ssh"' in t
    on = [v.split('"')[0] for v in t.split('name="on" value="')[1:] if " checked" in v.split(">")[0]]
    c.req("POST", "/access/apply", {"csrf": tok, "tab": "keys", "on": on + ["loc|home|t|box-ssh"]})
    assert h.state()["services"]["box-ssh"]["places"] == ["home"]
    t = c.req("GET", "/t/box-ssh")[2]
    assert 'href="/l/home"' in t and 'href="/access?q=box-ssh"' in t and 'name="who"' not in t
    assert 'href="/t/box-ssh"' in c.req("GET", "/l/home")[2]

"""Networks: direct access between keys and locations, by rules only (wgctl net)."""
import json
import re

import pytest
from conftest import Client, Panel
from test_ssh import nft_conf, run


def setup(hub):
    nft_conf(hub)
    for k in ("laptop", "phone", "other"):
        hub.run("add", k)
    hub.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub.run("location", "add", "shop", "--networks", "192.168.2.0/24")


def chain(hub):
    hub.run("render")
    return [ln.strip() for ln in hub.read("/etc/nftables.d/wgctl-net.nft").splitlines() if " accept" in ln]


def ip(hub, k):
    return (hub.state()["clients"].get(k) or hub.state()["locations"].get(k))["ip"]


def check(hub, *a):
    return json.loads(hub.run("net", "check", *a, "--json").stdout)


def conf(hub, name):
    return re.search(r"AllowedIPs = (.*)", hub.read(f"/etc/wgctl/clients/{name}.conf")).group(1)


def test_closed_until_a_rule_and_one_way(hub_en):
    setup(hub_en)
    hub_en.run("net", "add", "office", "--members", "laptop,phone,home")
    assert chain(hub_en) == [] and not check(hub_en, "laptop", "phone", "22")["ok"]
    hub_en.run("net", "rule", "office", "laptop", "phone", "--ports", "22")
    [ln] = chain(hub_en)
    assert f"ct original ip saddr {{ {ip(hub_en, 'laptop')}/32 }} ct original ip daddr {{ {ip(hub_en, 'phone')}/32 }}" in ln
    assert ln.startswith('iifname "wg0" oifname "wg0"') and "proto-dst { 22 }" in ln
    assert check(hub_en, "laptop", "phone", "22")["ok"]
    for a in (("phone", "laptop", "22"), ("laptop", "phone", "23"), ("laptop", "phone", "22/udp"), ("laptop", "home", "22"), ("other", "phone", "22")):
        assert not check(hub_en, *a)["ok"], a
    assert "established" not in hub_en.read("/etc/nftables.d/wgctl-net.nft"), "old connections must not outlive the rule"


def test_both_ways_everyone_and_location_device(hub_en):
    setup(hub_en)
    hub_en.run("net", "add", "office", "--members", "laptop,phone,home")
    hub_en.run("location", "device-add", "home", "nas", "--ip", "192.168.1.20", "--pinned")
    hub_en.run("net", "rule", "office", "*", "home/nas", "--ports", "files,ping", "--both")
    assert check(hub_en, "phone", "home/nas", "445")["ok"] and check(hub_en, "phone", "192.168.1.20", "ping")["ok"]
    assert not check(hub_en, "phone", "192.168.1.21", "445")["ok"]
    assert not check(hub_en, "home/nas", "phone", "445")["ok"], "its own address was not seen by the hub yet"
    assert all("saddr { 192.168.1.20" not in ln for ln in chain(hub_en))
    hub_en.run("location", "device-rename", "home", "nas", "disk")
    assert hub_en.state()["networks"]["office"]["rules"][0]["to"] == "home/disk"
    hub_en.run("location", "rename", "home", "flat")
    assert hub_en.state()["networks"]["office"]["rules"][0]["to"] == "flat/disk" and "flat" in hub_en.state()["networks"]["office"]["members"]
    hub_en.run("location", "device-rm", "flat", "disk")
    assert chain(hub_en) == []


def test_access_closes_with_the_key(hub_en):
    setup(hub_en)
    hub_en.run("net", "add", "office", "--members", "laptop,phone")
    hub_en.run("net", "rule", "office", "laptop", "phone", "--ports", "any", "--both")
    assert len(chain(hub_en)) == 2
    hub_en.run("disable", "phone")
    assert chain(hub_en) == []
    hub_en.run("enable", "phone")
    hub_en.run("rename", "phone", "pixel")
    assert check(hub_en, "pixel", "laptop", "80")["ok"]
    hub_en.run("move", "pixel", "--ip", "77")
    assert "10.77.0.77" in chain(hub_en)[0]
    hub_en.run("revoke", "pixel", "--yes")
    assert chain(hub_en) == []
    hub_en.run("add", "pixel")                             # the same name again is another device
    assert hub_en.state()["networks"]["office"] | {"created": 0} == {"title": "office", "members": ["laptop"], "rules": [], "created": 0}


def test_networks_are_apart_until_joined(hub_en):
    setup(hub_en)
    hub_en.run("net", "add", "a", "--members", "laptop")
    hub_en.run("net", "add", "b", "--members", "phone,shop")
    assert hub_en.run("net", "rule", "a", "laptop", "phone", "--ports", "22", ok=False).returncode
    hub_en.run("net", "rule", "a", "*", "shop", "--to-net", "b", "--ports", "rdp")
    assert check(hub_en, "laptop", "shop", "3389")["ok"] and not check(hub_en, "laptop", "phone", "3389")["ok"]
    hub_en.run("net", "rename", "b", "c")
    assert check(hub_en, "laptop", "192.168.2.9", "3389/udp")["to_net"] == "c"
    hub_en.run("net", "set", "c", "--rm", "shop")
    assert chain(hub_en) == [] and hub_en.state()["net_joins"] == []
    hub_en.run("net", "rule", "a", "laptop", "phone", "--to-net", "c", "--ports", "1-100")
    hub_en.run("net", "rm", "c", "-y")
    assert chain(hub_en) == []


def test_configs_get_only_needed_routes(hub_en):
    setup(hub_en)
    before = conf(hub_en, "other")
    hub_en.run("net", "add", "office", "--members", "laptop,phone,home,shop")
    hub_en.run("net", "rule", "office", "laptop", "home", "--ports", "22")
    assert conf(hub_en, "laptop") == "10.77.0.0/24, 192.168.1.0/24"
    assert conf(hub_en, "location-home") == "10.77.0.0/24"
    assert conf(hub_en, "phone") == conf(hub_en, "other") == before == "10.77.0.1/32"
    due = lambda: {m["name"]: m["due"] for m in json.loads(hub_en.run("net", "list", "--json").stdout)["networks"][0]["members"] if m["due"]}
    assert set(due()) == {"laptop", "home"}
    hub_en.run("net", "done", "laptop")
    hub_en.run("location", "reissue", "home")
    assert due() == {} and conf(hub_en, "location-home") == "10.77.0.0/24"
    hub_en.run("net", "rule", "office", "home", "shop", "--ports", "any", "--both")
    assert conf(hub_en, "location-home") == "10.77.0.0/24, 192.168.2.0/24" and set(due()) == {"home", "shop"}
    hub_en.run("net", "rm", "office", "-y")
    assert conf(hub_en, "laptop") == "10.77.0.1/32"


@pytest.mark.parametrize("bad", ["0", "70000", "9-5", "22; drop", "tcp/22/udp", "ftp", "", "{1}"])
def test_ports_are_checked(hub_en, bad):
    setup(hub_en)
    hub_en.run("net", "add", "n", "--members", "laptop,phone")
    assert hub_en.run("net", "rule", "n", "laptop", "phone", f"--ports={bad}", ok=False).returncode == 1
    assert hub_en.state()["networks"]["n"]["rules"] == []


def test_setup_on_an_older_firewall(hub_en):
    setup(hub_en)
    f = hub_en.root / "etc/nftables.conf"
    old = re.sub(r"(?m)^.*wgctl_net.*\n|^include .*wgctl-net.*\n", "", f.read_text())
    f.write_text(old)
    hub_en.run("net", "add", "n", "--members", "laptop,phone")
    hub_en.run("net", "rule", "n", "laptop", "phone", "--ports", "22")
    assert not check(hub_en, "laptop", "phone", "22")["ok"], "nothing works before the setup"
    f.write_text(old.replace("hook forward priority filter; policy drop", "hook forward priority filter; policy accept"))
    assert run(hub_en, "net", "setup", "-y", ok=False).returncode == 1
    f.write_text(old)
    run(hub_en, "net", "setup", "-y")
    text = f.read_text()
    assert re.search(r"hook forward[^\n]*policy drop;\n\s*jump wgctl_net", text) and text.count("wgctl-net.nft") == 1
    assert check(hub_en, "laptop", "phone", "22")["ok"] and chain(hub_en)
    run(hub_en, "net", "setup", "-y")
    assert f.read_text() == text


def test_router_commands(hub_en):
    setup(hub_en)
    hub_en.run("net", "add", "n", "--members", "laptop,home,shop")
    hub_en.run("net", "rule", "n", "home", "shop", "--ports", "any")
    v = json.loads(hub_en.run("net", "conf", "home", "--json").stdout)
    m = v["mikrotik"]
    assert v["allowed"] == "10.77.0.0/24, 192.168.2.0/24" and "allowed-address=10.77.0.0/24,192.168.2.0/24\n" in m
    assert "/ip route add dst-address=192.168.2.0/24 gateway=wg-hub" in m
    assert "src-address=10.77.0.2-10.77.0.254 dst-address=192.168.1.0/24" in m and "src-address=10.77.0.1" not in m.replace("10.77.0.1-", "")
    for fmt, want in (("mikrotik", "allowed-address=10.77.0.0/24,192.168.2.0/24"), ("openwrt", "allowed_ips='192.168.2.0/24'"), ("wg", "AllowedIPs = 10.77.0.0/24, 192.168.2.0/24")):
        assert want in hub_en.run("location", "conf", "home", "--format", fmt).stdout


@pytest.fixture
def web(hub_en):
    setup(hub_en)
    p = Panel(hub_en)
    c = Client(p)
    c.login()
    yield hub_en, c
    p.stop()


def test_panel_pages(web):
    hub, c = web
    post = lambda path, **d: c.req("POST", path, {"csrf": c.csrf(c.req("GET", path)[2]), **d})
    assert c.req("GET", "/nets")[0] == 200
    post("/nets", act="new", name="Office", title="Home <b>", m=["laptop", "home"])
    assert hub.state()["networks"]["office"]["members"] == ["laptop", "home"]
    post("/n/office", act="rule", src="laptop", dst="home", p=["rdp", "ping"], ports="53/udp", both="")
    assert hub.state()["networks"]["office"]["rules"][0]["ports"] == ["icmp", "tcp/3389", "udp/53", "udp/3389"]
    page = c.req("GET", "/n/office?from=laptop&to=home&port=3389")[2]
    assert "Yes, allowed." in page and "Home &lt;b&gt;" in page and "<b></h" not in page and "AllowedIPs = 10.77.0.0/24, 192.168.1.0/24" in page
    assert "No, closed." in c.req("GET", "/n/office?from=home&to=laptop&port=3389")[2]
    post("/n/office", act="turn", id="1", both="1")
    assert "Yes, allowed." in c.req("GET", "/n/office?from=home&to=laptop&port=3389")[2]
    for path in ("/c/laptop", "/l/home", "/nets"):
        assert "/n/office" in c.req("GET", path)[2], path
    post("/nets", act="new", name="two", m="phone")
    post("/nets", act="rule", src="office:laptop", dst="two:*", p="ssh")
    assert hub.state()["net_joins"][0]["to_net"] == "two" and "/n/two" in c.req("GET", "/nets")[2]
    for path in ("/n/office", "/n/two"):
        assert "Rules with other networks" in c.req("GET", path)[2], path
    home = c.req("GET", "/l/home")[2].split(">Home &lt;b&gt;<")[1]             # both ways: one line each
    assert home.count("Can reach") == 1 and home.count("Reached by") == 1
    post("/n/office", act="done", who="laptop")
    post("/n/office", act="leave", m="home")
    assert hub.state()["networks"]["office"]["members"] == ["laptop"]
    post("/n/office", act="save", name="work", title="Work")
    post("/n/work", act="delete")
    assert list(hub.state()["networks"]) == ["two"] and hub.state()["net_joins"] == []


def test_panel_refuses_strange_input(web):
    hub, c = web
    hub.run("net", "add", "n", "--members", "laptop,phone")
    tok, was = c.csrf(c.req("GET", "/n/n")[2]), hub.state()
    for d in ({"act": "rule", "src": "--both", "dst": "phone", "p": "ssh"}, {"act": "rule", "src": "laptop", "dst": "phone"}, {"act": "rule", "src": ["laptop", "phone"], "dst": "phone", "p": "ssh"},
              {"act": "rule", "src": "laptop", "dst": "phone", "ports": "22 }; accept"}, {"act": "rule", "src": "laptop", "dst": "other", "p": "ssh"}, {"act": "turn", "id": "-1"},
              {"act": "rule_rm", "id": "9" * 30}, {"act": "done", "who": "../x"}, {"act": "join", "m": "nobody"}, {"act": "leave", "m": "--yes"}, {"act": "x"}):
        assert c.req("POST", "/n/n", {"csrf": tok, **d})[0] in (302, 303), d
        assert hub.state() == was, d
    assert c.req("POST", "/n/n", {"act": "delete"})[0] == 403
    for q in ("from=laptop&to=phone&port=22%7D", "from=%3Cscript%3E&to=phone&port=22", "from=*&to=phone&port=22", "from=laptop&to=ghost&port=22"):
        code, _, page = c.req("GET", "/n/n?" + q)[:3]
        assert code == 200 and "<script>" not in page.split("<body")[1]
    assert c.req("GET", "/n/ghost")[0] in (200, 404)


def test_setup_is_not_for_the_panel(web):
    from conftest import Agent
    a = Agent(web[0])
    try:
        assert "not allowed" in json.dumps(a.call(["net", "setup", "-y"])).lower() or a.call(["net", "setup", "-y"]).get("rc")
        assert a.call(["net", "list", "--json"])["rc"] == 0
    finally:
        a.stop()


def test_forwarding_stops_when_the_chain_is_gone(hub):
    setup(hub)
    hub.run("net", "add", "n", "--members", "laptop,phone")
    hub.run("net", "rule", "n", "laptop", "phone", "--ports", "22")
    drop = hub.root / "etc/systemd/system/wg-quick@wg0.service.d/wgctl-net.conf"
    conf = hub.root / "etc/nftables.conf"
    assert drop.exists()
    conf.write_text(conf.read_text().replace("jump wgctl_net", ""))      # an older file came back from a backup
    hub.run("render")
    assert not drop.exists()


def test_location_in_two_networks_is_no_passage(hub):
    setup(hub)
    for net, who in (("a", "home,shop"), ("b", "home,laptop")):
        hub.run("net", "add", net, "--members", who)
        hub.run("net", "rule", net, "*", "*", "--ports", "any", "--both")
    yes = lambda a, b: json.loads(hub.run("net", "check", a, b, "22", "--json").stdout)["ok"]
    assert yes("shop", "home") and yes("home", "shop") and yes("laptop", "home") and yes("home", "laptop")
    assert not yes("shop", "laptop") and not yes("laptop", "shop")
    assert "192.168.2.0" not in hub.run("net", "conf", "laptop").stdout


def test_clashing_networks(hub_en):
    hub = hub_en
    setup(hub)
    r = hub.run("location", "add", "flat", "--networks", "192.168.1.128/25", ok=False)
    assert r.returncode and "overlaps with a network of the location home" in r.stderr and "192.168.37.0/24" in r.stderr
    assert "flat" not in hub.state()["locations"]
    get = lambda: json.loads(hub.run("location", "list", "--json").stdout)[0]
    assert get()["conflicts"] == [] and get()["common"] == ["192.168.1.0/24"]
    hub.env["WGCTL_HOST_NETS"] = "192.168.1.0/26"                       # the VPS got such a network later
    assert "VPS" in get()["conflicts"][0] and "Warning, home" in hub.run("location", "list").stderr


def test_mikrotik_in_one_paste(hub):
    setup(hub)
    conf = lambda: hub.run("location", "conf", "home", "--format", "mikrotik").stdout
    rules = lambda: hub.run("location", "rules", "home").stdout
    drop = [x for x in rules().splitlines() if "action=drop" in x]
    assert len(drop) == 4 and all(x.startswith(":if (") for x in drop) and "action=accept" not in rules()
    hub.run("site", "add", "nas", "http://192.168.1.10:5000")
    hub.run("tcp", "add", "rdp", "192.168.1.20:3389")
    hub.run("site", "add", "vps", "http://127.0.0.1:8080")
    acc = [x for x in rules().splitlines() if "action=accept" in x]
    assert len(acc) == 2 and "dst-address=192.168.1.10 protocol=tcp dst-port=5000 " in acc[0] and "dst-address=192.168.1.20 protocol=tcp dst-port=3389 " in acc[1]
    assert "masquerade" not in rules()
    hub.run("location", "set", "home", "--sites", "nas")
    assert "masquerade" in rules()
    hub.run("net", "add", "n", "--members", "laptop,home")
    hub.run("net", "rule", "n", "laptop", "home", "--ports", "any")
    text = conf()
    assert rules() in text and "key=" not in rules()
    # the drops first (every next line goes above them), the peer last: no tunnel without a firewall
    at = [text.index(x) for x in ("action=drop", "action=accept", "wgctl: net", "/interface wireguard peers add")]
    assert at == sorted(at)


def test_empty_list_of_sites_means_none(hub):
    setup(hub)
    hub.run("location", "set", "home", "--sites", "")
    hub.run("set", "laptop", "--sites", "")
    hub.run("location", "device-add", "home", "pc", "--ip", "192.168.1.30", "--pinned")
    hub.run("location", "device-set", "home", "pc", "--sites", "")
    st = hub.state()
    assert st["clients"]["laptop"]["sites"] == st["locations"]["home"]["sites"] == st["locations"]["home"]["devices"]["pc"]["sites"] == []

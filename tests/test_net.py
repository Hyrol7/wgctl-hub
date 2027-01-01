"""Networks: direct access between keys and locations, by rules only (wgctl net)."""
import json
import re

import pytest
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

"""Undo of a deletion: a site or a TCP service comes back with everybody who had access, for ten minutes."""
import json
import re

from conftest import Client


def state(hub):
    return hub.root / "etc/wgctl/state.json"


def grants(hub, name):
    st = hub.state()
    return {(kind, n) for kind in ("clients", "locations") for n, x in st[kind].items()
            if isinstance(x.get("sites"), list) and name in x["sites"]}


def test_site_comes_back_with_its_access(hub_en):
    hub = hub_en
    hub.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub.run("site", "add", "wiki", "http://192.168.1.12", "--note", "the wiki")
    hub.run("add", "tablet", "--sites", "wiki")
    before, had = hub.state()["sites"]["wiki"], grants(hub, "wiki")
    assert ("clients", "tablet") in had
    hub.run("site", "rm", "wiki")
    assert not grants(hub, "wiki")
    hub.run("site", "restore", "wiki")
    after = hub.state()["sites"]["wiki"]
    assert {k: v for k, v in after.items() if k != "health"} == {k: v for k, v in before.items() if k != "health"}
    assert grants(hub, "wiki") == had
    assert not hub.state()["trash"], "one deletion is undone once"
    assert "wiki" in (hub.root / "etc/caddy/wgctl.caddy").read_text()


def test_restore_refuses(hub_en):
    hub = hub_en
    hub.run("location", "add", "home", "--networks", "192.168.1.0/24")
    assert hub.run("site", "restore", "nope", ok=False).returncode != 0
    hub.run("site", "add", "wiki", "http://192.168.1.12")
    hub.run("site", "rm", "wiki")
    hub.run("site", "add", "wiki", "http://192.168.1.13")
    assert hub.run("site", "restore", "wiki", ok=False).returncode != 0, "the name is taken"
    assert hub.state()["sites"]["wiki"]["backend"].endswith("1.13")
    hub.run("site", "rm", "wiki")
    p = state(hub)
    st = json.loads(p.read_text())
    st["trash"][-1]["at"] -= 601
    p.write_text(json.dumps(st))
    assert hub.run("site", "restore", "wiki", ok=False).returncode != 0, "too late"


def test_revoked_key_gets_nothing_back(hub_en):
    hub = hub_en
    hub.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub.run("site", "add", "wiki", "http://192.168.1.12")
    hub.run("add", "tablet", "--sites", "wiki")
    hub.run("site", "rm", "wiki")
    hub.run("revoke", "tablet", input="y\n")
    hub.run("site", "restore", "wiki")
    assert ("clients", "tablet") not in grants(hub, "wiki")


def test_service_comes_back(hub_en):
    hub = hub_en
    hub.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub.run("add", "tablet")
    hub.run("tcp", "add", "nas-ssh", "192.168.1.10:22")
    hub.run("tcp", "allow", "nas-ssh", "tablet")
    before = hub.state()["services"]["nas-ssh"]
    hub.run("tcp", "rm", "nas-ssh")
    hub.run("tcp", "restore", "nas-ssh")
    after = hub.state()["services"]["nas-ssh"]
    assert after["port"] == before["port"] and after["allow"] == before["allow"] == ["tablet"]


def test_undo_button_in_the_panel(panel, hub_en):
    hub_en.run("site", "add", "wiki", "http://192.168.1.12")
    c = Client(panel)
    c.login()
    t = c.req("GET", "/s/wiki")[2]
    st, h, _, _ = c.req("POST", "/s/wiki", {"csrf": c.csrf(t), "act": "delete"})
    assert "wiki" not in hub_en.state()["sites"]
    t = c.req("GET", "/sites")[2]
    form = re.search(r'<form method="post" action="/undo">.*?</form>', t, re.S).group(0)
    f = dict(re.findall(r'name="(\w+)" value="([^"]*)"', form))
    assert (f["kind"], f["name"]) == ("site", "wiki")
    assert c.req("POST", "/undo", {**f, "csrf": "x"})[0] == 403 and "wiki" not in hub_en.state()["sites"]
    c.req("POST", "/undo", {**f, "kind": "key"})
    assert "wiki" not in hub_en.state()["sites"]
    st, h, _, _ = c.req("POST", "/undo", f)
    assert st in (302, 303) and "wiki" in hub_en.state()["sites"]


def test_lists_can_be_sorted_and_searched(panel, hub_en):
    for i in range(7):
        hub_en.run("site", "add", f"app{i}", f"http://192.168.1.{20 + i}")
    c = Client(panel)
    c.login()
    assert "data-find" in c.req("GET", "/sites")[2]
    assert "<table class=\"table locs\" data-sort>" in c.req("GET", "/locations")[2]

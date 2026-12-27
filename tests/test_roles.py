"""Key roles (admin / server / client), their address ranges, `move` and `rename`."""
import json
import re
import time


def test_roles_get_addresses_from_their_ranges(hub_en):
    hub_en.run("add", "phone")
    hub_en.run("add", "mac", "--admin")
    hub_en.run("add", "pi", "--role", "server")
    st = hub_en.state()["clients"]
    assert (st["phone"]["role"], st["phone"]["ip"]) == ("client", "10.77.0.51")
    assert (st["mac"]["role"], st["mac"]["ip"], st["mac"]["admin"]) == ("admin", "10.77.0.10", True)
    assert (st["pi"]["role"], st["pi"]["ip"]) == ("server", "10.77.0.20")
    assert st["pi"]["autorevoke"] is False, "a server is online by design"
    assert hub_en.run("add", "x", "--role", "server", "--ip", "60", ok=False).returncode != 0
    hub_en.run("add", "pi2", "--role", "server", "--ip", "33")
    assert hub_en.state()["clients"]["pi2"]["ip"] == "10.77.0.33"


def test_all_sites_only_for_admin(hub_en):
    hub_en.run("site", "add", "a", "http://127.0.0.1:8791")
    assert hub_en.run("add", "phone", "--sites", "*", ok=False).returncode != 0
    assert hub_en.run("add", "pi", "--role", "server", "--sites", "*", ok=False).returncode != 0
    hub_en.run("add", "phone", "--sites", "a")
    assert hub_en.run("set", "phone", "--sites", "*", ok=False).returncode != 0
    hub_en.run("add", "mac", "--admin", "--sites", "*")
    r = hub_en.run("set", "mac", "--role", "server", ok=False)
    assert r.returncode != 0, "leaving admin with '*' needs an explicit list"
    hub_en.run("set", "mac", "--role", "server", "--sites", "none")
    c = hub_en.state()["clients"]["mac"]
    assert (c["role"], c["admin"], c["sites"]) == ("server", False, [])


def test_admin_flag_is_the_admin_role(hub_en):
    hub_en.run("add", "phone")
    hub_en.run("set", "phone", "--admin", "on")
    c = hub_en.state()["clients"]["phone"]
    assert (c["role"], c["admin"]) == ("admin", True)
    out = hub_en.run("set", "phone", "--admin", "off").stdout
    c = hub_en.state()["clients"]["phone"]
    assert (c["role"], c["admin"]) == ("client", False)
    assert "wgctl move phone" not in out, "10.77.0.51 is already in the client range"
    hub_en.run("add", "guest", "--hours", "2")
    assert hub_en.run("set", "guest", "--role", "server", ok=False).returncode != 0
    assert hub_en.run("add", "g2", "--hours", "2", "--role", "server", ok=False).returncode != 0


def test_old_keys_get_a_role(hub_en):
    hub_en.run("add", "mac", "--admin")
    hub_en.run("add", "pi", "--role", "server")
    hub_en.run("add", "phone")
    hub_en.run("site", "add", "bot", "http://10.77.0.20:8347")
    path = hub_en.root / "etc/wgctl/state.json"
    st = json.loads(path.read_text())
    for c in st["clients"].values():
        c.pop("role")
    path.write_text(json.dumps(st))
    roles = {v["name"]: (v["role"], v["role_ok"]) for v in json.loads(hub_en.run("list", "--json").stdout)}
    assert roles == {"mac": ("admin", True), "pi": ("server", True), "phone": ("client", True)}


def test_underscore_in_key_names(hub_en):
    hub_en.run("add", "macbook_m2", "--admin")
    assert hub_en.state()["clients"]["macbook_m2"]["ip"] == "10.77.0.10"
    assert hub_en.run("site", "add", "a_b", "http://127.0.0.1:8791", ok=False).returncode != 0, "sites stay DNS labels"


def test_move_follows_sites_and_services(hub_en):
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub_en.run("add", "pi", "--ip", "60")                           # an old key in the client range
    hub_en.run("set", "pi", "--role", "server")
    hub_en.run("site", "add", "bot", "http://10.77.0.60:8347")
    hub_en.run("tcp", "add", "pi-ssh", "10.77.0.60:22")
    hub_en.run("add", "mac", "--admin")
    hub_en.run("tcp", "allow", "pi-ssh", "mac")
    hub_en.run("grant", "mac", "bot")
    assert not json.loads(hub_en.run("show", "pi", "--json").stdout)["role_ok"]
    out = hub_en.run("move", "pi").stdout
    assert "10.77.0.20" in out and "Address" in out
    st = hub_en.state()
    assert st["clients"]["pi"]["ip"] == "10.77.0.20"
    assert st["sites"]["bot"]["backend"] == "http://10.77.0.20:8347"
    assert st["services"]["pi-ssh"]["target"] == "10.77.0.20"
    assert "Address = 10.77.0.20/32" in hub_en.read("/etc/wgctl/clients/pi.conf")
    assert "10.77.0.20:8347" in hub_en.read("/etc/caddy/wgctl.caddy")
    assert "10.77.0.60" not in hub_en.read("/etc/wireguard/wg0.conf")
    assert hub_en.run("move", "pi", "--ip", "10", ok=False).returncode != 0, "not outside the role range"


def test_rename_keeps_keys_and_address(hub_en):
    hub_en.run("location", "add", "home", "--networks", "192.168.1.0/24")
    hub_en.run("add", "mac", "--admin")
    hub_en.run("tcp", "add", "nas-ssh", "192.168.1.10:22")
    hub_en.run("tcp", "allow", "nas-ssh", "mac")
    before = hub_en.state()["clients"]["mac"]
    conf = hub_en.read("/etc/wgctl/clients/mac.conf")
    hub_en.run("rename", "mac", "macbook_m2")
    st = hub_en.state()
    assert "mac" not in st["clients"]
    after = st["clients"]["macbook_m2"]
    assert (after["ip"], after["pubkey"], after["role"]) == (before["ip"], before["pubkey"], "admin")
    assert st["services"]["nas-ssh"]["allow"] == ["macbook_m2"]
    assert hub_en.read("/etc/wgctl/clients/macbook_m2.conf") == conf
    assert not (hub_en.root / "etc/wgctl/clients/mac.conf").exists()
    hub_en.run("add", "phone")
    assert hub_en.run("rename", "phone", "macbook_m2", ok=False).returncode != 0
    assert hub_en.run("rename", "phone", "home", ok=False).returncode != 0, "a location's name"


def test_choice_of_an_address(hub_en):
    """A number is chosen by hand, a disabled key keeps its own, a deleted key frees it, unless something still points there."""
    h = hub_en

    def book():
        return json.loads(h.run("addresses", "--json").stdout)

    h.run("add", "tab", "--ip", "77")
    assert h.state()["clients"]["tab"]["ip"] == "10.77.0.77" and book()["used"]["77"] == "tab"
    assert h.run("add", "two", "--ip", "77", ok=False).returncode != 0
    h.run("disable", "tab")
    assert book()["used"]["77"] == "tab" and h.run("add", "two", "--ip", "77", ok=False).returncode != 0
    h.run("revoke", "tab", "-y")
    assert "77" not in book()["used"]
    h.run("add", "two", "--ip", "77")
    # a site lived on the device: its number is not given to another one
    h.run("add", "box", "--role", "server")
    ip = h.state()["clients"]["box"]["ip"]
    n = ip.rsplit(".", 1)[1]
    h.run("site", "add", "films", f"http://{ip}:8096")
    assert json.loads(h.run("show", "box", "--json").stdout)["hosted"] == ["films"]
    h.run("revoke", "box", "-y")
    assert book()["held"] == {n: ["films"]}
    r = h.run("add", "nas2", "--role", "server", "--ip", n, ok=False)
    assert r.returncode != 0 and "films" in r.stderr
    h.run("add", "nas2", "--role", "server")
    assert h.state()["clients"]["nas2"]["ip"] != ip, "nor is it picked by itself"
    h.run("add", "box", "--role", "server", "--ip", n)
    assert h.state()["clients"]["box"]["ip"] == ip, "the same key may take its number back"
    h.run("revoke", "box", "-y")
    h.run("site", "rm", "films", "-y", ok=False)
    h.run("site", "rm", "films", ok=False)
    assert book()["held"] == {}
    assert "client" in h.run("addresses").stdout


def test_ranges_of_addresses(hub_en):
    """Several ranges for a role or for locations; nothing is given out outside them, what exists keeps its address."""
    h = hub_en

    def num(kind, name):
        return int(h.state()[kind][name]["ip"].rsplit(".", 1)[1])

    h.run("add", "a1", "--role", "admin")
    h.run("config", "--ranges", "admin=11-11, 60-61 client=70-250 location=2-3")
    text = h.read("/etc/wgctl/config.toml")
    assert '[addresses]' in text and 'admin = "11, 60-61"' in text and 'server = "20-50"' in text
    assert num("clients", "a1") == 10 and not json.loads(h.run("show", "a1", "--json").stdout)["role_ok"]
    for n, want in (("a2", 11), ("a3", 60), ("a4", 61)):
        h.run("add", n, "--role", "admin")
        assert num("clients", n) == want, "the second range follows the first"
    r = h.run("add", "a5", "--role", "admin", ok=False)
    assert r.returncode != 0 and "60-61" in r.stderr
    assert h.run("add", "a5", "--role", "admin", "--ip", "62", ok=False).returncode != 0
    # locations: as many as there are numbers
    for n in ("home", "office"):
        h.run("location", "add", n)
    r = h.run("location", "add", "flat", ok=False)
    assert r.returncode != 0 and "locations" in r.stderr and "flat" not in h.state()["locations"]
    h.run("config", "--ranges", "location=2-3,240-241 client=70-239")
    h.run("location", "add", "flat")
    assert num("locations", "flat") == 240
    book = json.loads(h.run("addresses", "--json").stdout)
    assert book["roles"]["location"] == [[2, 3], [240, 241]] and "240" in book["used"]


def test_wrong_ranges_change_nothing(hub_en):
    h = hub_en
    before = h.read("/etc/wgctl/config.toml")
    for bad in ("admin=10-20", "admin=1-5", "client=51-254", "admin=19-10", "admin=x", "guest=5-6", "admin", "admin=10-12,11-13", "admin=", "admin=10-999999"):
        r = h.run("config", "--ranges", bad, ok=False)
        assert r.returncode != 0 and "Traceback" not in r.stderr, bad
    assert h.read("/etc/wgctl/config.toml") == before


def test_moved_key_waits_for_the_device(hub_en):
    """WireGuard drops packets from any address but the one of the key: until the device has the new one the panel says so."""
    h = hub_en
    h.run("add", "pc")
    h.set_online("pc")
    h.run("monitor")
    h.run("move", "pc", "--ip", "77")
    show = lambda: json.loads(h.run("show", "pc", "--json").stdout)
    assert show()["moved"] == "10.77.0.51"
    assert "AllowedIPs = 10.77.0.77/32" in h.read("/etc/wireguard/wg0.conf") and "10.77.0.51/32" not in h.read("/etc/wireguard/wg0.conf")
    t0 = int(time.time())
    for i, rx, waits in ((0, 1000, True), (60, 1300, True), (120, 1600, True), (180, 90000, False)):
        f = h.root / "dump"
        f.write_text(re.sub(r"\t\d+\t\d+\t25", f"\t{rx}\t2000\t25", f.read_text()))
        h.env["WGCTL_NOW"] = str(t0 + i)
        h.run("monitor")
        assert bool(show()["moved"]) is waits, (i, rx)
    # moved and moved back before the device was touched: nothing to wait for
    h.run("move", "pc", "--ip", "78")
    h.run("move", "pc", "--ip", "77")
    assert show()["moved"] == ""

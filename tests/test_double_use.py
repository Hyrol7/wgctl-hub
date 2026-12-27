"""One key on several devices, a spare internet line, and what "It's me" remembers."""
import json
import time

import pytest


def client(h, name="pc"):
    return h.state()["clients"][name]


class Clock:
    """The monitor once a minute, with the given endpoint of the key."""

    def __init__(self, hub, name="pc"):
        self.h, self.name, self.t = hub, name, int(time.time())

    def tick(self, endpoint):
        self.t += 60
        pub = client(self.h, self.name)["pubkey"]
        (self.h.root / "dump").write_text("hdr\n" + "\t".join([pub, "psk", endpoint, "x", str(self.t - 5), "1000", "2000", "25"]) + "\n")
        self.h.env["WGCTL_NOW"] = str(self.t)
        self.h.run("monitor")


def edit(h, name, **kw):
    f = h.root / "etc/wgctl/state.json"
    st = json.loads(f.read_text())
    st["clients"][name].update(kw)
    f.write_text(json.dumps(st))


A, B, FAR = "203.0.113.5:40001", "203.0.113.5:51111", "198.51.100.9:40001"


@pytest.mark.parametrize("other", [B, FAR])
def test_two_devices_with_one_key_are_cut_off(hub_en, other):
    h = hub_en
    h.run("add", "pc")
    c = Clock(h)
    for ep in (A, other) * 4:
        c.tick(ep)
    k = client(h)
    assert (k["status"], k["disabled_reason"]) == ("disabled", "double")
    assert "several devices" in h.run("log", "-n", "20", "--cat", "security").stdout
    h.run("enable", "pc")
    c.tick(A)
    assert client(h)["status"] == "active", "the past is not held against it"


def test_one_device_is_left_alone(hub_en):
    """A router that changes the port, a phone that goes to mobile internet and back."""
    h = hub_en
    h.run("add", "pc")
    c = Clock(h)
    for i in range(8):
        c.tick(f"203.0.113.5:{41000 + i}")
    for ep in (A, A, A, FAR, FAR, FAR, A, A, A, FAR, FAR, A):
        c.tick(ep)
    assert client(h)["status"] == "active" and client(h).get("suspect_kind") != "double"


def test_admin_key_is_only_flagged(hub_en):
    h = hub_en
    h.run("add", "pc", "--role", "admin")
    c = Clock(h)
    for ep in (A, B) * 5:
        c.tick(ep)
    k = client(h)
    assert k["status"] == "active" and k["suspect_kind"] == "double"
    assert h.run("log", "-n", "50", "--cat", "security").stdout.count("several devices") == 1, "said once, not every minute"


def test_trust_remembers_the_flagged_network(hub_en):
    """The key is trusted for the network it was flagged for, even when the device is back on its usual one."""
    h = hub_en
    h.run("add", "pc")
    edit(h, "pc", countries=["UA"], suspect="new country", suspect_at=int(time.time()), suspect_kind="country",
         suspect_from=[{"cc": "DE", "city": "X", "org": "Sat GmbH", "hosting": False}],
         endpoints=[{"ts": 1, "ip": "203.0.113.5", "cc": "UA", "org": "Home Net"}])
    h.run("trust", "pc")
    k = client(h)
    assert k["countries"] == ["UA", "DE"] and k["trusted_orgs"] == ["Sat GmbH"] and k["suspect"] == "" and k["suspect_from"] == []


def test_travel_between_trusted_networks():
    import runpy
    from conftest import WGCTL
    m = runpy.run_path(str(WGCTL), run_name="wgctl_test")
    now = int(time.time())
    ua = {"ts": now - 2400, "ip": "203.0.113.5", "cc": "UA", "org": "Home Net", "lat": 48.5, "lon": 35.9}
    de = {"ts": now, "ip": "198.51.100.9", "cc": "DE", "org": "Sat GmbH", "lat": 50.3, "lon": 8.5}
    key = lambda **kw: {"ip": "10.77.0.50", "countries": ["UA", "DE"], "trusted_orgs": [], **kw}
    c, ev = key(), []
    m["geo_rules"]("pc", c, de, ua, ev)
    assert c["suspect_kind"] == "travel" and {x["cc"] for x in c["suspect_from"]} == {"UA", "DE"} and ev
    c, ev = key(trusted_orgs=["Sat GmbH"]), []
    m["geo_rules"]("pc", c, de, ua, ev)
    m["geo_rules"]("pc", c, {**ua, "ts": now + 600}, de, ev)
    assert not ev and not c.get("suspect")
    m["geo_rules"]("pc", c, {**de, "org": "Other Net", "ts": now + 700}, {**ua, "ts": now + 600}, ev)
    assert c["suspect_kind"] == "travel", "another provider in the same country is not the trusted one"

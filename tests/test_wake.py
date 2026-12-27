"""Waking a sleeping PC of a location: the signal address, the MAC, what the router is told and what the panel shows."""
import json
import time


def ready(hub):
    hub.run("location", "add", "office", "--networks", "192.168.20.0/24")
    hub.run("location", "device-add", "office", "pc", "--ip", "192.168.20.15", "--pinned")
    return hub


def wake_of(hub):
    return json.loads(hub.run("location", "list", "--json").stdout)[0]["devices"][0]["wake"]


def test_set_up_and_wake(hub_en):
    h = ready(hub_en)
    assert wake_of(h) is None
    r = h.run("location", "device-wake", "office", "pc", ok=False)
    assert r.returncode and "--mac" in r.stderr
    r = h.run("location", "device-set", "office", "pc", "--mac", "a4bb6d102030", ok=False)
    assert r.returncode and "--wake-ip" in r.stderr
    h.run("location", "device-set", "office", "pc", "--mac", "A4-BB-6D-10-20-30", "--wake-ip", "192.168.20.250")
    assert wake_of(h)["mac"] == "a4:bb:6d:10:20:30" and wake_of(h)["up"] is None
    out = h.run("location", "wake-conf", "office", "pc").stdout
    assert "address=192.168.20.250 mac-address=FF:FF:FF:FF:FF:FF" in out and "dst-port=9" in out and "protocol=icmp" in out
    h.run("monitor")
    assert wake_of(h)["up"] is False
    h.run("location", "device-wake", "office", "pc")
    assert wake_of(h)["waiting"] is True
    (h.root / "fake-awake.json").write_text('["192.168.20.15"]')
    w = json.loads(h.run("location", "device-state", "office", "pc", "--json").stdout)
    assert w["up"] is True and w["waiting"] is False and time.time() - w["since"] < 60
    h.run("location", "device-set", "office", "pc", "--mac", "none")
    assert wake_of(h) is None


def test_the_signal_address_is_nobodys(hub_en):
    h = ready(hub_en)
    bad = lambda *a: h.run("location", *a, ok=False).returncode != 0
    for ip in ("192.168.20.15", "192.168.20.255", "192.168.20.0", "10.1.1.1", "x"):
        assert bad("device-set", "office", "pc", "--wake-ip", ip), ip
    h.run("site", "add", "nas", "http://192.168.20.5:5000")
    assert bad("device-set", "office", "pc", "--wake-ip", "192.168.20.5"), "a site works there"
    h.run("location", "device-set", "office", "pc", "--wake-ip", "192.168.20.250", "--mac", "a4:bb:6d:10:20:30")
    assert bad("device-add", "office", "tv", "--ip", "192.168.20.250", "--pinned"), "the address is taken"
    for mac in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00", "01:00:5e:00:00:01", "a4:bb:6d", "a4:bb:6d:10:20:3g", "$(id)"):
        assert bad("device-set", "office", "pc", "--mac", mac), mac
    h.run("location", "set", "office", "--networks", "192.168.20.0/25")
    assert json.loads(h.run("location", "list", "--json").stdout)[0]["wake_ip"] == ""


def test_the_packet(hub_en):
    """What goes to the wire: six ff, then the MAC sixteen times."""
    import socket
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "src/wgctl").read_text()
    body = src[src.index("def send_wake("):src.index("def answers(")]
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))
    srv.settimeout(3)
    env = {"DRY": False, "time": time}
    exec(body.replace("(wake_ip, 9)", f"(wake_ip, {srv.getsockname()[1]})"), env)
    env["send_wake"]("a4:bb:6d:10:20:30", "127.0.0.1")
    assert srv.recv(200) == b"\xff" * 6 + bytes.fromhex("a4bb6d102030") * 16

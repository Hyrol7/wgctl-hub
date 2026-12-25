"""Routes on the hub to the networks behind locations (wg syncconf does not create them)."""
import subprocess

import pytest

from conftest import WGCTL, runpy

CONF = "[Interface]\nAddress = 10.77.0.1/24\n{base}\n{begin}\n{peers}\n{end}\n"


@pytest.fixture
def w(hub_en, monkeypatch):
    for k, v in hub_en.env.items():
        monkeypatch.setenv(k, v)
    return runpy.run_path(str(WGCTL), run_name="wgctl")


def conf(w, *nets, base=""):
    peers = "\n".join(f"[Peer]\nAllowedIPs = 10.77.0.{i}/32, {n}" for i, n in enumerate(nets, 2))
    return CONF.format(base=base, begin=w["BEGIN"], end=w["END"], peers=peers)


def fake_ip(w, table, rc=0, add_rc=0):
    """Replaces run() in wgctl; returns the changes made to the route table."""
    calls = []

    def run(cmd, inp=None, check=True, env=None):
        assert cmd[:3] == ["ip", "-4", "route"] and cmd[-2:] == ["dev", "wg0"], cmd
        if cmd[3] == "show":
            return subprocess.CompletedProcess(cmd, rc, "".join(f"{n} scope link \n" for n in table), "")
        calls.append((cmd[3], cmd[4]))
        return subprocess.CompletedProcess(cmd, add_rc if cmd[3] == "add" else 0, "", "File exists")

    w["sync_routes"].__globals__["run"] = run
    return calls


VPN = "10.77.0.0/24"


def test_new_location_gets_a_route(w):
    calls = fake_ip(w, [VPN, "192.168.1.0/24"])
    w["sync_routes"](conf(w, "192.168.1.0/24"), conf(w, "192.168.1.0/24", "192.168.2.0/24"))
    assert calls == [("add", "192.168.2.0/24")]


def test_missing_route_is_restored_without_a_config_change(w):
    calls = fake_ip(w, [VPN])
    w["sync_routes"](conf(w, "192.168.1.0/24"), conf(w, "192.168.1.0/24"))
    assert calls == [("add", "192.168.1.0/24")]


def test_nothing_to_do(w):
    calls = fake_ip(w, [VPN, "192.168.0.0/16"])
    w["sync_routes"](conf(w, "192.168.1.0/24"), conf(w, "192.168.1.0/24"))
    assert calls == []


def test_removed_network_loses_its_route_and_a_narrower_one_is_added(w):
    calls = fake_ip(w, [VPN, "192.168.0.0/16"])
    w["sync_routes"](conf(w, "192.168.0.0/16"), conf(w, "192.168.1.0/24"))
    assert calls == [("del", "192.168.0.0/16"), ("add", "192.168.1.0/24")]


def test_routes_of_hand_written_peers_stay(w):
    base = "[Peer]\nAllowedIPs = 192.168.5.0/24"
    calls = fake_ip(w, [VPN, "192.168.5.0/24", "192.168.9.0/24"])
    w["sync_routes"](conf(w, "192.168.5.0/24", base=base), conf(w, base=base))
    assert calls == []


@pytest.mark.parametrize("table,skipped", [("off", True), ("1234", True), ("auto", False)])
def test_table_setting_is_respected(w, table, skipped):
    calls = fake_ip(w, [VPN])
    new = conf(w, "192.168.1.0/24", base=f"Table = {table}")
    w["sync_routes"](new, new)
    assert (calls == []) is skipped


def test_interface_down_is_left_to_wg_quick(w):
    calls = fake_ip(w, [], rc=1)
    w["sync_routes"](conf(w), conf(w, "192.168.1.0/24"))
    assert calls == []


def test_conflict_is_reported_not_fatal(w, capsys):
    fake_ip(w, [VPN], add_rc=2)
    w["sync_routes"](conf(w), conf(w, "192.168.1.0/24"))
    assert "192.168.1.0/24" in capsys.readouterr().err

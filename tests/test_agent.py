"""wgctl-agent: the panel's only way to change the hub (issue #6). Allow-list, caller check, limits, units."""
import json
import os
import runpy
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from conftest import AGENT, REPO, WGCTL, Agent

A = runpy.run_path(str(AGENT), run_name="wgctl_agent")
check = A["check"]


# --- allow-list ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("argv", [
    ["status", "--json"], ["list", "--json"], ["show", "phone", "--json"], ["log", "-n", "15", "--client", "phone", "--json"],
    ["qr", "phone", "--svg"], ["history", "rx:phone,tx:phone", "--range", "7d", "--json"],
    ["add", "pc", "--note=--admin", "--sites", "nas,git", "--hours", "4"],
    ["add", "pc", "--ip", "77"], ["move", "pc", "--ip", "77"], ["addresses", "--json"],
    ["set", "pc", "--note=", "--notes=a\nb", "--autorevoke", "off", "--owner-add=anna", "--owner-add=bob"],
    ["revoke", "pc", "-y"], ["rename", "pc", "laptop"], ["disable", "pc", "--reason", "suspicious"],
    ["location", "set", "home", "--sites=nas", "--panel", "on"], ["location", "conf", "home", "--format", "mikrotik"],
    ["site", "set", "nas", "--paths=/api/*", "--paths=/hook/*", "--public", "on"], ["site", "grant", "nas", "anna", "--role=user"],
    ["site", "revoke", "nas", "group:ops"], ["sso", "--json"],
    ["sso", "user", "list", "--json"], ["sso", "oidc", "--json"], ["sso", "portal", "on"],
    ["sso", "oidc", "client", "add", "grafana", "--name=Grafana", "--redirect=https://a/cb", "--redirect=https://b/cb"],
    ["config", "--panel-idle", "30", "--panel-max", "7"], ["notify", "set", "--connect", "on", "--group=none"],
    ["net", "pause", "office"], ["net", "traffic", "--range", "7d", "--json"], ["net", "rule", "office", "pc", "nas", "--ports=22", "--for=1h"],
    ["backup", "run", "--signal"], ["event", "--cat", "security", "--level", "warning", "--icon=🛡", "--", "-5 failed logins"],
])
def test_panel_operations_are_allowed(argv):
    assert check(argv) is None


@pytest.mark.parametrize("argv,stdin", [(["access", "apply"], '{"keys": {}}'),
                                        (["sso", "user", "add", "anna", "--password-stdin"], "pw\n"),
                                        (["sso", "user", "set", "anna", "--password-stdin"], "pw\n")])
def test_stdin_where_the_command_reads_it(argv, stdin):
    assert check(argv, stdin) is None


@pytest.mark.parametrize("argv", [
    # SSH-only: changes the server beyond VPN state, or needs a terminal
    ["init", "--yes", "--domain", "x.org"], ["render"], ["monitor"], ["panel", "off"], ["cloudflare", "--zone", "0" * 32],
    ["cloudflare", "--aop", "off"], ["tcp", "setup", "-y"], ["tcp", "allow", "ssh", "pc"], ["ssh", "setup", "-y"], ["ssh", "allow", "1.2.3.4"],
    ["backup", "init"], ["backup", "restore", "/tmp/x", "--apply", "-y"], ["backup", "verify"], ["location", "adopt", "x"],
    ["geo", "update"], ["notify", "clear"], ["notify", "flush"], ["report"], ["sso", "--backend", "127.0.0.1:9999"],
    ["sso", "--backend=127.0.0.1:9999"], ["sso", "user", "import", "--force"],
    # options the panel never passes, abbreviations argparse would expand
    ["sso", "--back=1.2.3.4:1"], ["add", "pc", "--key", "x"], ["add", "pc", "--qr"], ["set", "pc", "--sites", "*"],
    ["net", "setup", "-y"], ["net", "pause", "--yes"], ["net", "pause", "a", "b"], ["net", "traffic", "x"],
    ["list", "--all"], ["show", "pc", "--js"], ["access", "apply", "--dry-run"],
    # argv injection: a positional that is really an option, a value that is the next option, "--" tricks
    ["set", "--admin", "on"], ["show", "-y"], ["set", "pc", "--note", "--admin=on"], ["revoke", "pc", "-y=1"],
    ["show", "pc", "--", "--backend"], ["set", "pc", "--", "--admin"], ["event", "--cat", "x", "--", "a", "b"],
    ["event", "--cat", "x", "text"], ["log", "-n15"], ["set", "pc", "--note=a", "--note=b"],
    # shape
    [], ["status", "--json", "extra"], ["rename", "a"], ["show"], ["site"], ["sso", "user"], ["sso", "oidc", "client"],
    ["show", "pc\0x"], ["show", "pc\x1b[2J"], ["show", "x" * 9000], ["grant"] * 70, ["show", 5], "status",
])
def test_everything_else_is_refused(argv):
    assert check(argv) is not None


@pytest.mark.parametrize("argv,stdin", [(["add", "pc"], "x"), (["sso", "user", "add", "anna"], "pw\n"),
                                        (["status"], None)])
def test_stdin_refused_where_not_read(argv, stdin):
    assert check(argv, stdin) is not None


def test_cli_check(tmp_path):
    ok = subprocess.run([sys.executable, "-I", str(AGENT), "check", "list", "--json"], capture_output=True, text=True)
    bad = subprocess.run([sys.executable, "-I", str(AGENT), "check", "init"], capture_output=True, text=True)
    assert ok.returncode == 0 and bad.returncode == 1 and "not allowed" in bad.stdout


# --- the running agent ---------------------------------------------------------------------------------
@pytest.fixture
def agent(hub_en):
    a = Agent(hub_en)
    yield a
    a.stop()


def test_agent_runs_wgctl_for_the_panel(hub_en, agent):
    r = agent.call(["add", "pc", "--note=from the panel"])
    assert r["rc"] == 0, r
    assert hub_en.state()["clients"]["pc"]["note"] == "from the panel"
    r = agent.call(["show", "pc", "--json"])
    assert r["rc"] == 0 and json.loads(r["stdout"])["name"] == "pc"
    assert "uid" in agent.journal() and "wgctl add pc" in agent.journal()
    assert agent.call(["list", "--json"])["rc"] == 0
    assert "wgctl list" not in agent.journal(), "plain reads repeat every few seconds and stay out of the journal"
    assert "wgctl show pc" in agent.journal()


def test_agent_refuses_and_logs(hub_en, agent):
    before = hub_en.read("etc/wgctl/config.toml")
    r = agent.call(["init", "--yes", "--domain", "evil.example", "--force"])
    assert r["rc"] == 126 and "not allowed" in r["stderr"]
    assert hub_en.read("etc/wgctl/config.toml") == before
    assert "refused" in agent.journal() and "wgctl init" in agent.journal()


def test_agent_marks_calls_as_from_the_panel(hub_en, tmp_path):
    out = tmp_path / "env.txt"
    script = tmp_path / "fake-wgctl"
    script.write_text(f"#!/bin/sh\nenv > {out}\n")
    script.chmod(0o755)
    a = Agent(hub_en, wgctl=str(script))
    try:
        assert a.call(["status", "--json"])["rc"] == 0
    finally:
        a.stop()
    env = dict(l.split("=", 1) for l in out.read_text().splitlines() if "=" in l)
    assert env["WGCTL_CALLER"] == "panel" and "WGCTL_AGENT_SOCKET" not in env and "SUDO_USER" not in env


def test_wgctl_itself_refuses_admin_commands_from_the_agent(hub_en):
    env = dict(hub_en.env, WGCTL_CALLER="panel")
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "render"], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "web panel" in r.stderr + r.stdout


def test_other_users_are_refused(hub_en):
    a = Agent(hub_en, uids=str(os.getuid() + 4242))
    try:
        try:                                   # the agent answers and hangs up without reading the request
            r = a.call(["list", "--json"])
            assert r["rc"] == 126 and r["stdout"] == ""
        except (ConnectionResetError, BrokenPipeError):
            pass
        assert f"uid {os.getuid()}" in a.journal() and "may not use the agent" in a.journal()
    finally:
        a.stop()


def test_allowed_uids_are_root_and_the_panel_user(monkeypatch):
    monkeypatch.delenv("WGCTL_AGENT_UIDS", raising=False)
    uids = A["allowed_uids"]()
    assert 0 in uids and len(uids) <= 2


def test_limits(hub_en, agent):
    big = json.dumps({"argv": ["access", "apply"], "stdin": "x" * (A["MAX_REQUEST"] + 10)}).encode()
    assert agent.call(None, raw=big)["stderr"] == "request too large"
    assert agent.call(None, raw=b"{not json")["stderr"] == "malformed request"
    assert agent.call(None, raw=b'{"argv": ["list"], "timeout": "soon"}')["stderr"] == "malformed request"
    assert agent.call(None, raw=b'{"argv": "list --json"}')["rc"] == 126


def test_timeout_kills_the_command(hub_en):
    a = Agent(hub_en, wgctl="sh -c 'sleep 30'")
    try:
        r = a.call(["status", "--json"], timeout=1)
        assert r["rc"] == 124
    finally:
        a.stop()


def test_panel_without_agent_says_so(hub_en, monkeypatch):
    # the panel's client: an unreachable socket is an error message, not a crash
    for k, v in hub_en.env.items():
        if k.startswith("WGCTL_"):
            monkeypatch.setenv(k, v)
    monkeypatch.setenv("VPNADMIN_DIR", str(hub_en.root / "etc/vpnadmin"))
    monkeypatch.setenv("VPNADMIN_AGENT", "/nonexistent/agent.sock")
    rc, out, err = runpy.run_path(str(REPO / "src" / "vpnadmin"))["wg"]("list", "--json")
    assert rc == 125 and "wgctl-agent" in err


# --- no sudo left, units ---------------------------------------------------------------------------------
def test_no_sudo_rule_for_the_panel():
    assert not (REPO / "templates" / "sudoers-vpnadmin").exists()
    assert "sudo -n" not in (REPO / "src" / "vpnadmin").read_text()
    inst = (REPO / "install.sh").read_text()
    assert "drop_sudoers" in inst and "visudo -c" in inst


def unit(name):
    out = {}
    for line in (REPO / "systemd" / name).read_text().splitlines():
        if "=" in line and not line.lstrip().startswith(("#", "[")):
            k, v = line.split("=", 1)
            out.setdefault(k.strip(), []).append(v.strip())
    return out


def test_panel_unit_is_confined():
    u = unit("vpnadmin.service")
    for k, v in {"NoNewPrivileges": "yes", "ProtectSystem": "strict", "ProtectHome": "yes", "PrivateTmp": "yes",
                 "PrivateDevices": "yes", "CapabilityBoundingSet": "", "IPAddressAllow": "localhost",
                 "IPAddressDeny": "any", "RestrictAddressFamilies": "AF_UNIX AF_INET AF_INET6",
                 "User": "vpnadmin", "MemoryDenyWriteExecute": "yes"}.items():
        assert u.get(k) == [v], k
    assert u["ReadWritePaths"] == ["/etc/vpnadmin"]
    assert "@system-service" in u["SystemCallFilter"]
    assert "wgctl-agent.socket" in " ".join(u["Wants"])


def test_agent_socket_is_for_the_panel_group_only():
    s = unit("wgctl-agent.socket")
    assert s["ListenStream"] == ["/run/wgctl/agent.sock"]
    assert s["SocketUser"] == ["root"] and s["SocketGroup"] == ["vpnadmin"] and s["SocketMode"] == ["0660"]
    a = unit("wgctl-agent.service")
    assert a["ExecStart"] == ["/usr/local/sbin/wgctl-agent serve"] and "User" not in a


def test_the_program_behind_the_public_page_is_shut_in():
    s, u = unit("wgctl-ask.socket"), unit("wgctl-ask.service")
    assert s["ListenStream"] == ["/run/wgctl-ask.sock"]
    assert s["SocketUser"] == ["caddy"] and s["SocketGroup"] == ["root"] and s["SocketMode"] == ["0600"]
    for k, v in {"DynamicUser": "yes", "PrivateNetwork": "yes", "RestrictAddressFamilies": "AF_UNIX", "CapabilityBoundingSet": "",
                 "NoNewPrivileges": "yes", "ProtectSystem": "strict", "StateDirectory": "wgctl-ask"}.items():
        assert u.get(k) == [v], k
    assert "ReadWritePaths" not in u and "-/run/wgctl" in u["InaccessiblePaths"][0].split()


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="no systemd-analyze")
def test_units_pass_systemd_analyze_verify():
    d = Path(tempfile.mkdtemp())
    try:
        units = ("vpnadmin.service", "wgctl-agent.service", "wgctl-agent.socket", "wgctl-ask.service", "wgctl-ask.socket",
                 "wgctl-ask.path", "wgctl-ask-take.service", "wgctl-code.path", "wgctl-code.service")
        for n in units:
            text = (REPO / "systemd" / n).read_text()
            # the programs are not installed here: point ExecStart at an executable that exists
            text = re.sub(r"/usr/local/sbin/(vpnadmin|wgctl-agent|wgctl-ask|wgctl)\b", sys.executable, text)
            (d / n).write_text(text)
        r = subprocess.run(["systemd-analyze", "verify", *(str(d / n) for n in units)], capture_output=True, text=True)
        bad = [l for l in (r.stderr + r.stdout).splitlines() if any(x in l for x in ("vpnadmin.service", "wgctl-agent", "wgctl-ask", "wgctl-code"))]
        assert not bad, bad
    finally:
        shutil.rmtree(d)


def test_agent_version_matches_wgctl():
    v = lambda p: re.search(r'^VERSION = "(.+)"$', p.read_text(), re.M).group(1)
    assert v(AGENT) == v(WGCTL) == v(REPO / "src" / "vpnadmin") == v(REPO / "src" / "wgctl-ask")


def test_compiled_copy_follows_the_script(hub_en, tmp_path):
    """The agent runs a compiled copy of wgctl; a new version of the script is used at once."""
    script = tmp_path / "wgctl"
    script.write_text("#!/usr/bin/env python3\nimport sys\nprint('one', sys.argv[1:], __file__)\n")
    script.chmod(0o755)
    a = Agent(hub_en, wgctl=str(script))
    try:
        out = a.call(["status", "--json"])
        assert out["rc"] == 0 and out["stdout"].startswith("one ['status', '--json']")
        assert str(script) not in out["stdout"], "the compiled copy"
        script.write_text("#!/usr/bin/env python3\nimport sys\nprint('second', sys.argv[1:])\n")
        assert a.call(["status", "--json"])["stdout"].startswith("second")
        script.write_text("#!/usr/bin/env python3\ndef broken(:\n")
        r = a.call(["status", "--json"])
        assert r["rc"] != 0 and "SyntaxError" in r["stderr"], "an error is the script's own"
        script.write_text("#!/bin/sh\necho shell\n")
        assert a.call(["status", "--json"])["stdout"] == "shell\n"
    finally:
        a.stop()


def test_a_caller_that_left_is_not_a_refusal(hub_en):
    """The panel restarts itself after a change of language: a call cut before its first byte asked for nothing."""
    a = Agent(hub_en)
    try:
        for _ in range(3):
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
                c.connect(a.sock)
        assert a.call(["list", "--json"])["rc"] == 0
        assert "refused" not in a.journal()
        assert a.call([], raw=b"{")["rc"] == 126
        assert "malformed request" in a.journal()
    finally:
        a.stop()

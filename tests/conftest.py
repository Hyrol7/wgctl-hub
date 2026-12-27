"""Test harness: a throw-away hub under a temporary root.

wgctl and vpnadmin honour a few test-only environment variables:
  WGCTL_ROOT      prefix for every system path (/etc, /var, /run)
  WGCTL_DRY       never call wg-quick, systemctl or nft
  WGCTL_DUMP      file used instead of `wg show wg0 dump`
  WGCTL_SRV_PUB   server public key instead of reading wg0.conf
  WGCTL_NO_PROBE  skip HTTP/TCP health probes
  WGCTL_SIGNAL_FAKE  append outgoing Signal messages to this file
"""
import http.client
import json
import os
import re
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WGCTL = REPO / "src" / "wgctl"
VPNADMIN = REPO / "src" / "vpnadmin"
BIN = Path(__file__).resolve().parent / "bin"
SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
PASSWORD = "correct horse battery"


class Hub:
    def __init__(self, root: Path, lang: str):
        self.root = root
        self.lang = lang
        for d in ("etc/wgctl", "etc/caddy", "etc/wireguard", "etc/nftables.d", "etc/vpnadmin",
                  "etc/systemd/system", "var/lib/wgctl", "var/log/caddy", "run"):
            (root / d).mkdir(parents=True, exist_ok=True)
        (root / "dump").write_text("hdr\n")
        self.env = dict(os.environ,
                        PATH=f"{BIN}:{os.environ['PATH']}",
                        WGCTL_ROOT=str(root), WGCTL_DRY="1", WGCTL_SRV_PUB="SRVPUB=",
                        WGCTL_DUMP=str(root / "dump"), WGCTL_CADDY_BIN=str(BIN / "caddy"),
                        WGCTL_TEST_TLS="internal", WGCTL_NO_PROBE="1", HOME=str(root),
                        WGCTL_SIGNAL_FAKE=str(root / "signal.jsonl"),
                        WGCTL_SHARE=str(REPO / "share"),
                        WGCTL_CONFIG=str(root / "etc/wgctl/config.toml"))
        self.env.pop("INVOCATION_ID", None)             # a CI runner is a systemd service; the tests are a person at a terminal

    def run(self, *args, ok=True, input=None):
        r = subprocess.run([sys.executable, "-I", str(WGCTL), *args], env=self.env, input=input,
                           capture_output=True, text=True, timeout=60)
        if ok and r.returncode != 0:
            raise AssertionError(f"wgctl {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        return r

    def state(self):
        return json.loads((self.root / "etc/wgctl/state.json").read_text())

    def read(self, path):
        return (self.root / path.lstrip("/")).read_text()

    def set_online(self, name, endpoint="176.122.105.209:5000", age=10):
        """Pretend a client has a fresh handshake."""
        pub = self.state()["clients"][name]["pubkey"]
        line = "\t".join([pub, "psk", endpoint, "10.77.0.0/32", str(int(time.time()) - age), "1000", "2000", "25"])
        with open(self.root / "dump", "a") as f:
            f.write(line + "\n")


def _init(hub, lang):
    hub.run("init", "--yes", "--domain", "example.org", "--public-ip", "198.51.100.7",
            "--language", lang, "--brand", "Test VPN", "--timezone", "Europe/Kyiv")


@pytest.fixture(params=["en", "uk"])
def hub(tmp_path, request):
    h = Hub(tmp_path, request.param)
    _init(h, request.param)
    return h


@pytest.fixture
def hub_en(tmp_path):
    h = Hub(tmp_path, "en")
    _init(h, "en")
    return h


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


AGENT = REPO / "src" / "wgctl-agent"


class Agent:
    """wgctl-agent on a socket in a short temp dir (unix socket paths are limited to ~100 bytes), running wgctl
    in the hub's root. Callers: this test process's uid."""

    def __init__(self, hub: Hub, uids=None, wgctl=None):
        self.dir = tempfile.mkdtemp(prefix="wga")
        self.sock = os.path.join(self.dir, "agent.sock")
        self.log = open(os.path.join(self.dir, "agent.log"), "w+")
        env = dict(hub.env, WGCTL_AGENT_SOCKET=self.sock, WGCTL_AGENT_WGCTL=wgctl or f"{sys.executable} -I {WGCTL}",
                   WGCTL_AGENT_UIDS=uids or str(os.getuid()))
        self.proc = subprocess.Popen([sys.executable, "-I", str(AGENT), "serve"], env=env,
                                     stdout=subprocess.DEVNULL, stderr=self.log)
        for _ in range(200):
            if os.path.exists(self.sock):
                break
            time.sleep(0.02)
        time.sleep(0.05)                        # the file is there a moment before the agent listens

    def call(self, argv, stdin="", timeout=60, raw=None):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(timeout + 15)
            c.connect(self.sock)
            c.sendall(raw if raw is not None else json.dumps({"argv": argv, "stdin": stdin, "timeout": timeout}).encode())
            c.shutdown(socket.SHUT_WR)
            buf = b""
            while chunk := c.recv(65536):
                buf += chunk
        return json.loads(buf)

    def journal(self):
        self.log.flush()
        self.log.seek(0)
        return self.log.read()

    def stop(self):
        self.proc.terminate()
        self.proc.wait(5)
        self.log.close()
        shutil.rmtree(self.dir, ignore_errors=True)


class Panel:
    """A running vpnadmin bound to a free port, using a wrapper that calls wgctl in the same root."""

    def __init__(self, hub: Hub):
        self.hub = hub
        self.port = free_port()
        self.origin = f"http://127.0.0.1:{self.port}"
        # the panel reaches wgctl only through wgctl-agent, as on a real hub (allow-list included)
        self.agent = Agent(hub)
        self.env = dict(hub.env, VPNADMIN_DIR=str(hub.root / "etc/vpnadmin"), VPNADMIN_AGENT=self.agent.sock,
                        VPNADMIN_PORT=str(self.port), VPNADMIN_ORIGIN=self.origin, VPNADMIN_COOKIE="vpnadmin")
        os.environ.update({k: v for k, v in self.env.items() if k.startswith(("WGCTL_", "VPNADMIN_"))})
        self.mod = runpy.run_path(str(VPNADMIN))          # for make_pw / totp_at
        auth = {"user": "admin", "pw": self.mod["make_pw"](PASSWORD), "totp": SECRET, "totp_last": 0,
                "backup": [], "created": int(time.time()), "pw_changed": int(time.time()), "epoch": 1}
        (hub.root / "etc/vpnadmin/auth.json").write_text(json.dumps(auth))
        self.proc = subprocess.Popen([sys.executable, "-I", str(VPNADMIN), "serve"], env=self.env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        self.last = 0

    def code(self):
        """Next unused TOTP code (waits for a new 30-s window if needed)."""
        while True:
            now = int(time.time()) // 30
            c = max(now, self.last + 1)
            if c <= now + 1:
                self.last = c
                return self.mod["totp_at"](SECRET, c)
            time.sleep(1)

    def stop(self):
        self.proc.terminate()
        self.proc.wait(5)
        self.agent.stop()


class Client:
    def __init__(self, panel: Panel, ip="10.77.0.10"):
        self.p, self.cookie, self.ip = panel, "", ip
        self.dev = ""                                 # trusted-device cookie of 1.10-1.16 ("vpnadmin-dev=…")

    def req(self, method, path, data=None, origin=True, headers=None, raw=None):
        """data: a form (urlencoded); raw: a body as is (set Content-Type in headers)."""
        c = http.client.HTTPConnection("127.0.0.1", self.p.port, timeout=60)
        h = {"X-Forwarded-For": self.ip}
        jar = "; ".join(x for x in (self.cookie, self.dev) if x)
        if jar:
            h["Cookie"] = jar
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data, doseq=True)
            h["Content-Type"] = "application/x-www-form-urlencoded"
        elif raw is not None:
            body = raw.encode()
        if body is not None and origin:
            h["Origin"] = self.p.origin
        h.update(headers or {})
        c.request(method, path, body, h)
        r = c.getresponse()
        text = r.read().decode("utf-8", "replace")
        for k, sc in r.getheaders():
            if k.lower() != "set-cookie":
                continue
            v = sc.split(";")[0]
            if v.startswith("vpnadmin="):
                self.cookie = v if v.split("=", 1)[1] else ""
            elif v.startswith("vpnadmin-dev="):
                self.dev = v if v.split("=", 1)[1] else ""
        return r.status, r.getheader("Location"), text, r

    def login(self, code=None, password=PASSWORD):
        return self.req("POST", "/login", {"user": "admin", "password": password, "code": code or self.p.code()})

    @staticmethod
    def csrf(text):
        return re.search(r'name="csrf" value="([^"]+)"', text).group(1)


@pytest.fixture
def panel(hub_en):
    hub_en.run("location", "add", "home", "--title", "Home", "--networks", "192.168.1.0/24")
    hub_en.run("site", "add", "nas", "http://192.168.1.10:5000")
    hub_en.run("add", "phone", "--sites", "nas", "--admin")
    p = Panel(hub_en)
    yield p
    refused = [l for l in p.agent.journal().splitlines() if l.startswith("refused")]
    p.stop()
    assert not refused, f"wgctl-agent refused a panel call (add it to ALLOW in src/wgctl-agent?): {refused}"

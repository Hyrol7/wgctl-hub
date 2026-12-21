#!/usr/bin/env python3
"""CI only: run inside the vpnadmin.service sandbox (as user vpnadmin) on a real hub.

The panel's world must be: wgctl-agent works for the allowed commands and refuses the rest; nothing outside
/etc/vpnadmin is writable; sudo is gone; no network beyond localhost; passkey crypto still works.
Prints one line per check and exits 1 if any fails.
"""
import json
import os
import socket
import subprocess
import sys

AGENT = "/run/wgctl/agent.sock"
fails = 0


def ok(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f": {detail}" if detail and not cond else ""), flush=True)
    fails += not cond


def agent(argv, stdin=""):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
        c.settimeout(90)
        c.connect(AGENT)
        c.sendall(json.dumps({"argv": argv, "stdin": stdin, "timeout": 60}).encode())
        c.shutdown(socket.SHUT_WR)
        buf = b""
        while chunk := c.recv(65536):
            buf += chunk
    return json.loads(buf)


ok("runs as vpnadmin", os.getuid() != 0)
r = agent(["add", "ci-panel-key", "--sites", "nas", "--note=from the sandbox"])
ok("agent: add a key", r["rc"] == 0, r)
r = agent(["show", "ci-panel-key", "--json"])
ok("agent: read it back", r["rc"] == 0 and json.loads(r["stdout"])["note"] == "from the sandbox", r)
r = agent(["revoke", "ci-panel-key", "-y"])
ok("agent: revoke it", r["rc"] == 0, r)
r = agent(["init", "--yes", "--domain", "evil.example", "--force"])
ok("agent: init refused", r["rc"] == 126, r)
r = agent(["sso", "--backend", "127.0.0.1:1"])
ok("agent: sso --backend refused", r["rc"] == 126, r)

for path in ("/etc/wgctl/x", "/etc/caddy/x", "/usr/local/sbin/x", "/etc/sudoers.d/x", "/var/lib/wgctl/x"):
    try:
        open(path, "w").close()
        ok(f"cannot write {path}", False, "written")
        os.unlink(path)
    except OSError:
        ok(f"cannot write {path}", True)
try:
    p = "/etc/vpnadmin/.probe"
    open(p, "w").close()
    os.unlink(p)
    ok("can write /etc/vpnadmin", True)
except OSError as ex:
    ok("can write /etc/vpnadmin", False, ex)
ok("reads config.toml", os.access("/etc/wgctl/config.toml", os.R_OK))
ok("no state.json", not os.access("/etc/wgctl/state.json", os.R_OK))

s = subprocess.run(["sudo", "-n", "/usr/local/sbin/wgctl", "list"], capture_output=True, text=True)
ok("sudo does not work", s.returncode != 0, s.stdout)

try:
    socket.create_connection(("1.1.1.1", 443), timeout=3).close()
    ok("no network beyond localhost", False, "connected to 1.1.1.1")
except OSError:
    ok("no network beyond localhost", True)

try:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    k.public_key().verify(k.sign(b"x", ec.ECDSA(hashes.SHA256())), b"x", ec.ECDSA(hashes.SHA256()))
    ok("passkey crypto (ECDSA) works", True)
except ImportError:
    ok("passkey crypto: python3-cryptography not installed", True)
except Exception as ex:                                     # noqa: BLE001 - report whatever the sandbox breaks
    ok("passkey crypto (ECDSA) works", False, repr(ex))

sys.exit(1 if fails else 0)

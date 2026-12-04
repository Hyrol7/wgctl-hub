"""Authenticated Origin Pulls: our own CA, client_auth only on public sites, Cloudflare calls in order."""
import os
import subprocess

import pytest

ZONE = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def cf(hub_en):
    hub_en.env = dict(hub_en.env, WGCTL_CF_FAKE="1")
    hub_en.run("site", "add", "hook", "http://127.0.0.1:8787")
    hub_en.run("site", "add", "nas", "http://127.0.0.1:8788")
    hub_en.run("cloudflare", "--zone", ZONE)
    hub_en.run("site", "set", "hook", "--public", "on")
    return hub_en


def block(hub, name):
    return hub.read("/etc/caddy/wgctl.caddy").split(f"{name}.example.org {{", 1)[1].split("\n}", 1)[0]


def cf_calls(hub):
    return [l.split("CF-FAKE ", 1)[1] for l in hub.read("/var/log/wgctl.log").splitlines() if "CF-FAKE" in l]


def test_aop_on_requires_cloudflare_cert_only_on_public_sites(cf):
    assert "client_auth" not in cf.read("/etc/caddy/wgctl.caddy")
    cf.run("cloudflare", "--aop", "on")
    ca = str(cf.root / "etc/caddy/wgctl-aop-ca.pem")
    pub = block(cf, "hook")
    assert "client_auth {" in pub and "mode require_and_verify" in pub and f"trust_pool file {ca}" in pub
    vpn = cf.read("/etc/caddy/wgctl.caddy").split("\nhook.example.org {", 1)[0]
    assert "client_auth" not in vpn, "the VPN path has no Cloudflare certificate"
    calls = cf_calls(cf)
    up = next(i for i, c in enumerate(calls) if c.startswith(f"POST /zones/{ZONE}/origin_tls_client_auth "))
    on = next(i for i, c in enumerate(calls) if c.startswith(f"PUT /zones/{ZONE}/origin_tls_client_auth/settings")
              and '"enabled": true' in c)
    assert up < on, "the certificate is uploaded before AOP is switched on"
    assert '"private_key"' in calls[up]
    st = cf.state()["cloudflare"]["aop"]
    assert st["enabled"] and st["cert_id"]
    assert "Authenticated Origin Pulls: on" in cf.run("cloudflare").stdout


def test_aop_keys_and_certificate(cf):
    cf.run("cloudflare", "--aop", "on")
    d = cf.root / "etc/wgctl/aop"
    assert oct(d.stat().st_mode & 0o777) == "0o700"
    assert oct((d / "ca.key").stat().st_mode & 0o777) == "0o600"
    assert oct((cf.root / "etc/caddy/wgctl-aop-ca.pem").stat().st_mode & 0o777) == "0o644"
    assert not list(d.glob("*.tmp"))
    # The certificate sent to Cloudflare is a client certificate signed by our CA (not the CA itself).
    import json
    post = next(c for c in cf_calls(cf) if c.startswith(f"POST /zones/{ZONE}/origin_tls_client_auth "))
    body = json.loads(post.split(" ", 2)[2])
    leaf = cf.root / "leaf.pem"
    leaf.write_text(body["certificate"])
    r = subprocess.run(["openssl", "verify", "-purpose", "sslclient", "-CAfile", str(d / "ca.pem"), str(leaf)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    txt = subprocess.run(["openssl", "x509", "-noout", "-text", "-in", str(leaf)], capture_output=True, text=True).stdout
    assert "CA:FALSE" in txt and "TLS Web Client Authentication" in txt
    assert "BEGIN" in body["private_key"] and not list(cf.root.rglob("leaf.key"))


def test_aop_renew_keeps_ca_and_off_cleans_up(cf):
    cf.run("cloudflare", "--aop", "on")
    ca = cf.read("/etc/caddy/wgctl-aop-ca.pem")
    caddy = cf.read("/etc/caddy/wgctl.caddy")
    cf.run("cloudflare", "--aop", "renew")
    assert cf.read("/etc/caddy/wgctl-aop-ca.pem") == ca and cf.read("/etc/caddy/wgctl.caddy") == caddy
    assert sum(c.startswith(f"POST /zones/{ZONE}/origin_tls_client_auth ") for c in cf_calls(cf)) == 2
    cf.run("cloudflare", "--aop", "off")
    assert "client_auth" not in cf.read("/etc/caddy/wgctl.caddy")
    assert "aop" not in cf.state()["cloudflare"]
    assert any('"enabled": false' in c for c in cf_calls(cf))


def test_aop_renew_needs_aop_and_terminal_only(cf):
    assert cf.run("cloudflare", "--aop", "renew", ok=False).returncode != 0
    env = dict(cf.env, SUDO_USER="vpnadmin")
    import sys
    from conftest import WGCTL
    r = subprocess.run([sys.executable, "-I", str(WGCTL), "cloudflare", "--aop", "on"], env=env,
                       capture_output=True, text=True)
    assert r.returncode != 0 and not os.path.exists(cf.root / "etc/wgctl/aop")


def test_aop_report_warns_before_expiry(cf):
    import json
    import time
    cf.run("cloudflare", "--aop", "on")
    assert "AOP" not in cf.run("report", "--print").stdout
    path = cf.root / "etc/wgctl/state.json"
    st = json.loads(path.read_text())
    st["cloudflare"]["aop"]["expires"] = int(time.time()) + 10 * 86400
    path.write_text(json.dumps(st))
    out = cf.run("report", "--print").stdout
    assert "AOP" in out and "--aop renew" in out

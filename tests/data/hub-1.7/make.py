"""Rebuild this fixture: a hub set up and rendered by wgctl 1.7.0 (state version 3), demo data only.

    python3 tests/data/hub-1.7/make.py        (needs the tag v1.7.0 in the local repository)

test_upgrade_17.py copies these files into a fresh root, runs today's wgctl on them and checks that the
migration keeps every right: the WireGuard peers, the TCP chain in nftables and who Caddy lets through.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(REPO / "tests"))
from conftest import Hub  # noqa: E402

KEEP = ["etc/wgctl/state.json", "etc/wgctl/config.toml", "etc/authelia/users.yml", "etc/caddy/Caddyfile",
        "etc/caddy/wgctl.caddy", "etc/nftables.conf", "etc/nftables.d/wgctl-tcp.nft", "etc/wireguard/wg0.conf",
        "var/lib/wgctl/portal/u/oleksandr.html", "var/lib/wgctl/portal/u/mg5.html", "var/lib/wgctl/portal/u/anna.html"]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        old = tmp / "old"
        old.mkdir()
        tar = subprocess.run(["git", "-C", str(REPO), "archive", "v1.7.0", "src/wgctl", "share", "templates"],
                             check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(old)], input=tar, check=True)
        root = tmp / "root"
        h = Hub(root, "en")
        h.env.update(WGCTL_SHARE=str(old / "share"), WGCTL_CF_FAKE="1", WGCTL_ALLOW_NOTTY="1")

        def run(*a, input=None):
            r = subprocess.run([sys.executable, "-I", str(old / "src/wgctl"), *a], env=h.env, input=input,
                               capture_output=True, text=True)
            if r.returncode:
                sys.exit(f"wgctl {' '.join(a)}: {r.stdout}{r.stderr}")

        run("init", "--yes", "--domain", "example.org", "--public-ip", "198.51.100.7", "--language", "en",
            "--brand", "Test VPN", "--timezone", "Europe/Kyiv")
        run("location", "add", "home", "--title", "Home", "--networks", "192.168.1.0/24")
        run("location", "add", "office", "--title", "Office", "--networks", "10.20.0.0/24")
        for n, url in (("auth", "http://127.0.0.1:9091"), ("nas", "http://192.168.1.10:5000"),
                       ("photos", "http://192.168.1.11:2342"), ("wiki", "http://10.20.0.5:3000"),
                       ("diego", "http://127.0.0.1:8800"), ("bot", "http://127.0.0.1:8801"),
                       ("blog", "http://127.0.0.1:8802"), ("api", "http://127.0.0.1:8803")):
            run("site", "add", n, url)
        run("site", "add", "ext", "https://api.example.net", "--external")
        for u, extra in (("oleksandr", ["--role", "admin"]), ("mg5", ["--groups", "diego"]),
                         ("anna", ["--role", "viewer", "--groups", "editors"]), ("guest", [])):
            run("sso", "user", "add", u, "--password-stdin", *extra, input="correct horse battery\n")
        run("sso", "user", "set", "guest", "--disabled", "on")
        run("site", "set", "wiki", "--sso", "on")                                   # everyone who signed in
        run("site", "set", "photos", "--sso", "on", "--sso-allow", "anna,group:editors")
        run("site", "set", "diego", "--sso", "on", "--sso-allow", "group:diego,oleksandr")
        run("site", "set", "bot", "--sso", "on", "--sso-allow", "group:admin")
        run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
        run("site", "set", "blog", "--public", "on")
        run("site", "set", "blog", "--sso", "on")
        run("site", "set", "api", "--public", "on")
        run("site", "set", "api", "--home", "off")
        run("add", "laptop", "--sites", "*", "--admin")
        run("set", "laptop", "--owner", "oleksandr")
        run("add", "mg5-pc", "--sites", "diego")
        run("set", "mg5-pc", "--owner", "mg5")
        run("add", "anna-phone", "--sites", "nas,photos,wiki")
        run("set", "anna-phone", "--owner", "anna")
        run("add", "guest-tab", "--hours", "4", "--sites", "photos")
        run("location", "set", "office", "--sites", "wiki,nas")
        nft = (old / "templates/nftables.conf.in").read_text()
        for k, v in {"@WAN@": "eth0", "@CLIENTS@": "10.77.0.10-10.77.0.254", "@LOCATIONS@": "10.77.0.2-10.77.0.9",
                     "@SSH_PORT@": "22", "@WG_PORT@": "51820", "@IFACE@": "wg0"}.items():
            nft = nft.replace(k, v)
        (root / "etc/nftables.conf").write_text(nft)
        run("tcp", "setup", "-y")
        run("tcp", "add", "pg", "192.168.1.20:5432", "--port", "2301")
        run("tcp", "allow", "pg", "laptop")
        run("sso", "portal", "on")
        for f in KEEP:
            dst = HERE / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            text = (root / f).read_text().replace(str(root), "@ROOT@")
            # random keys from the fake `wg` of the tests; mark them so nobody mistakes them for real ones
            text = re.sub(r"(PrivateKey = |PresharedKey = |\"psk\": \")[A-Za-z0-9+/]{43}=", lambda m: m.group(1) + "TEST" + "0" * 39 + "=", text)
            dst.write_text(text)
            print(dst.relative_to(REPO))


if __name__ == "__main__":
    main()

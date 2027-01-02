#!/usr/bin/env python3
"""Render panel pages with demo data into PNG files (for docs/img and visual checks).

Usage: python3 tools/screenshots.py OUT_DIR [--lang en|uk] [--dark] [--mobile] [page ...]
       python3 tools/screenshots.py docs/img --docs        the set the README and the guides show (light, English)
Pages: a name from PAGES (overview, access, site, login, ...) or a path such as /c/olena-mac.
Needs Playwright with Chromium (--browser PATH for a Chromium of your own). Everything runs in a temporary root
with made-up demo data; nothing touches the system and nothing from a real hub gets in.
"""
import argparse
import datetime as dt
import functools
import http.server
import json
import math
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from conftest import Client, Hub, Panel, _init  # noqa: E402

PAGES = {"overview": "/", "access": "/access", "site": "/s/wiki", "login": "/login", "keys": "/keys",
         "key": "/c/olena-mac", "sites": "/sites", "services": "/services", "locations": "/locations",
         "location": "/l/home", "device": "/l/home/studio-mac", "users": "/users", "user": "/users/ira", "new": "/new", "settings": "/settings"}
PUBLIC = {"/login"}                                    # shown signed out

# the set for the documentation: (file, page, phone). "home" is the page the users see, drawn from the generated file
DOCS = [("overview", "overview", False), ("keys", "keys", False), ("location", "location", False), ("sites", "sites", False),
        ("access", "access", False), ("activity", "/activity?range=7d", False), ("mobile", "overview", True)]


def demo(hub, empty=False):
    if empty:
        return
    hub.env["WGCTL_CF_FAKE"] = "1"                     # Cloudflare calls are faked: a public site without a token
    hub.run("location", "add", "home", "--title", "Home", "--networks", "192.168.1.0/24")
    hub.run("location", "add", "office", "--title", "Office", "--networks", "10.20.0.0/24")
    hub.run("site", "add", "auth", "http://127.0.0.1:9091")
    for name, url in (("nas", "http://192.168.1.10:5000"), ("photos", "http://192.168.1.11:2342"),
                      ("ha", "http://192.168.1.12:8123"), ("wiki", "http://10.20.0.5:3000"),
                      ("grafana", "http://10.20.0.6:3000"), ("blog", "http://192.168.1.13:8080")):
        hub.run("site", "add", name, url)
    hub.run("site", "set", "nas", "--note", "Synology: files and backups")
    hub.run("site", "set", "wiki", "--note", "Team notes")
    for u, extra in (("olena", ["--role", "admin", "--display", "Olena"]), ("taras", ["--display", "Taras"]),
                     ("ira", ["--role", "viewer", "--groups", "family", "--display", "Ira"])):
        hub.run("sso", "user", "add", u, "--password-stdin", *extra, input="Demo-password-only-7\n")
    hub.run("site", "set", "wiki", "--sso", "on", "--sso-groups", "editors")
    hub.run("site", "revoke", "wiki", "*")
    hub.run("site", "grant", "wiki", "olena", "--role", "admin", "--groups", "editors")
    hub.run("site", "grant", "wiki", "group:family", "--role", "user")
    hub.run("site", "set", "grafana", "--sso", "on", "--sso-roles", "admin,viewer")
    hub.run("site", "revoke", "grafana", "*")
    hub.run("site", "grant", "grafana", "olena", "--role", "admin")
    hub.run("site", "grant", "grafana", "ira", "--role", "viewer")
    hub.run("cloudflare", "--zone", "0123456789abcdef0123456789abcdef")
    hub.run("site", "set", "blog", "--public", "on")
    hub.run("add", "olena-mac", "--sites", "*", "--admin")
    hub.run("set", "olena-mac", "--owners", "olena")
    hub.run("add", "work-laptop", "--sites", "nas,wiki,grafana,blog")
    hub.run("add", "family-tablet", "--sites", "nas,photos,ha")
    hub.run("set", "family-tablet", "--owners", "taras,ira")
    hub.run("add", "guest", "--hours", "4", "--sites", "photos")
    hub.run("location", "device-add", "home", "studio-mac", "--title", "Studio Mac", "--ip", "192.168.1.20", "--sites", "nas,photos", "--pinned")
    with open(hub.root / "dump", "a") as f:
        for i, (name, loc) in enumerate(hub.state()["locations"].items()):
            f.write("\t".join([loc["pubkey"], "psk", f"192.0.2.{10 + i}:13231", "10.77.0.0/32",
                               str(int(time.time()) - 20), "50000000", "90000000", "25"]) + "\n")
    sp = hub.root / "etc/wgctl/state.json"
    st = json.loads(sp.read_text())
    for i, s in enumerate(st["sites"].values()):
        s["health"] = {"ok": True, "ms": 8 + 5 * i, "ts": int(time.time())}
    sp.write_text(json.dumps(st))
    hub.set_online("olena-mac", "203.0.113.20:51000")
    hub.set_online("family-tablet", "198.51.100.30:42000", age=70)


def demo_life(hub):
    """A month in the life of the demo hub: traffic, checks, visits, a backup. Written straight into the history."""
    rnd, now = random.Random(7), int(time.time())
    hub.run("monitor")                                 # makes the databases
    day = lambda ts: .15 + max(0, math.sin((time.localtime(ts).tm_hour - 6) / 18 * math.pi))      # quiet nights
    st = hub.state()
    people = {"olena-mac": (("nas", 9), ("wiki", 14), ("grafana", 6), ("photos", 4), ("ha", 5)), "work-laptop": (("wiki", 11), ("grafana", 8), ("nas", 3)),
              "family-tablet": (("photos", 9), ("ha", 12), ("nas", 2)), "home": (("ha", 6), ("photos", 3))}
    account = {"olena-mac": "olena", "work-laptop": "olena", "family-tablet": "ira"}
    sso = {n for n, s in st["sites"].items() if s.get("sso")}
    m, h, act, acth = [], [], {}, {}
    for keys, base in (([f"rx:{k}" for k in st["clients"]], 60e3), ([f"tx:{k}" for k in st["clients"]], 400e3), ([f"ms:{s}" for s in st["sites"]], 18)):
        for k in keys:
            own = base * rnd.uniform(.5, 1.6)
            for i in range(1, 2880):
                ts = now // 60 * 60 - i * 60
                m.append((ts, k, own * rnd.uniform(.7, 1.3) * (1 if k[:2] == "ms" else day(ts))))
            for i in range(48, 720):
                ts = now // 3600 * 3600 - i * 3600
                v = own * rnd.uniform(.8, 1.2) * (1 if k[:2] == "ms" else day(ts))
                h.append((ts, k, v, v * .6, v * 1.7, v * 60, 60))
    for k in [f"on:{c}" for c in st["clients"]] + [f"up:{s}" for s in st["sites"]] + [f"loc:{x}" for x in st["locations"]]:
        up = lambda ts: 1 if k[:3] != "on:" or rnd.random() < day(ts) else 0
        m += [(now // 60 * 60 - i * 60, k, up(now - i * 60)) for i in range(1, 2880)]
        h += [(now // 3600 * 3600 - i * 3600, k, v, v, v, v * 60, 60) for i in range(48, 720) for v in (up(now - i * 3600),)]
    for i in range(0, 60 * 24):
        ts = now - i * 3600
        t = dt.datetime.fromtimestamp(ts)
        for who, sites in people.items():
            for site, often in sites:
                n = int(often * day(ts) * rnd.uniform(0, 3) * (.5 if t.weekday() > 4 else 1))
                if not n:
                    continue
                usr = account.get(who, "") if site in sso else ""
                row = [n, 0, n * rnd.randint(8000, 60000), ts - 600, ts]
                for table, key in ((acth, (t.date().isoformat(), t.hour, site, who, usr)), (act, (t.date().isoformat(), site, who, usr))):
                    was = table.setdefault(key, [0, 0, 0, ts, ts])
                    was[:] = [was[0] + n, 0, was[2] + row[2], min(was[3], row[3]), max(was[4], ts)]
    db = sqlite3.connect(hub.root / "var/lib/wgctl/history.db")
    with db:
        db.executemany("INSERT OR REPLACE INTO m (ts, k, v) VALUES (?, ?, ?)", m)
        db.executemany("INSERT OR REPLACE INTO h (ts, k, avg, min, max, sum, n) VALUES (?, ?, ?, ?, ?, ?, ?)", h)
        db.executemany("INSERT OR REPLACE INTO act VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [(*k, *v) for k, v in act.items()])
        db.executemany("INSERT OR REPLACE INTO acth VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [(*k, *v) for k, v in acth.items()])
    db.close()
    for path, text in (("etc/apt/apt.conf.d/20auto-upgrades", 'APT::Periodic::Unattended-Upgrade "1";\n'),
                       ("etc/wgctl/backup-recipient.txt", "age1demo\n"), ("var/lib/wgctl/backup.json", json.dumps({"last_ok": now - 36000, "last_size": 480000})),
                       ("var/log/caddy/wgctl-access.log", "")):
        f = hub.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    crt = hub.root / "var/lib/caddy/.local/share/caddy/certificates/demo/wildcard_.example.org"
    crt.mkdir(parents=True, exist_ok=True)
    if shutil.which("openssl"):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "74", "-subj", "/CN=example.org",
                        "-keyout", os.devnull, "-out", str(crt / "wildcard_.example.org.crt")], check=True, capture_output=True)


def demo_nets(hub):
    """Two networks with rules; what nftables would say about their traffic comes from a file."""
    hub.run("add", "olena-phone", "--sites", "nas,photos")
    hub.set_online("olena-phone", "198.51.100.31:42100", age=40)
    hub.set_online("work-laptop", "198.51.100.32:42200", age=40)
    (hub.root / "etc/nftables.conf").write_text((Path(__file__).resolve().parent.parent / "templates/nftables.conf.in").read_text())
    hub.env["WGCTL_ALLOW_NOTTY"] = "1"
    hub.run("net", "setup", "-y")
    hub.run("net", "add", "home-office", "--title", "Home and office", "--members", "olena-mac,work-laptop,home,office")
    hub.run("net", "add", "family", "--title", "Family", "--members", "olena-phone,family-tablet,home")
    for a in (("home-office", "olena-mac", "home", "--ports", "any"), ("home-office", "olena-mac", "office", "--ports", "ssh,rdp"), ("home-office", "work-laptop", "office", "--ports", "files"),
              ("family", "*", "home", "--ports", "web"), ("family", "olena-phone", "family-tablet", "--ports", "files", "--both")):
        hub.run("net", "rule", *a)
    for who in ("olena-mac", "work-laptop", "olena-phone", "family-tablet", "home", "office"):
        hub.run("net", "done", who)
    nft_file(hub, 1)
    hub.run("monitor")


def nft_file(hub, n):
    """n seconds of traffic by the rules 1-5."""
    ip = {k: v["ip"] for k, v in hub.state()["clients"].items()}
    tried = {"elem": {"val": {"concat": [ip["family-tablet"], ip["olena-phone"], "tcp", 22]}, "expires": 86400 - 300, "counter": {"packets": 3, "bytes": 180}}}
    f = hub.root / "nft.json"
    new = f.with_name("nft.new")
    new.write_text(json.dumps({"nftables": [{"counter": {"name": f"wgctl_r{i}{d}", "bytes": int(n * v)}} for i, both in
                                            enumerate(((90e3, 2.4e6), (30e3, 410e3), (700e3, 60e3), (20e3, 950e3), (5e3, 120e3)), 1) for d, v in zip("ab", both)]
                                           + [{"set": {"name": "wgctl_denied", "elem": [tried]}}]}))
    new.replace(f)
    hub.env["WGCTL_NFT_JSON"] = str(f)


def run_traffic(hub, stop):
    """Counters that grow while the pictures are taken, so the map and the tables show live speeds."""
    dump, rnd, t = hub.root / "dump", random.Random(3), time.time()
    while not stop.wait(.5):
        nft_file(hub, 2 + time.time() - t)
        rows = [ln.split("\t") for ln in dump.read_text().splitlines()]
        for r in rows:
            if len(r) > 6 and r[4] not in ("0", "(none)") and r[6].isdigit():
                r[4] = str(int(time.time()) - 20)
                r[5], r[6] = str(int(r[5]) + rnd.randint(20_000, 90_000)), str(int(r[6]) + rnd.randint(200_000, 900_000))
        new = dump.with_name("dump.new")
        new.write_text("\n".join("\t".join(r) for r in rows) + "\n")
        new.replace(dump)


def demo_home(hub):
    """The home page of the user olena, as the hub writes it, in a folder a plain web server can show."""
    hub.env["WGCTL_CF_FAKE"] = "1"
    hub.run("sso", "portal", "on")
    hub.run("sso", "portal", "--festive", "off")
    web = hub.root / "web"
    web.mkdir()
    shutil.copy(hub.root / "var/lib/wgctl/portal/u/olena.html", web / "index.html")
    shutil.copytree(Path(__file__).resolve().parent.parent / "share/static/fonts", web / "f")
    return web


def shoot_home(browser, web, out, scale):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(web)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    pg = browser.new_page(viewport={"width": 1280, "height": 700}, device_scale_factor=scale, color_scheme="light")
    pg.goto(f"http://127.0.0.1:{srv.server_port}/")
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(out / "home.png"), full_page=True)
    print(out / "home.png")
    pg.close()
    srv.shutdown()


def demo_passkeys(panel):
    """Two sign-in keys (a Touch ID passkey and a YubiKey) for the panel's own account, so the sign-in page offers
    "Sign in with a key". Made by the tests' software authenticator; needs python3-cryptography."""
    try:
        from softkey import SoftKey, b64u
    except ImportError:
        return
    m, auth_file = panel.mod, panel.hub.root / "etc/vpnadmin/auth.json"
    auth = json.loads(auth_file.read_text())
    for alg, name in ((-7, "MacBook Touch ID"), (-8, "YubiKey 5C")):
        key = SoftKey(alg, m["RP_ID"], panel.origin)
        ch = b"c" * 32
        r = key.create(b64u(ch))
        rec = m["wa_register"](ch, m["unb64u"](r["cdj"]), m["unb64u"](r["ao"]))
        rec.update(name=name, added=int(time.time()) - 86400 * 12, used=int(time.time()) - 3600)
        auth.setdefault("webauthn", []).append(rec)
    auth["backup"] = m["make_backup_codes"]()[1]
    auth_file.write_text(json.dumps(auth))


def shoot(browser, panel, c, out, pages, dark, mobile, scale, height, wait=400):
    # a cut keeps the viewport as tall as the picture: the sticky side menu reaches its bottom and the phone's
    # floating button sits at the bottom edge instead of over the middle
    vp = {"width": 390, "height": height or 844} if mobile else {"width": 1280, "height": height or 900}
    name, value = c.cookie.split("=", 1)
    made = []
    for signed_in in (True, False):
        todo = [(f, p) for f, p in pages if (PAGES.get(p, p) in PUBLIC) != signed_in]
        if not todo:
            continue
        ctx = browser.new_context(viewport=vp, device_scale_factor=scale, color_scheme="dark" if dark else "light", reduced_motion="reduce",
                                  extra_http_headers={"X-Forwarded-For": c.ip})
        if signed_in:
            ctx.add_cookies([{"name": name, "value": value, "url": panel.origin}])
        if dark:                                       # the panel is light unless dark is chosen in it
            ctx.add_init_script("try{localStorage.setItem('vpnadmin-theme','dark')}catch(e){}")
        pg = ctx.new_page()
        for fname, p in todo:
            pg.goto(panel.origin + PAGES.get(p, p))
            pg.wait_for_timeout(wait)
            f = out / f"{fname}.png"
            full = pg.evaluate("document.documentElement.scrollHeight")
            if height and full > height:
                pg.screenshot(path=str(f), full_page=True, clip={"x": 0, "y": 0, "width": vp["width"], "height": height})
            else:
                pg.screenshot(path=str(f), full_page=True)
            made.append(f)
            print(f)
        ctx.close()
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--dark", action="store_true")
    ap.add_argument("--mobile", action="store_true")
    ap.add_argument("--docs", action="store_true", help="the set for the README and the guides")
    ap.add_argument("--empty", action="store_true", help="fresh hub: shows the first-steps wizard")
    ap.add_argument("--brand", default="Demo VPN")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--height", type=int, help="cut the page at this height (CSS pixels)")
    ap.add_argument("--browser", help="path to a Chromium binary instead of Playwright's own")
    ap.add_argument("pages", nargs="*")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        hub = Hub(Path(tmp), a.lang)
        _init(hub, a.lang)
        cf = hub.root / "etc/wgctl/config.toml"
        cf.write_text(cf.read_text().replace('brand = "Test VPN"', f'brand = "{a.brand}"'))
        demo(hub, a.empty)
        web = None
        if a.docs:
            demo_life(hub)
            demo_nets(hub)
            web = demo_home(hub)
        if a.empty:
            hub.run("add", "admin-phone", "--admin")
        stop = threading.Event()
        if a.docs:
            threading.Thread(target=run_traffic, args=(hub, stop), daemon=True).start()
        panel = Panel(hub)
        try:
            demo_passkeys(panel)
            c = Client(panel)
            c.login()
            with sync_playwright() as pw:
                b = pw.chromium.launch(**({"executable_path": a.browser} if a.browser else {}))
                if a.docs:
                    for mobile in (False, True):
                        shoot(b, panel, c, out, [(f, p) for f, p, m in DOCS if m == mobile], False, mobile, 1, 1500 if mobile else 1040, 3500)
                    shoot_home(b, web, out, 1)
                else:
                    sel = [(p.strip("/").replace("/", "_") or "root", p) for p in a.pages or PAGES]
                    shoot(b, panel, c, out, sel, a.dark, a.mobile, a.scale, a.height)
                b.close()
        finally:
            stop.set()
            panel.stop()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render panel pages with demo data into PNG files (for docs/img and visual checks).

Usage: python3 tools/screenshots.py OUT_DIR [--lang en|uk] [--dark] [--mobile] [page ...]
       python3 tools/screenshots.py docs/img --docs        the set the README shows, light and dark
Pages: a name from PAGES (overview, access, site, login, ...) or a path such as /c/olena-mac.
Needs Playwright with Chromium (--browser PATH for a Chromium of your own). Everything runs in a temporary root
with made-up demo data; nothing touches the system and nothing from a real hub gets in.
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from conftest import Client, Hub, Panel, _init  # noqa: E402

PAGES = {"overview": "/", "access": "/access", "site": "/s/wiki", "login": "/login", "keys": "/keys",
         "key": "/c/olena-mac", "sites": "/sites", "services": "/services", "locations": "/locations",
         "location": "/l/home", "device": "/l/home/studio-mac", "users": "/users", "user": "/users/ira", "new": "/new", "settings": "/settings"}
PUBLIC = {"/login"}                                    # shown signed out

# the README set: (file, page, dark, mobile)
DOCS = [("overview", "overview", False, False), ("overview-dark", "overview", True, False),
        ("access", "access", False, False), ("access-dark", "access", True, False),
        ("site", "site", False, False), ("site-dark", "site", True, False),
        ("login", "login", False, False), ("login-dark", "login", True, False),
        ("mobile", "overview", False, True), ("mobile-dark", "overview", True, True)]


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
        hub.run("sso", "user", "add", u, "--password-stdin", *extra, input="demo password only\n")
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
    auth_file.write_text(json.dumps(auth))


def shoot(browser, panel, c, out, pages, dark, mobile, scale, height):
    # a cut keeps the viewport as tall as the picture: the sticky side menu reaches its bottom and the phone's
    # floating button sits at the bottom edge instead of over the middle
    vp = {"width": 390, "height": height or 844} if mobile else {"width": 1280, "height": height or 900}
    name, value = c.cookie.split("=", 1)
    made = []
    for signed_in in (True, False):
        todo = [(f, p) for f, p in pages if (PAGES.get(p, p) in PUBLIC) != signed_in]
        if not todo:
            continue
        ctx = browser.new_context(viewport=vp, device_scale_factor=scale, color_scheme="dark" if dark else "light",
                                  extra_http_headers={"X-Forwarded-For": c.ip})
        if signed_in:
            ctx.add_cookies([{"name": name, "value": value, "url": panel.origin}])
        if dark:                                       # the panel is light unless dark is chosen in it
            ctx.add_init_script("try{localStorage.setItem('vpnadmin-theme','dark')}catch(e){}")
        pg = ctx.new_page()
        for fname, p in todo:
            pg.goto(panel.origin + PAGES.get(p, p))
            pg.wait_for_timeout(400)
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
    ap.add_argument("--docs", action="store_true", help="the README set (light and dark, desktop and phone), 1x")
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
        if a.empty:
            hub.run("add", "admin-phone", "--admin")
        panel = Panel(hub)
        try:
            demo_passkeys(panel)
            c = Client(panel)
            c.login()
            with sync_playwright() as pw:
                b = pw.chromium.launch(**({"executable_path": a.browser} if a.browser else {}))
                if a.docs:
                    for dark in (False, True):
                        for mobile in (False, True):
                            sel = [(f, p) for f, p, d, m in DOCS if d == dark and m == mobile]
                            shoot(b, panel, c, out, sel, dark, mobile, 1, 1500 if mobile else 1040)
                else:
                    sel = [(p.strip("/").replace("/", "_") or "root", p) for p in a.pages or PAGES]
                    shoot(b, panel, c, out, sel, a.dark, a.mobile, a.scale, a.height)
                b.close()
        finally:
            panel.stop()


if __name__ == "__main__":
    main()

"""The Activity page's data: who uses which site, by hours and days, people behind keys, the filters."""
import json
import re
import sqlite3
import time
from datetime import datetime, timedelta


def ready(hub):
    hub.run("add", "olena-pc")
    hub.run("add", "phone")
    hub.run("location", "add", "office", "--networks", "192.168.20.0/24")
    hub.run("sso", "user", "add", "olena", "--role", "user")
    hub.run("set", "olena-pc", "--owners", "olena")
    hub.run("site", "add", "nas", "http://127.0.0.1:5000")
    hub.run("site", "add", "wiki", "http://127.0.0.1:5001")
    hub.run("site", "set", "wiki", "--sso", "on")
    hub.run("set", "phone", "--sites", "nas,wiki")
    return hub


def log_of(hub, rows):
    """rows: (seconds ago, site, address, status, SSO user or None)"""
    dom = re.search(r'domain = "([^"]+)"', hub.read("/etc/wgctl/config.toml")).group(1)
    acc = hub.root / "var/log/caddy/wgctl-access.log"
    acc.parent.mkdir(parents=True, exist_ok=True)
    with open(acc, "a") as f:
        for ago, site, ip, status, usr in rows:
            f.write(json.dumps({"ts": time.time() - ago, "status": status, "size": 10, **({"sso_user": usr} if usr is not None else {}),
                                "request": {"host": f"{site}.{dom}", "client_ip": ip, "uri": "/x", "headers": {"Remote-User": ["evil"]}}}) + "\n")
    hub.run("monitor")


def act(hub, *args):
    return json.loads(hub.run("activity", *args, "--json").stdout)


def test_people_keys_and_filters(hub_en):
    h = ready(hub_en)
    ip = {n: c["ip"] for n, c in h.state()["clients"].items()}
    office = h.state()["locations"]["office"]["ip"]
    log_of(h, [(60, "nas", ip["olena-pc"], 200, None), (60, "nas", ip["phone"], 200, "olena"), (50, "wiki", office, 200, "olena"),
               (40, "wiki", office, 200, ""), (30, "wiki", office, 200, "../x"), (20, "nas", ip["phone"], 403, None), (20, "nas", "10.99.0.9", 403, None)])
    for rng in ("24h", "7d", "1y"):
        r = act(h, "--range", rng)
        cells = {(c["who"], c["usr"], c["site"]): c for c in r["cells"]}
        assert cells["olena-pc", "", "nas"]["n"] == 1, "a key stays a key, also when it has one owner"
        assert ("phone", "olena", "nas") not in cells, "a name on a site without SSO is not trusted"
        assert cells["office", "olena", "wiki"]["n"] == 1 and cells["office", "", "wiki"]["n"] == 2
        assert cells["phone", "", "nas"]["denied"] == 1
        assert r["people"]["olena-pc"]["kind"] == "client" and r["people"]["10.99.0.9"]["kind"] == "ip"
        assert (r["total"]["keys"], r["total"]["users"]) == (4, 1)
        assert r["total"]["n"] == 7 == sum(x[1] for x in r["series"]) and r["total"]["denied"] == 2
        assert "evil" not in json.dumps(r)
    assert len(act(h, "--range", "24h")["series"]) == 24 and len(act(h, "--range", "1y")["series"]) == 53
    n = lambda *a: act(h, *a)["total"]["n"]
    assert n("--who", "u:olena") == 1 and n("--who", "phone") == 2 and n("--who", "office") == 3 and n("--site", "nas") == 4
    assert n("--place", "office") == 3 and n("--place", "keys") == 3 and n("--place", "web") == 0
    assert n("--who", "' OR 1=1 --") == 0
    assert sum(map(sum, act(h)["heat"])) == 7
    v = act(h, "--site", "wiki")["recent"]
    assert {(x["who"], x["usr"], x["n"]) for x in v} == {("office", "olena", 1), ("office", "", 2)}


def test_visits_join_over_hours(hub_en):
    h = ready(hub_en)
    ip = h.state()["clients"]["phone"]["ip"]
    log_of(h, [(9000 - i * 600, "nas", ip, 200, None) for i in range(6)] + [(600, "nas", ip, 200, None)])
    v = act(h)["recent"]
    assert [x["n"] for x in v] == [1, 6] and 2900 < v[1]["to"] - v[1]["from"] < 3100


def test_comparison_only_with_data(hub_en):
    h = ready(hub_en)
    log_of(h, [(60, "nas", h.state()["clients"]["phone"]["ip"], 200, None)])
    assert act(h)["prev"] is None, "nothing to compare with yet"
    db = sqlite3.connect(h.root / "var/lib/wgctl/history.db")
    day = lambda n: (datetime.now() - timedelta(days=n)).date().isoformat()
    db.executemany("INSERT INTO act VALUES (?, 'nas', 'phone', '', 5, 1, 0, 1, 1)", [(day(9),), (day(20),)])
    db.commit()
    db.close()
    assert act(h)["prev"]["n"] == 5 and act(h, "--range", "30d")["total"]["n"] == 11


def test_only_the_portal_names_the_user(hub_en, tmp_path):
    """The name goes to the log after the portal's answer, and only where Caddy knows how."""
    h = ready(hub_en)
    assert "log_append" not in h.read("/etc/caddy/wgctl.caddy"), "the fake caddy has no such module"
    new = tmp_path / "caddy"
    new.write_text("#!/bin/sh\n[ \"$1\" = list-modules ] && echo http.handlers.log_append\nexit 0\n")
    new.chmod(0o755)
    h.env["WGCTL_CADDY_BIN"] = str(new)
    h.run("render")
    t = h.read("/etc/caddy/wgctl.caddy")
    wiki = t[t.index("@site_wiki "):]
    assert wiki.index("request_header -Remote-User") < wiki.index("forward_auth") < wiki.index("log_append sso_user {http.request.header.Remote-User}")
    assert t.count("log_append") == 1

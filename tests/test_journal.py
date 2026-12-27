"""The journal: everything that happens on the hub, with filters, pages and nothing secret in it."""
import csv
import io
import json
import re
import socket
import sqlite3
import time

from conftest import PASSWORD, Agent, Client


def page(h, *args):
    return json.loads(h.run("log", "--json", "--page", "1", "-n", "50", *args).stdout)


def texts(h, *args):
    return [x["text"] for x in page(h, *args)["items"]]


def db(h):
    return sqlite3.connect(h.root / "var/lib/wgctl/journal.db")


def test_every_change_is_recorded(hub_en):
    h = hub_en
    h.run("add", "phone", "--phone", "+15551234567")
    h.run("set", "phone", "--note", "Pocket", "--phone", "+15557654321")
    h.run("config", "--brand", "My VPN")
    h.run("conf", "phone")
    r = page(h)
    got = {x["cmd"].split(" --")[0]: x for x in r["items"]}
    assert set(got) >= {"wgctl add phone", "wgctl set phone", "wgctl config", "wgctl conf phone"}
    assert got["wgctl set phone"]["objs"] == ["c/phone"] and got["wgctl conf phone"]["cat"] == "security"
    assert all(x["src"] == "ssh" for x in r["items"] if x["cmd"])
    assert "555" not in json.dumps(r), "phone numbers stay out of the journal"
    n = r["total"]
    for read in (["list"], ["status"], ["config", "--json"], ["log"], ["show", "phone"], ["site", "list"], ["sso", "--json"], ["notify", "show"], ["backup", "status"]):
        h.run(*read)
    assert page(h)["total"] == n, "looking changes nothing"


def test_failed_action_is_recorded(hub_en):
    h = hub_en
    r = h.run("set", "nobody", "--note", "x", ok=False)
    assert r.returncode
    x = page(h)["items"][0]
    assert x["level"] == "warning" and x["text"].startswith("Not done") and "nobody" in x["text"]
    h.run("add", "phone")
    h.run("set", "phone", "--pho", "+1555", ok=False)
    x = page(h)["items"][0]
    assert x["text"].startswith("Not done") and "1555" not in json.dumps(x), "neither the command nor the error shows a phone number"


def test_filters(hub_en):
    h = hub_en
    h.run("add", "phone")
    h.run("add", "phone2")
    h.run("site", "add", "nas", "http://127.0.0.1:5000")
    h.run("grant", "phone", "nas")
    with db(h) as d:
        d.execute("INSERT INTO j (ts, cat, lvl, src, who, ip, text, low, cmd) VALUES (?, 'security', 0, 'sso', 'Olha', '203.0.113.9', "
                  "'Старий ВХІД 100%', 'старий вхід 100% olha 203.0.113.9', '')", (int(time.time()) - 5 * 86400,))
    assert all("phone2" not in t for t in texts(h, "--client", "c/phone")) and texts(h, "--client", "c/phone")
    assert any("phone2" in t for t in texts(h, "--client", "phone")), "a bare word is a part of the name"
    assert texts(h, "--client", "s/nas")
    assert texts(h, "--ip", "203.0.113.9") == ["Старий ВХІД 100%"] == texts(h, "--src", "sso") == texts(h, "--level", "critical", "--find", "вхід")
    assert not texts(h, "--ip", "203.0.113.90") and not texts(h, "--ip", "203.0.113")
    assert texts(h, "--find", "0% старий") == ["Старий ВХІД 100%"] and not texts(h, "--find", "1_0%")
    today = time.strftime("%Y-%m-%d")
    assert "Старий ВХІД 100%" not in texts(h, "--from", today) and texts(h, "--from", today)
    assert texts(h, "--to", time.strftime("%Y-%m-%d", time.localtime(time.time() - 2 * 86400))) == ["Старий ВХІД 100%"]
    r = page(h, "--cat", "security")
    assert r["total"] == r["cats"]["security"] < sum(r["cats"].values())
    assert h.run("log", "--from", "yesterday", ok=False).returncode


def test_pages_have_every_event_once(hub_en):
    h = hub_en
    h.run("log")
    with db(h) as d:
        d.executemany("INSERT INTO j (ts, cat, lvl, src, who, ip, text, low, cmd) VALUES (?, 'info', 2, 'hub', '', '', ?, '', '')",
                      [(1700000000 + i // 7, f"e{i}") for i in range(103)])
    total, seen = page(h)["total"], []
    for p in range(1, 9):
        r = json.loads(h.run("log", "--json", "--page", str(p), "-n", "25").stdout)
        if r["page"] == p:
            seen += [x["id"] for x in r["items"]]
    assert len(seen) == len(set(seen)) == total
    assert json.loads(h.run("log", "--json", "--page", "999", "-n", "25").stdout)["page"] == -(-total // 25), "past the end is the last page"


def test_old_text_log_is_taken_over(hub_en):
    h = hub_en
    h.run("add", "phone")
    log = h.root / "var/log/wgctl.log"
    for f in (h.root / "var/lib/wgctl").glob("journal.db*"):
        f.rename(f.with_name("old-" + f.name))
    log.write_text("2026-01-02 03:04 EVENT:connect Connected: phone (UA, 203.0.113.7)\n2026-01-02 03:05 service line\nbroken\n")
    r = page(h)
    assert [(x["ts"], x["cat"], x["ip"], x["objs"]) for x in r["items"]] == [("2026-01-02 03:04", "connect", "203.0.113.7", ["c/phone"])]
    assert oct((h.root / "var/lib/wgctl/journal.db").stat().st_mode & 0o777) == "0o600"


def test_broken_journal_does_not_stop_the_action(hub_en):
    h = hub_en
    h.run("add", "phone")
    (h.root / "var/lib/wgctl/journal.db").write_bytes(b"not a database" * 100)
    h.run("disable", "phone")
    h.run("monitor")
    assert h.state()["clients"]["phone"]["status"] == "disabled"
    assert any("phone" in x for x in texts(h)) and (h.root / "var/lib/wgctl/journal.db.broken").exists(), "made again from the text log"


def test_visits_and_refusals(hub_en):
    h = hub_en
    h.run("add", "phone")
    h.run("site", "add", "nas", "http://127.0.0.1:5000")
    ip, t = h.state()["clients"]["phone"]["ip"], int(time.time()) - 7200
    acc = h.root / "var/log/caddy/wgctl-access.log"
    acc.parent.mkdir(parents=True, exist_ok=True)
    line = lambda ts, status=200: json.dumps({"ts": ts, "status": status, "size": 1, "request": {"host": "nas.example.org", "client_ip": ip, "uri": "/secret?token=1"}}) + "\n"
    dom = re.search(r'domain = "([^"]+)"', h.read("/etc/wgctl/config.toml")).group(1)
    fix = lambda s: s.replace("nas.example.org", "nas." + dom)
    acc.write_text(fix("".join(line(t + i) for i in range(50)) + line(t + 4000) + line(t + 10, 403)))
    h.run("monitor")
    got = texts(h, "--client", "s/nas", "--src", "client")
    assert sum("opened" in x for x in got) == 2 and sum("refused" in x for x in got) == 1
    assert "token" not in json.dumps(page(h))
    with open(acc, "a") as f:
        f.write(fix(line(t + 4100)))
    h.run("monitor")
    assert sum("opened" in x for x in texts(h, "--client", "s/nas", "--src", "client")) == 2, "the same visit goes on"


def test_sso_and_ssh_sign_ins(hub_en, tmp_path):
    h = hub_en
    a = h.root / "var/lib/authelia"
    a.mkdir(parents=True)
    with sqlite3.connect(a / "db.sqlite3") as d:
        d.execute("CREATE TABLE authentication_logs (id INTEGER PRIMARY KEY, time TIMESTAMP, successful BOOLEAN, banned BOOLEAN, username VARCHAR, auth_type VARCHAR, remote_ip VARCHAR)")
        add = lambda ok, u: d.execute("INSERT INTO authentication_logs (time, successful, banned, username, auth_type, remote_ip) VALUES (?, ?, 0, ?, '1FA', '10.77.0.51')",
                                      (time.strftime("%Y-%m-%d %H:%M:%S+00:00", time.gmtime()), ok, u))
        add(1, "before")
    fake = tmp_path / "journalctl"
    fake.write_text("#!/bin/sh\nfor a in \"$@\"; do case $a in --cursor-file=*) : > \"${a#*=}\";; esac; done\n"
                    "echo '{\"MESSAGE\":\"Accepted publickey for root from 203.0.113.5 port 5 ssh2\",\"__REALTIME_TIMESTAMP\":\"1767000000000000\"}'\n"
                    "for i in 1 2 3; do echo '{\"MESSAGE\":\"Failed password for invalid user admin from 192.0.2.7 port 1 ssh2\"}'; done\n"
                    "echo '{\"MESSAGE\":[1,2]}'\necho garbage\n")
    fake.chmod(0o755)
    h.env["WGCTL_JOURNALCTL"] = str(fake)
    h.run("monitor")
    assert not texts(h, "--src", "sso"), "history from before the journal is not poured in"
    with sqlite3.connect(a / "db.sqlite3") as d:
        d.execute("INSERT INTO authentication_logs (time, successful, banned, username, auth_type, remote_ip) VALUES ('2026-12-01 10:00:00+00:00', 0, 0, 'olha', 'TOTP', '10.77.0.51')")
    h.run("monitor")
    r = page(h, "--src", "sso")["items"]
    assert [(x["who"], x["level"], x["ip"]) for x in r] == [("olha", "warning", "10.77.0.51")]
    assert not texts(h, "--find", "192.0.2.7"), "failures are told once an hour"
    with db(h) as d:
        d.execute("UPDATE meta SET v = json_set(v, '$.ts', 1) WHERE k = 'ssh_bad'")
    h.run("monitor")
    assert len(texts(h, "--find", "192.0.2.7 (9)")) == 1
    h.run("monitor")
    assert len(texts(h, "--find", "192.0.2.7")) == 1
    assert any("203.0.113.5" == x["ip"] and x["who"] == "root" for x in page(h, "--cat", "security")["items"])


def test_rename_keeps_the_events(hub_en):
    h = hub_en
    h.run("add", "phone")
    h.run("rename", "phone", "mobile")
    assert len(texts(h, "--client", "c/mobile")) >= 2 and not texts(h, "--client", "c/phone")


def test_renamed_device_keeps_the_events(hub_en):
    h = hub_en
    h.run("location", "add", "home", "--networks", "192.168.1.0/24")
    h.run("location", "device-add", "home", "tv", "--ip", "192.168.1.20", "--pinned")
    h.run("location", "device-rename", "home", "tv", "tv2")
    assert len(texts(h, "--client", "l/home/tv2")) >= 2 and not texts(h, "--client", "l/home/tv")


def test_panel_says_who_and_from_where(panel):
    h = panel.hub
    c = Client(panel)
    c.login()
    tok = c.csrf(c.req("GET", "/c/phone")[2])
    c.req("POST", "/c/phone", {"csrf": tok, "act": "disable"})
    x = [x for x in page(h, "--client", "c/phone")["items"] if x["src"] == "panel"][0]
    assert (x["who"], x["ip"]) == ("admin", "10.77.0.10")
    c.req("POST", "/logout", {"csrf": tok})
    for _ in range(50):
        if any("Signed out" in t for t in texts(h)):
            break
        time.sleep(.1)
    assert any("Signed out" in t for t in texts(h))
    assert PASSWORD not in json.dumps(page(h))


def test_log_page(panel):
    h = panel.hub
    c = Client(panel)
    c.login()
    with db(h) as d:
        d.executemany("INSERT INTO j (ts, cat, lvl, src, who, ip, text, low, cmd) VALUES (?, 'info', 2, 'hub', '=cmd()', '', ?, ?, '')",
                      [(1700000000 + i, f"<script>e{i}</script>", f"<script>e{i}</script>") for i in range(120)])
        d.execute("INSERT INTO objs VALUES ('c/\"><img src=x>', 1)")
    st, _, body, _ = c.req("GET", "/log?n=25&p=2&cat=info&q=script")
    assert st == 200 and body.count("<tr class=") == 25 and "<script>e" not in body and "<img src=x>" not in body
    assert "26-50 of 120" in body and "Reset filters" in body and 'aria-current="page">2<' in body
    assert "Reset filters" not in c.req("GET", "/log")[2]
    # an address that makes no sense is a page without that filter, never an error
    for q in ("p=-1", "p=99999999999", "n=7", "n=abc", "cat=zzz", "src=x", "level=x", "from=2026-99-99", "to=x", "ip=%27%20OR%201", "obj=../../etc", "obj=%27--",
              "q=%25%25%27%22%5C", "q=" + "a" * 5000, "client=phone", "from=2026-02-02&to=2026-01-01", "q=%00%0a", "from=0001-01-01", "to=9999-12-31"):
        assert c.req("GET", "/log?" + q)[0] == 200, q
    st, _, body, _ = c.req("GET", "/log.csv?cat=info&q=script")
    rows = list(csv.reader(io.StringIO(body.lstrip("\ufeff"))))
    assert st == 200 and len(rows) == 121 and rows[1][6] == "'=cmd()", "no formulas for a spreadsheet"
    assert Client(panel).req("GET", "/log.csv")[0] in (302, 303), "only for those who signed in"


def test_agent_checks_the_actor(hub_en):
    agent = Agent(hub_en)

    def ask(**kw):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(agent.sock)
            s.sendall(json.dumps({"argv": ["event", "--quiet", "--", "hello"], **kw}).encode())
            s.shutdown(socket.SHUT_WR)
            return json.loads(s.makefile().read())
    assert ask(actor="admin|10.77.0.10")["rc"] == 0
    for bad in ("x", "a b|1.1.1.1", "admin|10.77.0.10\nroot", ["x"], "a" * 65 + "|"):
        assert ask(actor=bad)["rc"] == 126, bad
    agent.stop()
    assert page(hub_en)["items"][0]["who"] == "admin"


def test_big_journal_is_fast_and_trimmed(hub_en):
    h = hub_en
    h.run("log")
    now = int(time.time())
    with db(h) as d:
        d.executemany("INSERT INTO j (ts, cat, lvl, src, who, ip, text, low, cmd) VALUES (?, ?, ?, 'client', ?, ?, ?, ?, '')",
                      ((now - 400 * 86400 + i * 170, ("visit", "connect", "access")[i % 3], i % 3, f"k{i % 50}", f"10.77.0.{i % 200}", f"k{i % 50} opened {i}", f"k{i % 50} opened {i}") for i in range(200000)))
        d.execute("INSERT OR IGNORE INTO objs SELECT 'c/' || who, id FROM j WHERE who != ''")
    for args in ((), ("--client", "c/k7"), ("--find", "opened 1999"), ("--cat", "visit", "--level", "warning")):
        t = time.monotonic()
        page(h, *args)
        assert time.monotonic() - t < 3, args
    h.env["WGCTL_NOW"] = str(now // 3600 * 3600)
    h.run("monitor")
    with db(h) as d:
        assert d.execute("SELECT MIN(ts) FROM j").fetchone()[0] >= now - 366 * 86400
        assert d.execute("SELECT COUNT(*) FROM objs WHERE id NOT IN (SELECT id FROM j)").fetchone()[0] == 0


def test_a_timer_is_the_hub_itself(hub_en):
    h = hub_en
    h.env["INVOCATION_ID"] = "0" * 32
    h.run("add", "phone")
    x = page(h, "--client", "c/phone")["items"][0]
    assert (x["src"], x["who"], x["cmd"]) == ("hub", "", "")

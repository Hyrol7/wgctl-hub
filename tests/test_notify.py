"""Signal: admins read the group chat only, whoever uses a key gets the messages about it."""
import json
import re

GROUP = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo="
ADMINS = ["+15551230001", "+15551230002"]


def sent(hub):
    hub.run("notify", "flush")              # most commands only queue; the monitor sends every minute
    out = []
    path = hub.root / "signal.jsonl"
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        a = json.loads(line)
        if "send" in a:
            to = "group" if "-g" in a else a[-1]
            out.append((to, a[a.index("-m") + 1], a[a.index("--text-style") + 1] if "--text-style" in a else ""))
    return out


def setup_notify(hub, group=True):
    hub.run("notify", "set", "--sender", "+15550001111", "--admins", ",".join(ADMINS))
    if group:
        hub.run("notify", "set", f"--group={GROUP}", "--group-name", "VPN")
    (hub.root / "signal.jsonl").write_text("")


def test_info_goes_to_group_only(hub_en):
    setup_notify(hub_en)
    hub_en.run("add", "phone")
    msgs = sent(hub_en)
    assert [m[0] for m in msgs] == ["group"]
    assert "🔑" in msgs[0][1] and "phone" in msgs[0][1]


def test_nothing_goes_to_admins_privately(hub_en):
    hub_en.run("add", "phone")
    setup_notify(hub_en)
    hub_en.run("disable", "phone", "--reason", "suspicious")
    msgs = sent(hub_en)
    assert [m[0] for m in msgs] == ["group"] and "🚨" in msgs[0][1]


def test_without_group_admin_messages_go_nowhere(hub_en):
    setup_notify(hub_en, group=False)
    hub_en.run("add", "phone")
    hub_en.run("disable", "phone", "--reason", "suspicious")
    assert sent(hub_en) == []
    assert "no group chat" in hub_en.run("notify").stdout
    assert hub_en.run("notify", "test", ok=False).returncode != 0


def test_header_is_bold_and_utf16_length_is_right(hub_en):
    setup_notify(hub_en)
    hub_en.run("add", "phone")
    to, text, style = sent(hub_en)[0]
    start, length, kind = style.split(":")
    head = text.split("\n", 1)[0]
    assert kind == "BOLD" and int(length) == len(head.encode("utf-16-le")) // 2


def test_panel_event_levels(hub_en):
    setup_notify(hub_en)
    hub_en.run("event", "--cat", "security", "--level", "warning", "--icon", "🔓", "--", "Panel sign-in from 10.77.0.10")
    assert [m[0] for m in sent(hub_en)] == ["group"]
    hub_en.run("event", "--cat", "security", "--level", "critical", "--", "Sign-in blocked")
    assert len(sent(hub_en)) == 2


def test_daily_report_to_group(hub_en):
    setup_notify(hub_en)
    hub_en.run("report")
    msgs = sent(hub_en)
    assert [m[0] for m in msgs] == ["group"] and msgs[0][1].startswith("📊")


def apply(hub, ok=True, **req):
    return hub.run("notify", "apply", input=json.dumps(req), ok=ok)


def outbox(hub):
    return json.loads((hub.root / "var/lib/wgctl/outbox.json").read_text())["queue"]


def to_user(hub):
    return [m[1] for m in sent(hub) if m[0] == PHONE]


PHONE = "+15557770001"


def test_owner_gets_the_common_set_and_exceptions(hub_en):
    hub_en.run("add", "phone", "--phone", PHONE)
    hub_en.run("add", "laptop", "--phone", PHONE)
    setup_notify(hub_en)
    hub_en.run("disable", "phone")
    assert len(to_user(hub_en)) == 1
    apply(hub_en, rules={"off": {"owner": False}}, keys={"laptop": {"off": True}})
    hub_en.run("enable", "phone")
    hub_en.run("disable", "laptop")
    got = to_user(hub_en)[1:]
    assert len(got) == 1 and "laptop" in got[0]
    apply(hub_en, keys={"laptop": {"off": None}})             # as everyone again
    hub_en.run("enable", "laptop")
    assert len(to_user(hub_en)) == 2
    apply(hub_en, rules={"off": {"owner": True}}, users=False)       # the main switch wins
    hub_en.run("disable", "laptop")
    assert len(to_user(hub_en)) == 2


def test_an_event_can_be_turned_off_for_the_group(hub_en):
    setup_notify(hub_en)
    apply(hub_en, rules={"iss": {"group": False}, "act": {"group": True}})
    hub_en.run("add", "phone")
    ip = hub_en.state()["clients"]["phone"]["ip"]
    hub_en.run("site", "add", "files", f"http://{ip}:80")
    msgs = sent(hub_en)
    assert len(msgs) == 1 and "files" in msgs[0][1]


def test_turning_off_the_guard_events_is_told_to_the_group(hub_en):
    setup_notify(hub_en)
    apply(hub_en, rules={"adm": {"group": False}, "log": {"group": False}})
    msgs = sent(hub_en)
    assert len(msgs) == 1 and "🔕" in msgs[0][1]
    hub_en.run("event", "--cat", "security", "--level", "critical", "--msg", "log.in", "--words", '{"name": "pc", "ip": "10.77.0.10", "how": "a code"}', "--", "-")
    assert len(sent(hub_en)) == 1
    hub_en.run("event", "--cat", "security", "--level", "critical", "--msg", "bad.try", "--words", '{"name": "pc", "ip": "10.77.0.10"}', "--", "-")
    assert len(sent(hub_en)) == 2


def test_texts(hub_en):
    hub_en.run("add", "phone", "--phone", PHONE, "--note", "Ann's {ip}")
    setup_notify(hub_en)
    apply(hub_en, texts={"off.off": {"admin": "STOP {title}\n{text}", "owner": "Hello, {title} is off"}})
    hub_en.run("disable", "phone")
    group = [m[1] for m in sent(hub_en) if m[0] == "group"][0]
    assert "STOP Ann's {ip}\nAccess disabled: phone (10.77.0." in group         # words inside a value are not filled in
    assert to_user(hub_en)[0].endswith("Hello, Ann's {ip} is off")
    assert "STOP" not in hub_en.run("log", "--json").stdout            # the journal keeps the standard text
    apply(hub_en, texts={"off.off": {"admin": "", "owner": ""}})
    assert hub_en.state()["notify"]["texts"] == {}
    for bad in ({"off.off": {"admin": "{place}"}}, {"off.off": {"admin": "x" * 701}}, {"off.off": {"admin": "a\u0007"}}, {"nope": {"admin": "x"}},
                {"off.off": {"group": "x"}}, {"loc.down": {"owner": "x"}}, {"off.off": {"admin": 5}}):
        assert apply(hub_en, ok=False, texts=bad).returncode != 0, bad


def test_standard_text_sent_back_is_not_a_change(hub_en):
    info = json.loads(hub_en.run("notify", "show", "--json").stdout)
    m = next(x for x in info["messages"] if x["key"] == "off.off")
    apply(hub_en, texts={"off.off": {"admin": m["admin"], "owner": m["owner"]}})
    assert not hub_en.state().get("notify", {}).get("texts")


def test_quiet_hours_hold_all_but_critical(hub_en):
    setup_notify(hub_en)
    apply(hub_en, quiet={"on": True, "from": "00:00", "to": "23:59"})
    hub_en.run("add", "phone")
    hub_en.run("monitor")
    held = lambda: [x for x in outbox(hub_en) if "phone" in x["text"]]      # every 10th minute the monitor also reports on this very machine
    q = held()
    assert len(q) == 1 and q[0]["after"] > q[0]["ts"]
    hub_en.run("disable", "phone", "--reason", "suspicious")
    hub_en.run("monitor")
    assert len(held()) == 1
    lines = (hub_en.root / "signal.jsonl").read_text()
    assert "🚨" in lines and "Access granted" not in lines
    for bad in ({"on": True, "from": "9:00"}, {"on": True, "from": "07:00", "to": "07:00"}, {"on": 1}, {"when": "x"}):
        assert apply(hub_en, ok=False, quiet=bad).returncode != 0, bad


def test_repeats_become_one_line(hub_en):
    hub_en.run("add", "phone")
    setup_notify(hub_en)
    for _ in range(3):
        hub_en.run("extend", "phone")
    hub_en.run("monitor")
    q = outbox(hub_en)
    assert len(q) == 1 and q[0]["n"] == 2                    # the first went at once, two wait together
    assert "×2" in sent(hub_en)[-1][1]
    apply(hub_en, merge=False)
    hub_en.run("extend", "phone")
    hub_en.run("extend", "phone")
    hub_en.run("monitor")
    assert outbox(hub_en) == []


def test_apply_refuses_nonsense(hub_en):
    for bad in ({"rules": {"nope": {"group": True}}}, {"rules": {"loc": {"owner": True}}}, {"rules": {"on": {"group": 1}}}, {"rules": {"on": {"x": True}}},
                {"merge": "yes"}, {"report_at": "08:30"}, {"report_at": 8}, {"keys": {"ghost": {"on": True}}}, {"x": 1}, {"rules": []}):
        assert apply(hub_en, ok=False, **bad).returncode != 0, bad
    hub_en.run("add", "phone")
    for bad in ({"loc": True}, {"on": 1}, {"on": []}, {"zzz": True}):
        assert apply(hub_en, ok=False, keys={"phone": bad}).returncode != 0, bad


def test_report_hour(hub_en):
    setup_notify(hub_en)
    import datetime
    from zoneinfo import ZoneInfo
    hour = datetime.datetime.now(ZoneInfo("UTC")).hour
    apply(hub_en, report_at=f"{(hour + 5) % 24:02d}:00")
    hub_en.run("report", "--due")
    assert sent(hub_en) == []


def test_every_standard_text_knows_its_words(hub_en):
    info = json.loads(hub_en.run("notify", "show", "--json").stdout)
    for m in info["messages"]:
        for text, words in ((m["admin"], m["words"]), (m["owner"], m["words_owner"])):
            for w in re.findall(r"\{(\w+)\}", text):
                assert w in info["words"] and w in words, (m["key"], w)
        assert m["title"] and m["event"] in {e["key"] for e in info["events"]}
    hub_en.run("notify", "test", "--to", ADMINS[0], "--text", "off.off", "--owner", ok=False)
    setup_notify(hub_en)
    hub_en.run("notify", "test", "--text", "off.off", "--owner")
    assert "phone-anna" in sent(hub_en)[-1][1]


def test_sign_in_has_words_of_its_own(hub_en):
    setup_notify(hub_en)
    apply(hub_en, texts={"log.in": {"admin": "{name} / {ip} / {how}\n{link}"}})
    words = json.dumps({"name": "mac\nbook", "ip": "10.77.0.10", "how": "key {ip}", "text": "no", "other": "no"})
    hub_en.run("event", "--cat", "security", "--level", "warning", "--msg", "log.in", "--words", words, "--", "-")
    text = sent(hub_en)[-1][1]
    assert "🔓" in text and "mac book / 10.77.0.10 / key {ip}\nhttps://" in text
    assert "Panel sign-in: mac book (10.77.0.10), key {ip}" in hub_en.run("log", "--json").stdout
    for bad in ("[]", "{", "5"):
        assert hub_en.run("event", "--msg", "log.in", "--words", bad, "--", "-", ok=False).returncode != 0


def test_preview_test_and_real_message_are_the_same(hub_en):
    """The panel builds the preview from head, icon and url; the test and a real event must give the same lines."""
    hub_en.run("add", "phone-anna", "--note", "Телефон", "--phone", PHONE)
    setup_notify(hub_en)
    st = hub_en.state()
    st["panel"] = {"enabled": True}
    (hub_en.root / "etc/wgctl/state.json").write_text(json.dumps(st))
    info = json.loads(hub_en.run("notify", "show", "--json").stdout)
    clock = lambda x: re.sub(r"\d\d:\d\d", "HH:MM", x)
    for m in info["messages"]:
        ex = m["example"]
        assert "{" not in re.sub(r"\{(\w+)\}", lambda x: ex[x.group(1)], m["admin"] + m["owner"]) and ex["text"], m["key"]
        shown = re.sub(r"\{(\w+)\}", lambda x: ex[x.group(1)], m["admin"])
        want = f"{m['head']} · test\n{m['icon']} {ex['time']}  {shown}" + (f"\n    ↳ {m['url']}" if m["url"] else "")
        hub_en.run("notify", "test", "--text", m["key"])
        assert clock(sent(hub_en)[-1][1]) == clock(want), m["key"]
    (hub_en.root / "signal.jsonl").write_text("")
    hub_en.run("disable", "phone-anna", "--reason", "suspicious")
    m = next(x for x in info["messages"] if x["key"] == "off.block")
    real = {to: text for to, text, _ in sent(hub_en)}
    ip = hub_en.state()["clients"]["phone-anna"]["ip"]
    assert clock(real["group"]) == f"{m['head']}\n{m['icon']} HH:MM  Blocked for suspicious activity: phone-anna ({ip})\n    ↳ {m['url']}"
    assert clock(real[PHONE]).startswith(f"{m['icon']} HH:MM  ")

"""One-time codes of Authelia: to their owner in Signal, or on the user's page in the panel; nowhere else."""
import json
import os
import time

from conftest import Client
from test_notify import apply, sent, setup_notify
from test_portal import setup

NOTE = """Date: 2026-12-28 19:13:34.4620428 +0000 UTC m=+27.8
Recipient: {%s %s}
Subject: Confirm your identity
A ONE-TIME CODE HAS BEEN GENERATED TO COMPLETE A REQUESTED ACTION

Hi Anna,

The following one-time code should only be used in the prompt displayed in your browser.

----------------------------------------

%s

----------------------------------------

To revoke the code, click the link below:

https://auth.example.org/revoke/one-time-code?id=X5vy5qwKQ5ivkpsqxwPXLg
"""


def note(hub, code, email="anna@example.org", name="Anna", age=0):
    p = hub.root / "var/lib/authelia/notification.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(NOTE % (name, email, code))
    os.utime(p, (time.time() - age,) * 2)


def user(hub, name="anna", *extra):
    hub.run("sso", "user", "add", name, "--password-stdin", *extra, input="Long-enough-pass7\n")


def waiting(hub, name="anna"):
    return next(u for u in json.loads(hub.run("sso", "user", "list", "--json").stdout) if u["name"] == name)["code"]


def to_people(hub):
    return [m for m in sent(hub) if m[0] != "group"]


def everything(hub):
    """All that the hub keeps, except the note itself, the codes of now and the fake Signal."""
    skip = ("notification.txt", "wgctl-codes.json", "signal.jsonl")
    return b"".join(p.read_bytes() for p in hub.root.rglob("*") if p.is_file() and p.name not in skip)


def test_code_goes_to_its_owner_in_signal(hub_en):
    setup_notify(hub_en)
    apply(hub_en, rules={"sso": {"group": True}}, quiet={"on": True, "from": "00:00", "to": "23:59"})
    user(hub_en, "anna", "--phone", "+380 67 111 22 33")
    user(hub_en, "bob", "--phone", "+380671112244")
    note(hub_en, "KH6ZDWAA")
    hub_en.run("sso", "code")
    got = to_people(hub_en)
    assert [m[0] for m in got] == ["+380671112233"] and "KH6ZDWAA" in got[0][1], "at once, in the quiet hours too"
    assert all("KH6ZDWAA" not in m[1] for m in sent(hub_en) if m[0] == "group")
    assert waiting(hub_en)["sent"] and "code" not in waiting(hub_en) and waiting(hub_en, "bob") is None
    assert b"KH6ZDWAA" not in everything(hub_en)
    hub_en.run("sso", "code")
    assert len(to_people(hub_en)) == 1, "the same code only once"
    note(hub_en, "ZZ6ZDWBB")
    hub_en.run("sso", "code")
    assert "ZZ6ZDWBB" in to_people(hub_en)[1][1]


def test_number_of_a_key_is_used(hub_en):
    setup_notify(hub_en)
    user(hub_en)
    hub_en.run("add", "phone", "--phone", "+380671112255")
    hub_en.run("set", "phone", "--owner-add", "anna")
    note(hub_en, "KH6ZDWAA")
    hub_en.run("sso", "code")
    assert "+380671112255" in [m[0] for m in to_people(hub_en)]


def test_number_of_a_shared_key_is_not_used(hub_en):
    """It may be the number of the other owner, who could then sign in as taras."""
    setup(hub_en)
    setup_notify(hub_en)
    hub_en.run("add", "pad", "--phone", "+380671112255")
    hub_en.run("set", "pad", "--owner-add", "ira", "--owner-add", "taras")
    note(hub_en, "KH6ZDWAA", email="taras@example.org")
    hub_en.run("sso", "code")
    assert waiting(hub_en, "taras")["code"] == "KH6ZDWAA" and "/join/" in hub_en.run("sso", "user", "invite", "taras").stdout
    assert not to_people(hub_en)


def test_without_a_number_or_signal_the_panel_has_it(hub_en):
    setup_notify(hub_en)
    user(hub_en)
    note(hub_en, "KH6ZDWAA")
    hub_en.run("sso", "code")
    assert waiting(hub_en)["code"] == "KH6ZDWAA" and not waiting(hub_en)["sent"] and not to_people(hub_en)
    assert (hub_en.root / "run/wgctl-codes.json").stat().st_mode & 0o777 == 0o600
    hub_en.run("sso", "user", "set", "anna", "--phone", "+380671112233")
    hub_en.env["WGCTL_SIGNAL_FAIL"] = "1"
    note(hub_en, "FA1LFA1L")
    hub_en.run("sso", "code")
    del hub_en.env["WGCTL_SIGNAL_FAIL"]
    assert waiting(hub_en)["code"] == "FA1LFA1L"
    shown = json.loads(hub_en.run("notify", "show", "--json").stdout)
    assert "FA1LFA1L" not in json.dumps(shown), "the queue in the panel does not show it either"


def test_only_a_fresh_code_of_a_known_person(hub_en):
    setup_notify(hub_en)
    user(hub_en, "anna", "--phone", "+380671112233")
    p = hub_en.root / "var/lib/authelia/notification.txt"
    note(hub_en, "KH6ZDWAA", age=600)
    hub_en.run("sso", "code")
    note(hub_en, "KH6ZDWAA", email="eve@example.org")
    hub_en.run("sso", "code")
    p.write_text("")
    hub_en.run("sso", "code")
    hub_en.run("sso", "user", "set", "anna", "--disabled", "on")
    note(hub_en, "KH6ZDWAA")
    hub_en.run("sso", "code")
    p.unlink()
    secret = hub_en.root / "secret"
    secret.write_text(NOTE % ("Anna", "anna@example.org", "KH6ZDWAA"))
    hub_en.run("sso", "user", "set", "anna", "--disabled", "off")
    p.symlink_to(secret)
    hub_en.run("sso", "code")
    p.unlink()
    os.mkfifo(p)
    hub_en.run("sso", "code")
    assert not to_people(hub_en) and waiting(hub_en) is None


def test_code_cannot_be_put_into_the_text_for_the_group(hub_en):
    setup_notify(hub_en)
    req = {"texts": {"sso.code": {"admin": "{who} {code}"}}}
    assert hub_en.run("notify", "apply", input=json.dumps(req), ok=False).returncode
    apply(hub_en, texts={"sso.code": {"owner": "Code {code}"}})


def test_panel(panel):
    h, c = panel.hub, Client(panel)
    c.login()
    tok = c.csrf(c.req("GET", "/users")[2])
    c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "anna", "password": "Long-enough-pass7", "phone": "+380 67 111 22 33"})
    assert h.state()["sso"]["users"]["anna"]["phone"] == "+380671112233"
    t = c.req("GET", "/users/anna")[2]
    assert "+380671112233" in t and "waits for the code" not in t
    c.req("POST", "/users/anna", {"csrf": tok, "act": "save", "display": "Anna", "email": "", "role": "user", "groups": "", "phone": ""})
    assert h.state()["sso"]["users"]["anna"]["phone"] == ""
    note(h, "KH6ZDWAA")
    h.run("sso", "code")
    time.sleep(3.2)                          # the panel keeps what it has read for three seconds
    assert "KH6ZDWAA" in c.req("GET", "/users/anna")[2]
    t = c.req("GET", "/users")[2]
    assert "waits for a code" in t and "KH6ZDWAA" not in t

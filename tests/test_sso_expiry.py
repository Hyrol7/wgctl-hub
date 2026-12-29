"""SSO accounts with an end date: a reminder, then sign-in closes by itself; the last admin stays."""
import datetime as dt
import json

from conftest import Client
from test_notify import apply, sent, setup_notify


def day(n):
    return (dt.date.today() + dt.timedelta(days=n)).isoformat()


def user(hub, name, *extra):
    hub.run("sso", "user", "add", name, "--password-stdin", *extra, input="long-enough-password\n")


def view(hub, name):
    return next(u for u in json.loads(hub.run("sso", "user", "list", "--json").stdout) if u["name"] == name)


def past(hub, *names):
    p = next(hub.root.rglob("state.json"))
    st = json.loads(p.read_text())
    for n in names:
        st["sso"]["users"][n]["expires"] = day(-2)
    p.write_text(json.dumps(st))


def users_file(hub):
    return (hub.root / "etc/authelia/users.yml").read_text()


def test_reminder_then_closed(hub_en):
    setup_notify(hub_en)
    apply(hub_en, rules={"exp": {"group": True}})
    user(hub_en, "anna", "--phone", "+380671112233", "--expires", day(2))
    user(hub_en, "bob", "--expires", day(30))
    before = len(sent(hub_en))
    hub_en.run("monitor")
    hub_en.run("monitor")
    new = sent(hub_en)[before:]
    assert len(new) == 2 and {m[0] for m in new} == {"group", "+380671112233"}       # once, nothing about bob
    past(hub_en, "anna")
    hub_en.run("monitor")
    assert view(hub_en, "anna")["expired"] and view(hub_en, "anna")["disabled"] and "disabled: true" in users_file(hub_en)
    assert len(sent(hub_en)) == before + 4 and any("has expired" in m[1] for m in sent(hub_en)[-2:])
    assert "expired" in hub_en.run("sso", "user", "set", "anna", "--disabled", "off", ok=False).stderr
    hub_en.run("sso", "user", "set", "anna", "--expires", day(10))
    assert not view(hub_en, "anna")["disabled"] and "disabled: true" not in users_file(hub_en)


def test_decision_of_an_admin_is_not_undone_by_a_new_term(hub_en):
    user(hub_en, "anna", "--expires", day(5))
    hub_en.run("sso", "user", "set", "anna", "--disabled", "on")
    hub_en.run("sso", "user", "set", "anna", "--expires", day(50))
    assert view(hub_en, "anna")["disabled"]
    hub_en.run("sso", "user", "set", "anna", "--disabled", "off", "--expires", "none")
    past(hub_en, "anna")
    hub_en.run("monitor")
    hub_en.run("sso", "user", "set", "anna", "--disabled", "on")
    hub_en.run("sso", "user", "set", "anna", "--expires", day(5))
    assert view(hub_en, "anna")["disabled"]
    assert hub_en.run("sso", "user", "set", "anna", "--expires", day(-1), ok=False).returncode


def test_the_last_admin_is_not_closed(hub_en):
    setup_notify(hub_en)
    apply(hub_en, rules={"exp": {"group": True}})
    user(hub_en, "anna", "--role", "admin")
    user(hub_en, "bob", "--role", "admin")
    user(hub_en, "carl")
    past(hub_en, "anna", "bob", "carl")
    hub_en.run("monitor")
    hub_en.run("monitor")
    assert [view(hub_en, n)["disabled"] for n in ("anna", "bob", "carl")] == [True, False, True]
    assert sum("last admin" in m[1] for m in sent(hub_en)) == 1


def test_panel(panel):
    h, c = panel.hub, Client(panel)
    c.login()
    tok = c.csrf(c.req("GET", "/users")[2])
    c.req("POST", "/users", {"csrf": tok, "act": "add", "name": "anna", "password": "long-enough-password", "expires": day(9)})
    assert h.state()["sso"]["users"]["anna"]["expires"] == day(9)
    assert "Valid until" in c.req("GET", "/users/anna")[2]
    c.req("POST", "/users/anna", {"csrf": tok, "act": "save", "display": "Anna", "email": "", "role": "user", "groups": "", "phone": "", "expires": ""})
    assert h.state()["sso"]["users"]["anna"]["expires"] is None

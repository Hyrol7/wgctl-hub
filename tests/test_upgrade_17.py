"""Upgrade from 1.7: a hub set up by wgctl 1.7.0 (tests/data/hub-1.7, made by its make.py) is taken over by today's
wgctl. The state moves to the per-site access model, and every right stays as it was: the WireGuard peers, the TCP
chain in nftables, which keys reach which site and which SSO user Caddy lets through (with the same groups).

install.sh --upgrade itself (agent, sudo rule, python3-cryptography) is checked at the end with its own functions
and fake system tools; the CI job "upgrade" does the same on a real VM, starting from an installed v1.7.0."""
import json
import os
import re
import shutil
import subprocess

import pytest

from conftest import REPO, Hub

FIX = REPO / "tests/data/hub-1.7"
FILES = [p.relative_to(FIX) for p in sorted(FIX.rglob("*")) if p.is_file() and p.name != "make.py"]


@pytest.fixture
def old(tmp_path):
    """A 1.7 hub in a fresh root, before today's wgctl has touched it."""
    root = tmp_path / "root"
    hub = Hub(root, "en")
    for f in FILES:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_text((FIX / f).read_text().replace("@ROOT@", str(root)))
    return hub


def fixture_text(hub, f):
    return (FIX / f).read_text().replace("@ROOT@", str(hub.root))


# ---- reading a generated Caddy config ------------------------------------------------------------------------
def units(caddy):
    """('vpn' | 'public', site) -> the lines that serve it: a handle in the VPN block or a public site block."""
    out, cur, key = {}, None, None
    for ln in caddy.splitlines():
        m = re.match(r"\thandle @site_(\S+) \{$", ln) or re.match(r"([a-z0-9-]+)\.example\.org \{$", ln)
        if m and cur is None:
            key, cur = ("vpn" if ln.startswith("\t") else "public", m.group(1).replace("_", "-")), []
            continue
        if cur is not None:
            if ln == ("\t}" if key[0] == "vpn" else "}"):
                out[key], cur = cur, None
            else:
                cur.append(ln.strip())
    return out


def remote_ips(lines):
    return {ip for ln in lines if " remote_ip " in ln for ip in ln.split(" remote_ip ", 1)[1].split()}


def cel(expr, env):
    """The few Caddy expressions wgctl writes: header and vars placeholders, .matches('re'), ==, ||, &&."""
    expr = (expr.replace("{http.request.header.Remote-User}", "U").replace("{http.request.header.Remote-Groups}", "H")
            .replace("||", " or ").replace("&&", " and "))
    expr = re.sub(r"\{http\.vars\.(\w+)\}", r"V['\1']", expr)
    expr = re.sub(r"(U|H|V\['\w+'\])\.matches\('([^']*)'\)", r"_m(\1, r'\2')", expr)
    return eval(expr, {"__builtins__": {}, "_m": lambda s, r: re.search(r, s or "") is not None}, env)


def through_sso(lines, user, groups):
    """What Caddy does for a signed-in user (Remote-User and Remote-Groups as the portal sets them):
    (reaches the backend, the Remote-Groups the backend gets). Lines run in order, as inside `route`."""
    defs = {}
    for ln in lines:
        if m := re.match(r"@(\S+) expression `(.*)`$", ln):
            defs[m.group(1)] = ("expr", m.group(2))
        elif m := re.match(r"@(\S+) vars (\S+) (\S+)$", ln):
            defs[m.group(1)] = ("var", m.group(2), m.group(3))
    env = {"U": user, "H": ",".join(groups), "V": {}}

    def hit(name):
        d = defs[name]
        return cel(d[1], env) if d[0] == "expr" else env["V"].get(d[1]) == d[2]
    for ln in lines:
        if m := re.match(r"vars (\w+) \{http\.request\.header\.Remote-Groups\}$", ln):
            env["V"][m.group(1)] = env["H"]
        elif m := re.match(r"vars @(\S+) (\S+) (\S+)$", ln):
            if hit(m.group(1)):
                env["V"][m.group(2)] = m.group(3)
        elif m := re.match(r'request_header @(\S+) Remote-Groups "(.*)"$', ln):
            if hit(m.group(1)):
                env["H"] = m.group(2)
        elif m := re.match(r"reverse_proxy (?:@(\S+) )?\S+", ln):
            return (hit(m.group(1)) if m.group(1) else True), set(filter(None, env["H"].split(",")))
    return False, set()


def sso_users(yml):
    """name -> groups, for the users who can sign in (users.yml as wgctl writes it)."""
    out = {}
    for name, body in re.findall(r"(?m)^  ([a-z0-9_-]+):\n((?:    .*\n?)+)", yml):
        if "disabled: true" in body:
            continue
        g = re.search(r"groups: \[(.*)\]", body)
        out[name] = [x.strip().strip('"') for x in g.group(1).split(",") if x.strip()] if g else []
    return out


def rights(hub):
    """Every right the generated configs give: (unit, 'ip', address) and (unit, 'sso', user, groups)."""
    caddy = hub.read("/etc/caddy/wgctl.caddy")
    users = sso_users(hub.read("/etc/authelia/users.yml"))
    out = set()
    for key, lines in units(caddy).items():
        out |= {(key, "ip", ip) for ip in remote_ips(lines)}
        if any("forward_auth" in ln for ln in lines):
            for u, gs in users.items():
                ok, sent = through_sso(lines, u, gs)
                if ok:
                    out.add((key, "sso", u, tuple(sorted(sent))))
        else:
            out.add((key, "open"))
    return out


def portal_sites(hub, user):
    return set(re.findall(r'href="https://([a-z0-9-]+)\.example\.org"', hub.read(f"/var/lib/wgctl/portal/u/{user}.html")))


# ---- the upgrade ------------------------------------------------------------------------------------------------
def test_fixture_is_a_17_hub(old):
    st = old.state()
    assert st["version"] == 3 and "sso_allow" in st["sites"]["photos"] and st["clients"]["laptop"]["owner"] == "oleksandr"
    assert "sso_grants" not in json.dumps(st)


def test_upgrade_from_17_keeps_every_right(old):
    before = rights(old)
    # the evaluator itself, on the 1.7 config: who could enter where
    assert (("vpn", "photos"), "sso", "anna", ("editors", "viewer")) in before
    assert not any(r[:3] == (("vpn", "photos"), "sso", "mg5") for r in before)
    assert (("vpn", "bot"), "sso", "oleksandr", ("admin",)) in before
    assert {r[2] for r in before if r[:2] == (("vpn", "wiki"), "sso")} == {"oleksandr", "mg5", "anna"}
    assert (("vpn", "nas"), "open") in before and (("vpn", "nas"), "ip", "10.77.0.3") in before

    old.run("render")
    st = old.state()
    assert st["version"] == 4 and not any("sso_allow" in s for s in st["sites"].values())
    assert {n: c["owners"] for n, c in st["clients"].items()} == {
        "laptop": ["oleksandr"], "mg5-pc": ["mg5"], "anna-phone": ["anna"], "guest-tab": []}
    assert st["sites"]["photos"]["sso_grants"] == {"anna": {"role": "viewer", "groups": ["editors"]},
                                                   "group:editors": {"role": None, "groups": []}}
    saved = old.root / "etc/wgctl/backup/state.json.before-v4"
    assert json.loads(saved.read_text()) == json.loads(fixture_text(old, "etc/wgctl/state.json")), "a copy to go back to"

    assert rights(old) == before, "Caddy lets exactly the same keys and users through, with the same groups"
    for f in ("etc/wireguard/wg0.conf", "etc/nftables.d/wgctl-tcp.nft", "etc/nftables.conf"):
        assert old.read("/" + f) == fixture_text(old, f), f"{f} changed"
    # everything outside the SSO checks is the same Caddy config as 1.7 wrote
    strip = re.compile(r"(?m)^.*(sso_|wgctl_|Remote-Groups \"|reverse_proxy|ssodeny|file_server \{|root \S+/stub|status 403|^\t*\}).*\n")
    # but for two additions of 1.16: a direct visit to the sign-in page goes home, and the home page has its font
    now, bare = re.subn(r"(?m)^(\t+)@bare_(\w+) \{\n(?:\1\t.*\n)+\1\}\n\1redir @bare_\2 https://\S+/ 302\n", "", old.read("/etc/caddy/wgctl.caddy"))
    now, font = re.subn(r"(?m)^\t\t@font path (/f/onest-\w+\.woff2 ?)+\n\t\thandle @font \{\n(?:\t\t\t.*\n)+\t\t\}\n", "", now)
    assert bare == 1 and font == 1
    # and three of 1.25: every site has its own "no access" page, the home page takes requests and sends security headers
    now, own = re.subn(r"/noaccess-[a-z0-9-]+\.html", "/noaccess.html", now)
    now, ask = re.subn(r"(?m)^\t\t@ask path /ask\n\t\thandle @ask \{\n(?:\t\t\t.*\n)+\t\t\}\n", "", now)
    now, head = re.subn(r"(?m)^\theader \{\n\t\tContent-Security-Policy .*\n(?:\t\t.*\n)+\t\}\n\thandle_errors 502 503 504 \{\n(?:\t\t.*\n)+\t\}\n", "", now)
    assert own and ask == 1 and head == 1
    # and four of 1.26: the font of the hub's own pages at every address, no Remote-* of a visitor for a site without SSO, the
    # session cookie of the portal stays at the hub, and so do a password in Authorization and a Connection that hides Remote-*
    now, face = re.subn(r"(?m)^\thandle /\.wgctl-font/\* \{\n(?:\t\t.*\n)+\t\}\n\n", "", now)
    now, name = re.subn(r"(?m)^\t+header_up (?:-Remote-(?:User|Groups|Email|Name)|-Remote_\*|-X-Real-Ip|-Forwarded|-Via|Cookie .*|-(?:Proxy-)?Authorization)\n", "", now)
    now = re.sub(r"(?m)^\t+(@sso_hop_\w+ .*|request_header (@sso_hop_\w+ -Connection|-Remote_\*))\n", "", now)
    # and one of 1.27: a one-time link for a password opens without sign-in, on the home page only, with the same font
    now, join = re.subn(r"(?m)^\t@join path /join/\*\n\tlog_skip @join\n\thandle @join \{\n(?:\t\t.*\n)+\t\}\n", "", now)
    assert join == 1
    assert face == 2 + sum(bool(s.get("public")) for s in st["sites"].values()) and name
    assert strip.sub("", now) == strip.sub("", fixture_text(old, "etc/caddy/wgctl.caddy"))
    assert old.read("/etc/caddy/Caddyfile") == fixture_text(old, "etc/caddy/Caddyfile")

    # a second run changes nothing
    caddy = old.read("/etc/caddy/wgctl.caddy")
    old.run("render")
    assert old.read("/etc/caddy/wgctl.caddy") == caddy and old.state()["version"] == 4


def test_upgrade_from_17_home_pages(old):
    """The home pages keep every site they showed and add only SSO sites the user holds a grant on."""
    users = ("oleksandr", "mg5", "anna")
    was = {u: portal_sites(old, u) for u in users}
    old.run("render")
    st = old.state()
    for u in users:
        now = portal_sites(old, u)
        assert was[u] <= now, u
        for extra in now - was[u]:
            assert st["sites"][extra].get("sso"), (u, extra)
    assert "api" not in portal_sites(old, "oleksandr"), "a technical site stays off"
    # wiki is open to everyone who signs in; 1.7 hid it from mg5, whose only key does not reach it
    assert "wiki" not in was["mg5"] and portal_sites(old, "mg5") == {"blog", "diego", "wiki"}


# ---- install.sh --upgrade: python3-cryptography, the agent, no sudo rule ----------------------------------------
def shell_function(name):
    text = (REPO / "install.sh").read_text()
    m = re.search(rf"(?ms)^{name}\(\) \{{\n.*?^\}}\n", text)
    assert m, name
    return m.group(0)


FAKES = {
    "apt-get": 'echo "apt-get $*" >> "$T/calls"; case "$*" in *python3-cryptography*) touch "$T/crypto" ;; esac\n',
    "systemctl": 'echo "systemctl $*" >> "$T/calls"\n',
    "visudo": 'echo "visudo $*" >> "$T/calls"; [ ! -e "$T/visudo-fails" ]\n',
    # only the import check is faked; anything else goes to the real interpreter
    "python3": 'if [ "$1" = -c ] && [ "$2" = "import cryptography" ]; then [ -e "$T/crypto" ]; exit; fi\nexec "$REAL_PY" "$@"\n',
}


def upgrade_steps(tmp_path, have_crypto=False, rule=True, visudo_fails_without=False):
    """need_crypto, agent_on and drop_sudoers from install.sh, in the order of its --upgrade, with fake tools."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, body in FAKES.items():
        (bin_ / name).write_text("#!/bin/sh\n" + body)
        (bin_ / name).chmod(0o755)
    sudoers = tmp_path / "sudoers.d/vpnadmin"
    sudoers.parent.mkdir()
    if rule:
        sudoers.write_text("vpnadmin ALL=(root) NOPASSWD: /usr/local/sbin/wgctl\n")
    if have_crypto:
        (tmp_path / "crypto").touch()
    if visudo_fails_without:     # sudo works only with the rule in place: the rule must stay
        (bin_ / "visudo").write_text('#!/bin/sh\necho "visudo $*" >> "$T/calls"; [ -e "$T/sudoers.d/vpnadmin" ]\n')
    script = ("set -euo pipefail\nsay() { echo \"==> $*\"; }\nwarn() { echo \"!! $*\"; }\n"
              f"SUDOERS={sudoers}\n" + shell_function("need_crypto") + shell_function("agent_on")
              + shell_function("drop_sudoers") + "need_crypto\nagent_on\ndrop_sudoers\n")
    env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", T=str(tmp_path), REAL_PY=shutil.which("python3"))
    r = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
    calls = (tmp_path / "calls").read_text() if (tmp_path / "calls").exists() else ""
    return r, calls, sudoers


def test_install_upgrade_adds_cryptography_and_agent_and_drops_sudo(tmp_path):
    r, calls, sudoers = upgrade_steps(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "apt-get install -y python3-cryptography" in calls and (tmp_path / "crypto").exists()
    assert "systemctl enable --now wgctl-agent.socket" in calls
    assert not sudoers.exists() and calls.count("visudo -c") == 2, "sudo is checked before and after"


def test_install_upgrade_keeps_what_is_there(tmp_path):
    r, calls, _ = upgrade_steps(tmp_path, have_crypto=True, rule=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "apt-get" not in calls and "visudo" not in calls and "enable --now wgctl-agent.socket" in calls


def test_install_upgrade_puts_the_rule_back_if_sudo_breaks_without_it(tmp_path):
    r, calls, sudoers = upgrade_steps(tmp_path, visudo_fails_without=True)
    assert r.returncode == 0 and sudoers.exists() and "was put back" in r.stdout

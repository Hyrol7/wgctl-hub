"""wgctl-update: release check and download validation (with a fake curl, nothing leaves the machine)."""
import io
import os
import subprocess
import tarfile
from pathlib import Path

from conftest import REPO

UPDATE = REPO / "src" / "wgctl-update"

FAKE_CURL = r"""#!/bin/sh
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift ;; -H|--proto|--max-time) shift ;; -*) ;; *) url="$1" ;; esac
  shift
done
case "$url" in
  https://api.github.com/repos/*/releases/latest) printf '{"tag_name": "%s"}' "$FAKE_TAG" ;;
  https://github.com/*/archive/refs/tags/*.tar.gz) cp "$FAKE_TARBALL" "$out" ;;
  *) echo "unexpected url $url" >&2; exit 22 ;;
esac
"""


def setup(tmp_path, installed="1.0.0", tag="v1.1.0", released=None):
    root = tmp_path / "root"
    (root / "usr/local/sbin").mkdir(parents=True)
    (root / "etc/wgctl").mkdir(parents=True)
    (root / "etc/wgctl/config.toml").write_text('[update]\nrepo = "someone/wgctl-hub"\n')
    (root / "usr/local/sbin/wgctl").write_text(f'VERSION = "{installed}"\n')
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "curl").write_text(FAKE_CURL)
    (bin_ / "curl").chmod(0o755)
    tb = tmp_path / "release.tar.gz"
    with tarfile.open(tb, "w:gz") as t:
        for name, text in {"install.sh": "#!/bin/sh\nexit 0\n",
                           "src/wgctl": f'VERSION = "{released or tag.lstrip("v")}"\n',
                           "src/vpnadmin": 'VERSION = "x"\n',
                           "CHANGELOG.md": "# Changelog\n\n## 1.1.0\n\n- shiny\n\n## 1.0.0\n\n- first\n"}.items():
            data = text.encode()
            ti = tarfile.TarInfo(f"wgctl-hub-{tag}/{name}")
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    env = dict(os.environ, WGCTL_ROOT=str(root), PATH=f"{bin_}:{os.environ['PATH']}",
               FAKE_TAG=tag, FAKE_TARBALL=str(tb))
    return env


def run(env, *args, input="n\n"):
    return subprocess.run(["bash", str(UPDATE), *args], env=env, input=input, capture_output=True, text=True, timeout=60)


def test_check_reports_newer_release(tmp_path):
    r = run(setup(tmp_path), "--check")
    assert r.returncode == 10 and "1.0.0 -> 1.1.0" in r.stdout


def test_check_up_to_date(tmp_path):
    r = run(setup(tmp_path, installed="1.1.0"), "--check")
    assert r.returncode == 0 and "Up to date" in r.stdout


def test_update_shows_changes_and_can_be_declined(tmp_path):
    r = run(setup(tmp_path))
    assert "shiny" in r.stdout and "first" not in r.stdout, "only changes newer than the installed version"
    assert "Nothing changed" in r.stdout and r.returncode == 1


import pytest  # noqa: E402


@pytest.mark.parametrize("answer,yes", [("y", True), ("Yes", True), ("так", True), ("т", True),
                                        ("н", True), ("нуі", True),  # y / yes typed on a Ukrainian layout
                                        ("n", False), ("ні", False), ("", False), ("ok", False)])
def test_update_prompt_answers(tmp_path, answer, yes):
    r = run(setup(tmp_path), input=answer + "\n")
    assert ("Nothing changed" not in r.stdout) == yes, r.stdout + r.stderr


def test_release_with_wrong_version_is_refused(tmp_path):
    r = run(setup(tmp_path, released="6.6.6"))
    assert r.returncode != 0 and "contains version" in r.stderr


def test_bad_tag_and_repo_are_refused(tmp_path):
    assert run(setup(tmp_path, tag="v1;rm -rf /")).returncode != 0
    env = setup(tmp_path / "b")
    (tmp_path / "b/root/etc/wgctl/config.toml").write_text('[update]\nrepo = "x/../../evil y"\n')
    assert run(env, "--check").returncode != 0


def test_server_page_mentions_new_release(hub_en):
    import json
    hub_en.env["WGCTL_FAKE_RELEASE"] = "9.9.9"
    info = json.loads(hub_en.run("server", "--json").stdout)
    assert info["release"] == "9.9.9"
    assert any(i["key"] == "release:9.9.9" and i["level"] == "info" and "wgctl-update" in i["text"] for i in info["issues"])


# --- rollback across the switch from sudo to wgctl-agent (1.12) ---------------------------------------------
FAKE_TOOLS = {"systemctl": 'echo "systemctl $*" >> "$WGCTL_ROOT/calls"\n', "visudo": 'echo "visudo $*" >> "$WGCTL_ROOT/calls"\n',
              "wgctl": 'echo "wgctl $*" >> "$WGCTL_ROOT/calls"\n'}


def rollback_setup(tmp_path, old_panel):
    env = setup(tmp_path, installed="1.12.0")
    root = Path(env["WGCTL_ROOT"])
    for name, body in FAKE_TOOLS.items():
        f = tmp_path / "bin" / name
        f.write_text("#!/bin/sh\n" + body)
        f.chmod(0o755)
    rb = root / "var/lib/wgctl/rollback"
    (rb / "share").mkdir(parents=True)
    (rb / "systemd").mkdir()
    (rb / "wgctl").write_text('VERSION = "1.11.0"\n')
    (rb / "vpnadmin").write_text(old_panel)
    (rb / "systemd/vpnadmin.service").write_text("[Service]\n# the old unit\n")
    for d in ("usr/local/share/wgctl", "etc/systemd/system", "etc/sudoers.d"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "usr/local/sbin/vpnadmin").write_text('AGENT = "/run/wgctl/agent.sock"\n')
    (root / "etc/systemd/system/vpnadmin.service").write_text("[Service]\nNoNewPrivileges=yes\n")
    return env, root, rb


def test_rollback_to_a_sudo_panel_puts_its_rule_and_unit_back(tmp_path):
    env, root, rb = rollback_setup(tmp_path, 'WGCTL = "sudo -n /usr/local/sbin/wgctl"\n')
    (rb / "sudoers-vpnadmin").write_text("vpnadmin ALL=(root) NOPASSWD: /usr/local/sbin/wgctl\n")
    r = run(env, "--rollback", "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (root / "etc/sudoers.d/vpnadmin").read_text() == (rb / "sudoers-vpnadmin").read_text()
    assert (root / "etc/systemd/system/vpnadmin.service").read_text() == "[Service]\n# the old unit\n"
    calls = (root / "calls").read_text()
    assert "visudo -cf" in calls and "disable --now wgctl-agent.socket" in calls and "restart vpnadmin" in calls


def test_rollback_without_a_saved_rule_writes_the_old_one(tmp_path):
    env, root, rb = rollback_setup(tmp_path, 'WGCTL = "sudo -n /usr/local/sbin/wgctl"\n')
    assert run(env, "--rollback", "--yes").returncode == 0
    assert "NOPASSWD: /usr/local/sbin/wgctl" in (root / "etc/sudoers.d/vpnadmin").read_text()


def test_rollback_between_agent_versions_adds_no_sudo_rule(tmp_path):
    env, root, rb = rollback_setup(tmp_path, 'AGENT = "/run/wgctl/agent.sock"\n')
    (rb / "wgctl-agent").write_text('VERSION = "1.12.0"\n')
    assert run(env, "--rollback", "--yes").returncode == 0
    assert not (root / "etc/sudoers.d/vpnadmin").exists()
    assert (root / "usr/local/sbin/wgctl-agent").read_text() == 'VERSION = "1.12.0"\n'
    assert "disable" not in (root / "calls").read_text()


def test_update_installs_with_install_sh_upgrade(tmp_path):
    """The update runs the release's own install.sh --upgrade (which brings python3-cryptography and the agent and
    drops the sudo rule, see test_upgrade_17.py) after keeping the running programs for --rollback."""
    env = setup(tmp_path, installed="1.7.0", tag="v1.13.0")
    root = Path(env["WGCTL_ROOT"])
    for name, body in FAKE_TOOLS.items():
        f = tmp_path / "bin" / name
        f.write_text("#!/bin/sh\n" + body)
        f.chmod(0o755)
    (root / "usr/local/share/wgctl").mkdir(parents=True)
    (root / "usr/local/sbin/vpnadmin").write_text('WGCTL = "sudo -n /usr/local/sbin/wgctl"\n')
    tb = Path(env["FAKE_TARBALL"])
    with tarfile.open(tb, "w:gz") as t:
        for name, text in {"install.sh": '#!/bin/sh\necho "install.sh $*" >> "$WGCTL_ROOT/calls"\n',
                           "src/wgctl": 'VERSION = "1.13.0"\n', "src/vpnadmin": 'VERSION = "1.13.0"\n',
                           "CHANGELOG.md": "# Changelog\n\n## 1.13.0\n\n- portal\n"}.items():
            data = text.encode()
            ti = tarfile.TarInfo(f"wgctl-hub-v1.13.0/{name}")
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    r = run(env, "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "install.sh --upgrade" in (root / "calls").read_text()
    assert (root / "var/lib/wgctl/rollback/vpnadmin").read_text().startswith("WGCTL = \"sudo"), "the 1.x panel is kept"

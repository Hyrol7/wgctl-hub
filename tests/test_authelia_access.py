"""The hub warns when the user of the authelia service may not open its files: a running Authelia hides it until the next start."""
import importlib.machinery
import importlib.util
import os
import pwd
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def wg(tmp_path, monkeypatch):
    monkeypatch.setenv("WGCTL_ROOT", str(tmp_path))
    loader = importlib.machinery.SourceFileLoader("wgctl_access", str(ROOT / "src/wgctl"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("wgctl_access", loader))
    loader.exec_module(mod)
    return mod


def test_may_use_reads_owner_group_and_others(wg, monkeypatch):
    modes = {"/": (0, 0, 0o755), "/s": (0, 7, 0o750), "/s/key": (0, 7, 0o640)}
    monkeypatch.setattr(wg.os, "stat", lambda p: os.stat_result((modes[p][2], 0, 0, 0, modes[p][0], modes[p][1], 0, 0, 0, 0)))
    assert wg.may_use("/s/key", 5, {7}, 4)
    assert not wg.may_use("/s/key", 5, {7}, 6)                  # may read, may not write
    assert not wg.may_use("/s/key", 5, {8}, 4)                  # a stranger
    modes["/s"] = (0, 0, 0o700)
    assert not wg.may_use("/s/key", 5, {7}, 4)                  # the file is open, its directory is not
    modes["/s"], modes["/s/key"] = (5, 7, 0o700), (5, 7, 0o040)
    assert not wg.may_use("/s/key", 5, {7}, 4)                  # the owner is judged by the owner's bits only


def service(wg, monkeypatch, tmp_path, user):
    sec = tmp_path / "etc/authelia/secrets"
    sec.mkdir(parents=True)
    (sec / "session").write_text("x")
    show = f"LoadState=loaded\nUser={user}\nGroup=\nEnvironment=AUTHELIA_SESSION_SECRET_FILE={sec}/session X=1\n"
    monkeypatch.setattr(wg, "authelia_live", lambda: True)
    monkeypatch.setattr(wg, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, show, ""))
    return str(sec / "session")


def test_closed_secret_is_reported_by_name(wg, monkeypatch, tmp_path):
    path = service(wg, monkeypatch, tmp_path, pwd.getpwuid(os.getuid()).pw_name if os.getuid() else "nobody")
    monkeypatch.setattr(wg, "may_use", lambda p, *a: p != path)
    got = wg.authelia_denied()
    assert got["files"] == [path]
    info = {"disk_pct": 1, "reboot": False, "sso_denied": got}
    assert [(k, lvl) for k, lvl, text in wg.server_checks(info) if path in text] == [("sso", "bad")]
    monkeypatch.setattr(wg, "may_use", lambda *a: True)
    assert wg.authelia_denied() is None


def test_service_of_root_or_no_service_is_silent(wg, monkeypatch, tmp_path):
    service(wg, monkeypatch, tmp_path, "root")
    monkeypatch.setattr(wg, "may_use", lambda *a: False)
    assert wg.authelia_denied() is None


def test_rule_of_the_package_is_replaced_once(wg, tmp_path):
    rule = tmp_path / "usr/lib/tmpfiles.d/authelia.conf"
    rule.parent.mkdir(parents=True)
    sec = tmp_path / "etc/authelia/secrets"
    sec.mkdir(parents=True)
    ours = tmp_path / "etc/tmpfiles.d/authelia.conf"
    rule.write_text("Z     /etc/authelia/*    ~0750 authelia   authelia   -   -\n")
    assert not wg.authelia_tmpfiles() and not ours.exists()     # a right rule needs nothing
    rule.write_text("#Type Path\nZ     /etc/authelia/*    0640 authelia   authelia   -   -\n")
    sec.chmod(0o640)
    assert wg.authelia_tmpfiles()
    assert "Z /etc/authelia/* ~0750 authelia authelia" in ours.read_text()
    assert sec.stat().st_mode & 0o777 == 0o750
    ours.write_text("# mine\n")
    assert not wg.authelia_tmpfiles() and ours.read_text() == "# mine\n"

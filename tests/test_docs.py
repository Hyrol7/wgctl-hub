"""The guides stay true: the commands in them exist, links and pictures lead somewhere, both languages say the same."""
import argparse
import importlib.machinery
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUIDES = sorted((ROOT / "docs").glob("*/*.md"))
PAGES = GUIDES + [ROOT / n for n in ("README.md", "README.uk.md", "CONTRIBUTING.md", "SECURITY.md")]


@pytest.fixture(scope="module")
def parser(tmp_path_factory):
    """The real argument parser of wgctl, caught just before it would read the command line."""
    class Caught(Exception):
        pass

    got = []

    def catch(self, *a, **k):
        got.append(self)
        raise Caught

    mp = pytest.MonkeyPatch()
    try:
        mp.setenv("WGCTL_ROOT", str(tmp_path_factory.mktemp("root")))
        mp.setattr(sys, "argv", ["wgctl", "list"])
        mp.setattr(sys, "dont_write_bytecode", True)
        loader = importlib.machinery.SourceFileLoader("wgctl_docs", str(ROOT / "src/wgctl"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("wgctl_docs", loader))
        loader.exec_module(mod)
        mp.setattr(argparse.ArgumentParser, "parse_args", catch)
        with pytest.raises(Caught):
            mod.main()
    finally:
        mp.undo()
    return got[0]


def commands(text):
    """Every `wgctl …` in the text: in backticks or on a line of a code block."""
    code = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"):
            code = not code
            continue
        for part in [line] if code else re.findall(r"`([^`]+)`", line):
            part = re.split(r"\s#|[|;]|&&|\s{2,}[^-\s]", part)[0]
            m = re.match(r"\s*(?:sudo )?wgctl (.+)$", part)
            if m:
                yield n, [w.strip("'\"") for w in m[1].replace("…", "").split()]


def subcommands(p):
    return next((a.choices for a in p._actions if isinstance(a, argparse._SubParsersAction)), {})


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_commands_exist(parser, page):
    wrong = []
    for n, words in commands(page.read_text()):
        p, rest = parser, list(words)
        while rest and rest[0] in subcommands(p):
            p = subcommands(p)[rest.pop(0)]
        known = {o for a in p._actions for o in a.option_strings}
        if words and p is parser or any(w.startswith("--") and w.split("=")[0] not in known for w in rest):
            wrong.append(f"line {n}: wgctl {' '.join(words)}")
    assert not wrong


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_links_and_pictures(page):
    text = page.read_text()
    links = re.findall(r"\]\(([^)#\s]+)", text) + re.findall(r'<img src="([^"]+)"', text)
    assert not [x for x in links if not x.startswith("http") and not (page.parent / x).exists()]


def test_every_picture_is_shown():
    shown = "".join(p.read_text() for p in PAGES)
    assert not [f.name for f in (ROOT / "docs/img").iterdir() if f.name not in shown]


def shape(text):
    return [len(re.findall(p, text, re.M)) for p in (r"^#+ ", r"^```", r"^\s*[-*] ", r"^\|", r"^\s*\d\. ", r"!\[")]


@pytest.mark.parametrize("page", [p for p in GUIDES if p.parent.name == "en"], ids=lambda p: p.name)
def test_languages_in_step(page):
    assert shape(page.read_text()) == shape((ROOT / "docs/uk" / page.name).read_text())

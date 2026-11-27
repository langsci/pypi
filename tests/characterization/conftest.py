"""Characterization tests: record what the OLD code does and hold the NEW code to it.

Golden files in golden/ are generated from history/old/ with `pytest --update-golden`
and must never be regenerated from new code.

Library tests import `langsci`; scripts run as subprocesses in a temporary copy
of data/, the way the user runs them (cwd-bound).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
REPO = HERE.parents[1]
OLD = REPO / "history" / "old"
NEW_SCRIPTS = REPO / "scripts"
DATA = HERE / "data"
GOLDEN = HERE / "golden"

# "old": library imported from history/old/ via sys.path / PYTHONPATH (golden files are made this way);
#        run with .venv-old, a venv WITHOUT langsci installed (see the assertion in pytest_configure)
# "new": library imported from the installed package (.venv, pip install -e .)
TARGET = os.environ.get("LANGSCI_TARGET", "new")

# script name -> path below history/old/ (old layout) or scripts/ (same relative path for secondary scripts)
OLD_SCRIPTS = {
    "normalizebib": "bibscripts/normalizebib.py",
    "doc2tex": "textools/doc2tex.py",
    "dezoterorize": "bibscripts/dezoterorize.py",
    "deduplicate_bib": "bibscripts/deduplicate_bib.py",
    "fixindex": "textools/fixindex.py",
    "autoindex": "textools/autoindex.py",
    "sanitylocal": "textools/sanitylocal.py",
}


# central tasks installed as console commands in the new layout
COMMANDS = {"normalizebib", "doc2tex"}


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true", help="rewrite golden files (old code only)")


def pytest_configure(config):
    assert TARGET in ("old", "new"), f"LANGSCI_TARGET must be old or new, not {TARGET!r}"
    if TARGET == "old":
        # the old code has no installable package: it is importable only via this path
        sys.path.insert(0, str(OLD))
    import langsci

    if TARGET == "old":
        # history/old/langsci has no __init__.py (namespace package); a regular package installed
        # in the venv (pip install -e .) silently shadows it and the "old" run would test new code
        assert langsci.__file__ is None and any(str(OLD) in p for p in langsci.__path__), (
            "history/old/ is shadowed by an installed langsci. Run with .venv-old: "
            "python -m venv .venv-old && .venv-old/bin/pip install pytest Pillow GitPython"
        )
    else:
        assert langsci.__file__ and Path(langsci.__file__).is_relative_to(REPO / "src"), langsci.__file__


@pytest.fixture
def workdir(tmp_path):
    """A fresh copy of data/ to run scripts in."""
    work = tmp_path / "work"
    shutil.copytree(DATA, work)
    return work


@pytest.fixture
def run_script(workdir):
    def run(name, *args, cwd=None):
        if TARGET == "new" and name in COMMANDS:
            # the installed console command, as a user would call it
            cmd = [str(Path(sys.executable).parent / name)]
        else:
            base = NEW_SCRIPTS if TARGET == "new" else OLD
            cmd = [sys.executable, "-W", "ignore", str(base / OLD_SCRIPTS[name])]
        proc = subprocess.run(
            [*cmd, *args],
            cwd=cwd or workdir,
            env={"PATH": "/usr/bin:/bin"} | ({"PYTHONPATH": str(OLD)} if TARGET == "old" else {}),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        return proc

    return run


@pytest.fixture
def golden(request):
    """Compare text with golden/<name>; with --update-golden write it instead."""
    update = request.config.getoption("--update-golden")

    def check(name: str, actual: str) -> None:
        path = GOLDEN / name
        if update:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(actual, encoding="utf-8")
            return
        assert actual == path.read_text(encoding="utf-8")

    return check

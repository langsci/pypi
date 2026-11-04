"""Characterization tests: record what the OLD code does and hold the NEW code to it.

Golden files in golden/ are generated from old/ with `pytest --update-golden`
and must never be regenerated from new code.

Library tests import `langsci`; scripts run as subprocesses in a temporary copy
of data/, the way the user runs them (cwd-bound).
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
REPO = HERE.parents[2]
OLD = REPO / "old"
DATA = HERE / "data"
GOLDEN = HERE / "golden"

# script name -> path below old/
OLD_SCRIPTS = {
    "normalizebib": "bibscripts/normalizebib.py",
    "dezoterorize": "bibscripts/dezoterorize.py",
    "deduplicate_bib": "bibscripts/deduplicate_bib.py",
    "fixindex": "textools/fixindex.py",
    "autoindex": "textools/autoindex.py",
    "sanitylocal": "textools/sanitylocal.py",
}


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true", help="rewrite golden files (old code only)")


def pytest_configure(config):
    # the old code has no installable package: it is importable only via this path
    sys.path.insert(0, str(OLD))


@pytest.fixture
def workdir(tmp_path):
    """A fresh copy of data/ to run scripts in."""
    work = tmp_path / "work"
    shutil.copytree(DATA, work)
    return work


@pytest.fixture
def run_script(workdir):
    def run(name, *args, cwd=None):
        proc = subprocess.run(
            [sys.executable, "-W", "ignore", str(OLD / OLD_SCRIPTS[name]), *args],
            cwd=cwd or workdir,
            env={"PYTHONPATH": str(OLD), "PATH": "/usr/bin:/bin"},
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

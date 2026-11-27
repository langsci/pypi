"""Opt-in mass tests on the private corpus (pytest -m corpus).

The corpus (test_input/{bib,tex,odt}) is not in git. The same runner processes it with the OLD
code (.venv-old, PYTHONPATH=history/old) and the NEW code (.venv); results are compared file by file.
  odt:      same status and same output digest (w2l failures on OLE objects, indexes etc. are
            expected and must fail the same way in both)
  bib:      every file is processed by the new code and no non-empty record is lost (the old
            code crashed on records without author/editor and kept the first record verbatim)
  tex:      the new sanity report is the old one plus the messages of the rules that were
            fixed on purpose
"""

import collections
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
CORPUS = Path(os.environ.get("LANGSCI_CORPUS", REPO / "test_input"))
RUNNER = Path(__file__).with_name("runner.py")
OLD_PYTHON = REPO / ".venv-old" / "bin" / "python"
ODT_LIMIT = os.environ.get("LANGSCI_CORPUS_ODT_LIMIT", "30")

FIXED_RULE_MESSAGES = (
    "Footnotes should not be preceded by a space",
    "All sections should have a \\label.",
    "Please do not use nested tables.",
    "Do not use the tipa package.",
)

pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(not CORPUS.is_dir(), reason=f"no corpus at {CORPUS}"),
    pytest.mark.skipif(not OLD_PYTHON.exists(), reason="no .venv-old (see characterization/conftest.py)"),
]


def run(kind: str, python: Path, old: bool, tmp_path: Path) -> dict:
    out = tmp_path / f"{kind}_{'old' if old else 'new'}.json"
    cmd = [str(python), str(RUNNER), kind, str(CORPUS), str(out)]
    if kind == "odt":
        cmd += ["--limit", ODT_LIMIT]
    env = {**os.environ, **({"PYTHONPATH": str(REPO / "history" / "old")} if old else {})}
    subprocess.run(cmd, check=True, env=env, capture_output=True)
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.fixture
def both(tmp_path):
    return lambda kind: (
        run(kind, OLD_PYTHON, True, tmp_path),
        run(kind, Path(sys.executable), False, tmp_path),
    )


def test_odt_same_status_and_output(both):
    old, new = both("odt")
    assert old.keys() == new.keys() and old
    differing = [k for k in old if (old[k]["status"], old[k]["digest"]) != (new[k]["status"], new[k]["digest"])]
    assert differing == []


def test_bib_normalization_loses_no_record(tmp_path):
    """The old code crashed on records without author/editor; the new code processes every file
    and never drops a non-empty record."""
    new = run("bib", Path(sys.executable), False, tmp_path)
    assert new
    assert [k for k, r in new.items() if r["status"] != "ok"] == []
    assert [k for k, r in new.items() if r["detail"]["records_in"] != r["detail"]["records_out"]] == []


def test_tex_sanity_differs_only_by_fixed_rules(both):
    old, new = both("tex")
    assert old.keys() == new.keys() and old
    assert all(r["status"] == "ok" for r in new.values())
    for name in old:
        before = collections.Counter(map(tuple, old[name]["detail"]["errors"]))
        after = collections.Counter(map(tuple, new[name]["detail"]["errors"]))
        assert not before - after, name
        assert all(msg.startswith(FIXED_RULE_MESSAGES) for _, msg in after - before), name

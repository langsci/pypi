"""Opt-in: the readers on a large directory of wild ELAN files (pytest -m corpus).

The directory is `$LANGSCI_EAF_SURVEY` (the maintainer's 6.6k files are in `inbox/testeafs`), else `test_input/eaf`. The files are meant to be odd:
the test only says what must hold for *any* input: the reader does not fail with anything but `ElanError`, and no file takes more than half a minute.
How many files give examples is reported (run with `-s`), not asserted: it depends on the files.
"""

import os
from pathlib import Path

import pytest

from langsci.elan.survey import CRASH, summary, survey

REPO = Path(__file__).parents[2]
DIRECTORY = Path(os.environ.get("LANGSCI_EAF_SURVEY", REPO / "test_input" / "eaf"))

pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(not DIRECTORY.is_dir(), reason=f"no ELAN files in {DIRECTORY}"),
]


def test_no_file_makes_the_reader_fail_or_hang():
    reports = survey(DIRECTORY)
    print("\n" + summary(reports))
    assert reports
    crashed = [(r.name, r.crash) for r in reports if r.category == CRASH]
    assert not crashed, crashed[:5]
    assert max(r.seconds for r in reports) < 30

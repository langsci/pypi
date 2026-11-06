"""Opt-in: langsci.elan on the private sample of ELAN files (pytest -m corpus).

`test_input/eaf/*.eaf` is not in git. `test_input/eaf_golden.json` holds what the ORIGINAL eldpy code (ElanFile of the
author's development directory, `populate` with a fixed langdetect seed, `get_cldfs(matrix=True)`) returned for every
file, for two settings of the translation languages; `test_input/eaf_baseline.py` made it.

The new code must give the same rows. The original failed with a NameError on files whose translation tier has too
short annotations (an undefined `logger`): there the new code must simply work.
"""

import json
import os
from pathlib import Path

import pytest

from langsci.elan import ElanFile

REPO = Path(__file__).parents[3]
CORPUS = Path(os.environ.get("LANGSCI_CORPUS", REPO / "test_input"))
SAMPLES = CORPUS / "eaf"
GOLDEN = CORPUS / "eaf_golden.json"
VARIANTS = {"default": ("en",), "enespt": ("en", "es", "pt")}

pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(not SAMPLES.is_dir() or not GOLDEN.is_file(), reason=f"no ELAN samples and golden file in {CORPUS}"),
]


def rows(name, languages):
    eaf = ElanFile(SAMPLES / name)
    eaf.populate(major_languages=languages)
    return [list(row) for row in eaf.examples()]


def test_the_rows_are_those_of_the_original_code():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    compared = 0
    differing = []
    for name, variants in sorted(golden.items()):
        for variant, languages in VARIANTS.items():
            expected = variants[variant]
            actual = rows(name, languages)  # must not fail, whatever the original did
            if "rows" not in expected:
                assert expected["error"].startswith("NameError"), (name, expected["error"])
                continue
            compared += 1
            if actual != expected["rows"]:
                differing.append((name, variant))
    assert compared > 100
    assert not differing, differing


def test_every_file_of_the_sample_is_in_the_golden_file():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert {p.name for p in SAMPLES.glob("*.eaf")} == set(golden)

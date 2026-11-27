"""The names of the linguistic types that annotators give to the tiers of an ELAN file.

ELAN has no fixed tier names: the linguistic type of a transcription tier is called "tx", "transcription",
"phrase", ... depending on the project. `data/tier_types.csv` lists the names met so far, per kind
(`transcription`, `translation`, `gloss`, `comment`); a file whose tiers have other types is read after the
list has been passed to `ElanFile.populate` explicitly.
"""

import csv
from functools import cache
from importlib import resources

KINDS = ("transcription", "translation", "gloss", "comment")


@cache
def _table() -> dict[str, tuple[str, ...]]:
    result: dict[str, list[str]] = {kind: [] for kind in KINDS}
    with resources.files("langsci.elan").joinpath("data/tier_types.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            result[row["kind"]].append(row["linguistic_type"])
    return {kind: tuple(names) for kind, names in result.items()}


def tier_types(kind: str) -> tuple[str, ...]:
    """The known linguistic types of one kind of tier, in the order in which they are tried."""
    return _table()[kind]

"""The rows that annotation files yield: one glossed sentence per row (ELAN: `langsci.elan`; FLEx: `langsci.flex`)."""

import csv
import io
from collections.abc import Sequence
from typing import NamedTuple

COLUMNS = ("ID", "Primary_Text", "Analyzed_Word", "Gloss", "Translated_Text", "Comment", "LGRConformance")


class Example(NamedTuple):
    """One glossed sentence (the columns of the CLDF table `examples.csv`).

    `analyzed_word` and `gloss` hold the words of the sentence separated by a tab, the morphemes of a word
    separated by `-` or `=`. `lgr_conformance` is `MORPHEME_ALIGNED` if every word has as many hyphens and
    equal signs as its gloss, else `WORD_ALIGNED`.
    """

    id: str
    primary_text: str
    analyzed_word: str
    gloss: str
    translation: str
    comment: str
    lgr_conformance: str


def to_csv(examples: list[Example]) -> str:
    """The examples as CSV text: comma separated, every field quoted, with a header row."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=",", quotechar='"', quoting=csv.QUOTE_ALL)
    writer.writerow(COLUMNS)
    writer.writerows(examples)
    return buffer.getvalue()


def _signature(text: str) -> str:
    return "".join(character for character in text if character in "-=")


def lgr_conformance(vernaculars: Sequence[str], glosses: Sequence[str]) -> str:
    """`MORPHEME_ALIGNED` if each word and its gloss have the same hyphens and equal signs in the same order."""
    for vernacular, gloss in zip(vernaculars, glosses, strict=True):
        if _signature(vernacular) != _signature(gloss):
            return "WORD_ALIGNED"
    return "MORPHEME_ALIGNED"

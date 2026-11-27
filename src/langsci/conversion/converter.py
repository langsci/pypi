"""The interface of a converter backend (docx/doc/odt -> raw LaTeX).

A backend returns a `RawConversion`; `langsci.conversion.convertertools.Document` post-processes its text with the steps of
the layers that the backend names (`layers`): the repairs of the backend itself and the shared LangSci layer
(`langsci.conversion.markup`).
"""

from pathlib import Path
from typing import NamedTuple, Protocol


class RawConversion(NamedTuple):
    """What a backend makes of one file: its own definitions (the preamble parts that the zip project takes over), the text, a report
    (lines for the person who converts: styles that were not known, programs that were missing) and the directory of the pictures it wrote."""

    commands: str
    environments: str
    packages: str
    counters: str
    text: str
    report: tuple[str, ...] = ()
    media: Path | None = None
    key: str = "key"  # the author key in the labels and picture names that the backend made; the text patterns of the shared layer use `key` and are changed to it


class Converter(Protocol):
    """A converter backend."""

    name: str
    layers: tuple[str, ...]

    def convert(self, fn, wd, tmpdir=False, key=None) -> RawConversion:
        """Convert the docx, doc or odt file `fn`; `wd` is the working directory of the converter, `tmpdir` where intermediate files go,
        `key` the author key of labels and picture names (a backend that does not make them ignores it)."""

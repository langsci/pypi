"""The interface of a converter backend (docx/doc/odt -> raw LaTeX).

A backend returns a `RawConversion`; `langsci.conversion.convertertools.Document` post-processes its text with the steps of
the layers that the backend names (`layers`): the repairs of the backend itself and the shared LangSci layer
(`langsci.conversion.markup`).
"""

from typing import NamedTuple, Protocol


class RawConversion(NamedTuple):
    """What a backend makes of one file: its own definitions (the preamble parts that the zip project takes over) and the text."""

    commands: str
    environments: str
    packages: str
    counters: str
    text: str


class Converter(Protocol):
    """A converter backend."""

    name: str
    layers: tuple[str, ...]

    def convert(self, fn, wd, tmpdir=False) -> RawConversion:
        """Convert the docx, doc or odt file `fn`; `wd` is the working directory of the converter, `tmpdir` where intermediate files go."""

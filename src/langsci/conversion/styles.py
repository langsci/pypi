"""The word-processor styles the converter knows (`data/styles.csv`), and which ones it does not.

    from langsci.conversion.styles import classify, UnknownStyles
    classify("ls_Section2")             # Style(action="section", level=2, ...)
    classify("Normal (Web)")            # Style(action="drop"): known to carry no meaning
    classify("MyOwnStyle")              # None: unknown, to be printed in the conversion report

Names are compared without case, spaces, underscores, hyphens and dots, so `LangSci_Section1`, `ls_Section1` and `lsSection1` are one style. A style that is not
in the file is *unknown*: the converter makes a plain paragraph of it and the report lists it (never silently), so that an author or the office can see what was
lost and add the style to the file.
"""

import csv
import re
from collections import Counter
from dataclasses import dataclass
from functools import cache
from importlib.resources import files


@dataclass(frozen=True)
class Style:
    name: str
    kind: str  # paragraph | character
    action: str
    level: int = 0  # for section: 1-5
    note: str = ""


def normalize(name: str) -> str:
    """`ls_Section1`, `LangSci Section1`, `lsSection1` -> `lssection1` (the word processors write `_20_` for a space and `_5f_` for an underscore)"""
    name = re.sub(r"_([0-9a-fA-F]{2})_", lambda m: chr(int(m.group(1), 16)), name)
    return re.sub(r"[\s_\-.()]+", "", name).casefold()


@cache
def _table() -> tuple[dict[tuple[str, str], Style], list[tuple[re.Pattern, str, str, str]]]:
    exact, patterns = {}, []
    lines = [line for line in files("langsci.conversion").joinpath("data", "styles.csv").read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    for row in csv.DictReader(lines):
        name, kind, action, note = row["name"], row["kind"], row["action"], row["note"]
        if name.startswith("re:"):
            patterns.append((re.compile(name[3:].casefold()), kind, action, note))  # names are compared casefolded (ß -> ss), so the patterns are too
        else:
            exact[(normalize(name), kind)] = Style(name, kind, action, 0, note)
    return exact, patterns


def classify(name: str, kind: str = "paragraph") -> Style | None:
    """The known style of that name, or None if it is unknown"""
    exact, patterns = _table()
    key = normalize(name)
    if (key, kind) in exact:
        return exact[(key, kind)]
    for pattern, pattern_kind, action, note in patterns:
        if pattern_kind == kind and (m := pattern.fullmatch(key)):
            digits = [g for g in m.groups() if g and g.isdigit()]
            return Style(name, kind, action, int(digits[-1]) if digits else 0, note)
    return None


class UnknownStyles:
    """Collects the styles that were met and are not in the file, with how often; `lines()` is the report."""

    def __init__(self) -> None:
        self.counts: Counter[tuple[str, str]] = Counter()

    def met(self, name: str, kind: str = "paragraph") -> Style | None:
        style = classify(name, kind)
        if style is None:
            self.counts[(kind, name)] += 1
        return style

    def lines(self) -> list[str]:
        return [f"unknown {kind} style {name!r}: {n} time{'s' if n > 1 else ''}, converted as a plain paragraph" if kind == "paragraph"
                else f"unknown character style {name!r}: {n} time{'s' if n > 1 else ''}, ignored" for (kind, name), n in sorted(self.counts.items())]  # fmt: skip

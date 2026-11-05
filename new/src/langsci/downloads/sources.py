"""Readers of the download reports. Every reader returns the figures as they stand in the file: `Reported(month, title, book, downloads)`;
`title` is set for the reports that name books by title (OMP, OAPEN), `book` for the table that has one column per book ID (awstats).
Resolving a title to a book ID is done later (`aggregate`), with the title data of the day.

Months are written `YYYY_MM` everywhere.

| source    | file                                | content                                                                                   |
|-----------|-------------------------------------|-------------------------------------------------------------------------------------------|
| `awstats` | `langscidownloads_2023.csv` (`--history`) | the history up to 2023_11: first cell the month, then one column per book ID (this is the format that `downloadstats` itself writes) |
| `omp`     | `statistics-YYYYMM.csv`             | the OMP report "Default usage statistics" of one month: lines `,"title",count` after the line `,Monograph,Count` |
| `counter` | `OAPEN_*.csv`, `monthly_requests_per_title.csv` | OAPEN COUNTER export: a row per title with the columns `monthTotals.YYYY-MM`           |
| `zenodo`  | `downloads.db`                      | not a report file: the cumulative numbers that `zenodostats` writes (read by `aggregate`) |
"""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

# The awstats table ends with 2023_11, the other sources start with 2023_12. (The old script wanted this too; its test
# `int(month[5:6]) < 12` looked at one digit of the month and so also dropped 2023_12.)
FIRST_MONTH_OF_NEWER_SOURCES = "2023_12"

# The history: one file that is named, not found by a pattern: the directory also holds the older tables (`langscidownloads_awstats.csv`,
# `_historic.csv`, up to 2021) which must not be read on top of it. The year in the name is the year it was made.
DEFAULT_HISTORY = "langscidownloads_2023.csv"
SOURCE_FILES = {
    "omp": "statistics-*.csv",
    "counter": ("OAPEN_*.csv", "monthly_requests_per_title.csv"),
}
_MONTH = re.compile(r"[0-9]{4}_[0-9]{2}")
_OMP_FILE = re.compile(r"statistics-([0-9]{4})([0-9]{2})\.csv")


@dataclass(frozen=True)
class Reported:
    month: str
    downloads: int
    title: str | None = None
    book: int | None = None


def source_of(name: str, history: str = DEFAULT_HISTORY) -> str | None:
    """Which source a file in the input directory belongs to (by its name), or None"""
    if name == history:
        return "awstats"
    path = Path(name)
    for source, patterns in SOURCE_FILES.items():
        for pattern in (patterns,) if isinstance(patterns, str) else patterns:
            if path.match(pattern):
                return source
    return None


def _number(text: str) -> int:
    """An integer that may have thousands separators or blanks; an empty cell is 0"""
    text = text.replace(",", "").replace(" ", "").strip()
    return int(text) if text else 0


def read_omp(path: Path) -> list[Reported]:
    """One month of the OMP usage report (the month is in the file name). Titles of several lines may belong to one book:
    summing them is left to the aggregation. Months before FIRST_MONTH_OF_NEWER_SOURCES are not used."""
    match = _OMP_FILE.fullmatch(Path(path).name)
    if not match:
        raise ValueError(f"{path}: not a name like statistics-202601.csv")
    month = f"{match[1]}_{match[2]}"
    if month < FIRST_MONTH_OF_NEWER_SOURCES:
        return []
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(",Monograph")), None)
    if start is None:
        raise ValueError(f"{path}: no line ',Monograph,Count': not an OMP usage report")
    # the old script cut the last line (`[6:-1]`): in the reports of 2026 that is a book, not a trailer
    return [Reported(month, _number(row[-1]), title=row[1]) for row in csv.reader(lines[start + 1 :]) if len(row) >= 3 and row[1].strip()]


def read_counter(path: Path) -> list[Reported]:
    """An OAPEN COUNTER export (`title` and `monthTotals.YYYY-MM` columns). Months before FIRST_MONTH_OF_NEWER_SOURCES are not used."""
    found = []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            title = (row.get("title") or "").strip()
            for key, value in row.items():
                if key and key.startswith("monthTotals."):
                    month = key.removeprefix("monthTotals.").replace("-", "_")
                    if _MONTH.fullmatch(month) and month >= FIRST_MONTH_OF_NEWER_SOURCES:
                        found.append(Reported(month, _number(value or ""), title=title))
    return found


def read_awstats(path: Path) -> list[Reported]:
    """The historical table: `month,downloads of book 1,downloads of book 2,...`; the header line (no month) and zero cells are skipped"""
    found = []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.reader(handle):
            if not row or not _MONTH.fullmatch(row[0].strip()):
                continue
            for book, cell in enumerate(row[1:], start=1):
                downloads = _number(cell)
                if downloads:
                    found.append(Reported(row[0].strip(), downloads, book=book))
    return found


READERS = {"awstats": read_awstats, "omp": read_omp, "counter": read_counter}

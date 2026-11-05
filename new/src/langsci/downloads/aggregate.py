"""The figures per book and month, from all sources.

    result = aggregate(store, zenodo_db="downloads.db")
    result.stats[142]["2026_03"]      # {"omp": 93, "counter": 41, "zenodo": 120, "total": 254}

Steps, in this order (they are those of the old `downloadstats.py`; the numbered rules are what the script did on its own to repair
missing or implausible figures):

1. `awstats` (up to 2023_11), `omp` (from 2023_12, summed when several titles belong to one book), `counter` (OAPEN, from 2023_12; a later
   file or row overwrites an earlier one for the same book and month). Titles are matched to books with `langsci.catalog.titlemapping`;
   those that do not match are collected in `result.unmatched`.
2. `zenodo`: the Zenodo database holds *cumulative* numbers (`zenodostats` appends them daily). The monthly figure is the difference of two
   months, taken on day 28 (the last day that every month has).
   - A book that has the same DOI (Zenodo record) as another book (`data/zenodo_shared_records.csv`: HPSG² and HPSG) starts with the whole history of
     the record in its first non-zero figure, which the other book has counted: that first figure is subtracted.
   - Rule 1: a cumulative number that goes down (Zenodo corrected it, or a record was replaced) is not used: the month gets half of the
     previous month's figure and the cumulative number is advanced by the whole previous figure ("avoid overshooting").
   - Rule 2: the database starts in 2024_01 with the whole history of the book in that month. If that is more than 100 above the awstats figure of
     2023_11, the surplus is spread in equal parts over the months from the first month the book has other figures until 2024_01 (and
     replaces the Zenodo figure of 2024_01). Books with several editions are always spread (awstats of 2023_11 counts as 1).
3. `total` of a month = awstats + omp + zenodo + counter.
4. Later editions (the chains of `superseded_by` in `books.csv`) are added to the first edition and removed (`result.merged`: later -> first).
"""

import csv
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

from langsci.catalog.titlemapping import secondeditions, title_to_ID
from langsci.downloads.store import Store

SOURCES = ("awstats", "omp", "zenodo", "counter")
ZENODO_DB_START = "2024_01"  # the Zenodo database begins here ("the relevant database was deleted"); earlier months are reconstructed
ZENODO_DAY = 28  # the last day that every month has
SPREAD_MINIMUM = 100  # rule 2 only applies above this surplus
# 2024_01, 2023_12, ..., 2015_01: the months over which the history is spread, newest first
SPREADABLE_MONTHS = [ZENODO_DB_START] + [f"20{y}_{m:02}" for y in range(23, 14, -1) for m in range(12, 0, -1)]


@dataclass
class Result:
    stats: dict[int, dict[str, dict[str, int]]]  # book -> month -> {source: downloads, "total": downloads}
    merged: dict[int, int] = field(default_factory=dict)  # later edition -> first edition, whose figures include it
    unmatched: dict[str, int] = field(default_factory=dict)  # title in a report that is not in the title data -> downloads
    notes: list[str] = field(default_factory=list)  # things the reader of the output should know

    def months(self) -> list[str]:
        """Every month that has a figure for any book, oldest first"""
        return sorted({month for figures in self.stats.values() for month in figures})

    def monthly_totals(self, book: int) -> list[tuple[str, int]]:
        figures = self.stats.get(book, {})
        return [(month, figures[month].get("total", 0)) for month in sorted(figures)]

    def cumulative(self, book: int) -> list[int]:
        """Running total after each month of the book (months without a figure are not in the list)"""
        running, out = 0, []
        for _, downloads in self.monthly_totals(book):
            running += downloads
            out.append(running)
        return out


def _add(stats, book: int, month: str, source: str, downloads: int, accumulate: bool) -> None:
    month_figures = stats[book].setdefault(month, {})
    month_figures[source] = month_figures.get(source, 0) + downloads if accumulate else downloads


def add_reported(stats, source: str, reported, unmatched: dict[str, int]) -> None:
    """Step 1 for one file"""
    for figure in reported:
        book = figure.book if figure.book is not None else title_to_ID(figure.title or "")
        if book == -1:
            unmatched[figure.title or ""] = unmatched.get(figure.title or "", 0) + figure.downloads
            continue
        _add(stats, book, figure.month, source, figure.downloads, accumulate=(source == "omp"))


def read_zenodo(path: Path | None) -> tuple[dict[int, dict[str, int]], list[str]]:
    """The cumulative Zenodo numbers of the books on day 28 of each month: {book: {month: number}}, and notes about months without day 28"""
    if path is None or not Path(path).is_file():
        return {}, [f"no Zenodo database ({path}): the Zenodo figures are missing" if path else "no Zenodo database given"]
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        # the rows of the book's total (zenodo id -1); several of them for one day: the last one counts, as in the old script
        rows = conn.execute(
            "SELECT book_id, year, month, thischapterdownloads FROM downloads WHERE day = ? AND zenodoID = -1 ORDER BY rowid", (ZENODO_DAY,)
        )
        cumulative: dict[int, dict[str, int]] = defaultdict(dict)
        for book, year, month, number in rows:
            cumulative[book][f"{year}_{month:02}"] = number
        without = conn.execute(
            "SELECT year, month FROM (SELECT DISTINCT year, month FROM downloads EXCEPT SELECT DISTINCT year, month FROM downloads WHERE day = ?) "
            "ORDER BY year, month",
            (ZENODO_DAY,),
        ).fetchall()
    finally:
        conn.close()
    notes = [f"Zenodo: no figures for day {ZENODO_DAY} in " + ", ".join(f"{y}_{m:02}" for y, m in without) + " (the difference to the next month covers them)"] if without else []
    return dict(cumulative), notes


def shared_records() -> dict[int, str]:
    """{book: note} of the books that have the same Zenodo record (DOI) as another book: `data/zenodo_shared_records.csv`"""
    with files("langsci.downloads").joinpath("data", "zenodo_shared_records.csv").open(encoding="utf-8", newline="") as handle:
        return {int(row["book"]): row["note"] for row in csv.DictReader(handle)}


def without_baseline(by_month: dict[str, int]) -> tuple[dict[str, int], str, int]:
    """The cumulative numbers of a book that shares its Zenodo record with an earlier book, without the first non-zero number: that number is the
    history of the record, which the other book has counted already. Returns the numbers, the month of the first non-zero number and that number."""
    first = next((month for month in sorted(by_month) if by_month[month] > 0), None)
    if first is None:
        return by_month, "", 0
    baseline = by_month[first]
    return {month: (number - baseline if month >= first else number) for month, number in by_month.items()}, first, baseline


def add_zenodo(stats, cumulative: dict[int, dict[str, int]], shared: dict[int, str] | None = None) -> list[str]:
    """Step 2: monthly Zenodo figures from the cumulative numbers, with rules 1 and 2; returns notes"""
    shared = shared_records() if shared is None else shared
    notes = []
    editions = {book for group in secondeditions for book in group}
    start_year = int(ZENODO_DB_START[:4])
    for book, by_month in cumulative.items():
        if book in shared:  # (before anything else: the baseline is not a figure of this book)
            by_month, first_month_with_figure, baseline = without_baseline(by_month)
            if baseline:
                notes.append(f"Zenodo: the first figure of book {book} ({baseline:,} in {first_month_with_figure}) is not counted: {shared[book]}")
        months = stats[book]  # (this creates the book, as the old script did)
        first_month = min(months) if months else ZENODO_DB_START
        number_of_months = (start_year - int(first_month[:4])) * 12 - int(first_month[-2:])  # as the old script counted them
        old = olddelta = 0
        for month in sorted(by_month):
            if month < ZENODO_DB_START:
                continue
            new = by_month[month]
            delta = new - old
            if delta < 0:  # rule 1
                delta = int(olddelta * 0.5)
                new = old + olddelta
            olddelta = delta
            stats[book].setdefault(month, {})["zenodo"] = delta
            old = new
        # rule 2
        if book in editions:
            nov23 = 1  # editions are spread even if there was no download in 2023_11
        elif "2023_11" in stats[book]:
            nov23 = stats[book]["2023_11"].get("awstats", 0)
        else:
            continue  # no downloads in 2023_11: the figure of 2024_01 stays as it is
        if ZENODO_DB_START not in stats[book] or "zenodo" not in stats[book][ZENODO_DB_START]:
            continue
        surplus = stats[book][ZENODO_DB_START]["zenodo"] - nov23
        # (the old script did not check number_of_months: for a book that is younger than 2024 it spread over the wrong months)
        if nov23 != 0 and surplus > SPREAD_MINIMUM and number_of_months > 0:
            spread = SPREADABLE_MONTHS[:number_of_months]
            share = int(surplus * (1 / len(spread)))
            for month in spread:
                stats[book].setdefault(month, {})["zenodo"] = share
    return notes


def add_totals(stats) -> None:
    for figures in stats.values():
        for month_figures in figures.values():
            month_figures["total"] = sum(month_figures.get(source, 0) for source in SOURCES)


def merge_editions(stats, groups=secondeditions) -> dict[int, int]:
    """Step 4: the totals of the later editions are added to the first edition and removed; returns {later edition: first edition} for all
    the later editions of the title data, whether or not they have figures"""
    merged = {}
    for first, *later in groups:
        for edition in later:
            merged[edition] = first
            if edition not in stats:
                continue
            for month in set(stats[first]) | set(stats[edition]):
                before = stats[first].get(month, {}).get("total", 0)
                added = stats[edition].get(month, {}).get("total", 0)
                stats[first].setdefault(month, {})["total"] = before + added
            del stats[edition]
    return merged


def aggregate(store: Store, zenodo_db: Path | str | None = None) -> Result:
    stats: dict[int, dict[str, dict[str, int]]] = defaultdict(dict)
    unmatched: dict[str, int] = {}
    for _name, source, reported in store.figures():
        add_reported(stats, source, reported, unmatched)
    cumulative, notes = read_zenodo(Path(zenodo_db) if zenodo_db else None)
    notes += add_zenodo(stats, cumulative)
    add_totals(stats)
    merged = merge_editions(stats)
    return Result(dict(stats), merged, unmatched, notes)


def describe(result: Result, book: int) -> str:
    """The figures of one book by month and source, for looking at suspicious numbers (what `suspicious_IDs` was for)"""
    if book in result.merged:
        return f"{book}: counted for edition {result.merged[book]}"
    figures = result.stats.get(book)
    if not figures:
        return f"{book}: no figures"
    lines = [f"{book}  {'month':8}" + "".join(f"{source:>9}" for source in (*SOURCES, "total"))]
    for month in sorted(figures):
        lines.append(f"{'':{len(str(book))}}  {month:8}" + "".join(f"{figures[month].get(source, 0):>9}" for source in (*SOURCES, "total")))
    return "\n".join(lines)
